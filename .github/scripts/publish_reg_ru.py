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

BASE = "ea946b5fdb0121867482632b8146b1b5477b1db0"
RELEASE = "f1d3b07d2cb447ccdba7802a7a9a3641538541c8"


def git(*args):
    return subprocess.check_output(["git", *args])


def changes():
    if git("diff", "--name-only", RELEASE, "HEAD", "--", "site/"):
        sys.exit("The release is stale. Review the new changes first.")
    rows = git("diff", "--name-status", "--no-renames", BASE, RELEASE, "--", "site/").decode().splitlines()
    result = {}
    for row in rows:
        kind, path = row.split("\t")
        name = path.removeprefix("site/")
        file = PurePosixPath(name)
        if (kind not in {"M", "A"} or not re.fullmatch(r"[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*", name)
                or ".." in name or name.startswith(".") or "/." in name and name != "api/.htaccess"
                or (name.startswith("api/") and name not in {"api/.htaccess", "api/scope-lib.php", "api/scope.php"})):
            sys.exit("Unexpected path in release.")
        old = git("show", BASE + ":" + path) if kind == "M" else None
        result[str(file)] = (old, git("show", RELEASE + ":" + path))
    if not result.get("index.html", (None,))[0]:
        sys.exit("Missing reference index.")
    return result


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
    # The BASE commit is the backup, but only when it matches byte for byte.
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
    files = changes()
    host, user, password = (os.getenv(key) for key in ("FTP_SERVER", "FTP_USERNAME", "FTP_PASSWORD"))
    if not all([host, user, password]):
        sys.exit("Missing REG.RU credentials.")
    context = ssl.create_default_context()
    with HostingFTP(context=context, timeout=35) as ftp:
        ftp.connect(host)
        ftp.login(user, password)
        ftp.prot_p()
        try:
            publish(ftp, files, os.getenv("OPERATION") == "publish")
        except Exception as exc:
            print("Phase:", ftp.phase, flush=True)
            raise


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        code = str(exc)[:3] if isinstance(exc, (error_perm, error_temp)) else ""
        sys.exit(f"FTPS deployment stopped: {type(exc).__name__} {code}")
