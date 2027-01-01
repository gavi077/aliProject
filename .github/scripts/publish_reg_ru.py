"""Manual, incremental REG.RU deployment. The FTP account is rooted at the site."""
from ftplib import FTP, FTP_TLS, error_perm, error_temp
from io import BytesIO
from pathlib import PurePosixPath
from secrets import token_hex
import os
import re
import ssl
import subprocess
import sys

# Only deploy public files. Never mirror deletions, dotfiles or private server data.
EXCLUDE_DIRS = {"data", "logs", "log", "tmp", "backups", "backup", "private", "vendor",
                "node_modules", "tests", "test", "docs", "uploads", "config", "secrets"}
EXCLUDE_NAMES = {"config.php", "scope.local.php", ".env", "htaccess", "db.php", "install.php",
                 "seed.php", "readme.txt", "upload_readme.txt"}
PUBLIC_PHP = {"api/scope.php", "api/scope-lib.php", "api/alismart.php", "comments/api.php",
              "og-router.php"}
PUBLIC_TYPES = {".html", ".css", ".js", ".mjs", ".webp", ".jpg", ".jpeg", ".avif", ".gif",
                ".png", ".ico", ".svg", ".mp4", ".webm", ".woff", ".woff2", ".webmanifest"}
PUBLIC_OTHER = {"feed.xml", "sitemap.xml", "robots.txt", "llms.txt", "js/scope-config.json"}


def excluded(name):
    path = PurePosixPath(name)
    if not name or path.is_absolute() or str(path) != name or ".." in path.parts:
        return True
    if any(part.startswith(".") or part.casefold() in EXCLUDE_DIRS for part in path.parts):
        return True
    if not re.fullmatch(r"[\w./-]+", name) or path.name.casefold() in EXCLUDE_NAMES:
        return True
    if name in PUBLIC_PHP or name in PUBLIC_OTHER:
        return False
    if re.match(r"(?:yandex_|google|bing|mailru|[a-f0-9]{24,}\.html)", path.name, re.I):
        return True
    if re.search(r"(?:^|[./_-])(?:config|local|secret[s]?|token[s]?|password|env|backup|bak|old|log|private)(?:[./_-]|$)", name, re.I):
        return True
    return path.suffix.lower() not in PUBLIC_TYPES


def git(*args):
    return subprocess.check_output(["git", *args])


def changes(base, release):
    def tree(ref):
        data = git("ls-tree", "-rz", ref, "--", "site/")
        entries = {}
        for item in data.split(b"\0"):
            if not item:
                continue
            info, path = item.split(b"\t", 1)
            mode, kind, sha = info.split()
            path = path.decode().removeprefix("site/")
            if mode in (b"100644", b"100755") and kind == b"blob" and not excluded(path):
                entries[path] = sha.decode()
        return entries

    old, new = tree(base), tree(release)
    if "index.html" not in old or "index.html" not in new:
        sys.exit("Missing reference index.")
    files = {}
    for name, sha in new.items():
        # Check the document root even for a release with no changed HTML.
        if name == "index.html" or sha != old.get(name):
            previous = git("cat-file", "blob", old[name]) if name in old else None
            files[name] = (previous, git("cat-file", "blob", sha))
    return files


class HostingFTP(FTP_TLS):
    """Reuse the authenticated TLS session for protected data connections."""
    phase = "connect"

    def ntransfercmd(self, cmd, rest=None):
        if not self._prot_p:
            raise RuntimeError("Unprotected data channel")
        sock, size = FTP.ntransfercmd(self, cmd, rest)
        try:
            return self.context.wrap_socket(
                sock, server_hostname=self.host, session=self.sock.session
            ), size
        except Exception:
            sock.close()
            raise


def read(ftp, path):
    buf = BytesIO()
    ftp.retrbinary("RETR " + path, buf.write)
    return buf.getvalue()


def inventory(ftp, paths):
    # Only inspect directories that contain files in the release.
    directories = sorted({d for n in paths for d in PurePosixPath(n).parents},
                         key=lambda p: len(p.parts))
    found = set()
    for directory in directories:
        if directory != PurePosixPath(".") and str(directory) not in found:
            continue
        ftp.phase = "list " + str(directory)
        try:
            names = [name for name, _ in ftp.mlsd(str(directory))]
        except error_perm as exc:
            if str(exc)[:3] not in ("500", "501", "502", "504"):
                raise
            names = [PurePosixPath(n).name for n in ftp.nlst(str(directory))]
        found.update(str(directory / name) for name in names if name not in ("", ".", ".."))
    return found


def save(ftp, path, data):
    file = PurePosixPath(path)
    temp = str(file.with_name(".release-" + token_hex(12) + file.suffix))
    try:
        ftp.storbinary("STOR " + temp, BytesIO(data))
        if read(ftp, temp) != data:
            raise RuntimeError("Staging mismatch")
        ftp.rename(temp, path)
    except Exception:
        try:
            ftp.delete(temp)
        except Exception:
            pass
        raise


def publish(ftp, files, write):
    ftp.cwd("/")
    present = inventory(ftp, files)
    queue = []
    # The prior commit is the backup only when it matches byte for byte.
    for path in sorted(files, key=lambda n: (n != "index.html", n)):
        old, new = files[path]
        ftp.phase = "verify " + path
        found = read(ftp, path) if path in present else None
        if found == new:
            continue
        if found != old:
            sys.exit("Server differs from backup. Stopped before upload: " + path)
        queue.append(path)
    print("Backup verified. Pending files:", len(queue), flush=True)
    if not write or not queue:
        return
    created, updated = [], []
    try:
        folders = {p for path in queue for p in PurePosixPath(path).parents if str(p) != "."}
        for directory in sorted(folders, key=lambda p: len(p.parts)):
            if str(directory) not in present:
                ftp.phase = "mkdir " + str(directory)
                ftp.mkd(str(directory))
                created.append(str(directory))
        fresh = inventory(ftp, files)
        # A visitor can request the new page only after all dependent assets exist.
        for path in sorted(queue, key=lambda n: (n == "index.html", n.endswith((".html", ".xml")), n)):
            old, new = files[path]
            ftp.phase = "write " + path
            if (read(ftp, path) if path in fresh else None) != old:
                raise RuntimeError("Concurrent change")
            save(ftp, path, new)
            updated.append(path)
            if read(ftp, path) != new:
                raise RuntimeError("Verification failed")
        print("Uploaded and verified:", len(updated))
    except Exception:
        print("Upload interrupted; reverting completed files:", len(updated), flush=True)
        for path in reversed(updated):
            old, new = files[path]
            try:
                if read(ftp, path) != new:
                    print("Review changed path:", path)
                elif old is None:
                    ftp.delete(path)
                else:
                    save(ftp, path, old)
            except Exception:
                print("Manual restore needed:", path)
        for name in reversed(created):
            try:
                ftp.rmd(name)
            except Exception:
                pass
        raise


def main():
    base = os.environ.get("BASE_SHA", "")
    if not re.fullmatch("[0-9a-f]{40}", base):
        sys.exit("Provide a valid last deployed BASE_SHA.")
    files = changes(base, "HEAD")
    host, user, password = (os.getenv(key) for key in ("FTP_SERVER", "FTP_USERNAME", "FTP_PASSWORD"))
    if not all([host, user, password]):
        sys.exit("Missing REG.RU credentials.")
    context = ssl.create_default_context()
    with HostingFTP(context=context, timeout=35) as ftp:
        ftp.connect(host)
        ftp.login(user, password)
        ftp.prot_p()
        try:
            publish(ftp, files, sys.argv[1:] == ["--publish"])
        except Exception:
            print("Phase:", ftp.phase, flush=True)
            raise


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        code = str(exc)[:3] if isinstance(exc, (error_perm, error_temp)) else ""
        sys.exit(f"FTPS deployment stopped: {type(exc).__name__} {code}")
