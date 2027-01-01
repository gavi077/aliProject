"""Manual, incremental REG.RU deployment. The FTP account is rooted at the site."""
from ftplib import FTP_TLS, error_perm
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


def read(ftp, path):
    buf = BytesIO()
    try:
        ftp.retrbinary("RETR " + path, buf.write)
    except error_perm as problem:
        if not str(problem).startswith("550"):
            raise
        # Distinguish a missing file from an unreadable existing file.
        parent = PurePosixPath(path).parent
        while True:
            try:
                entries = ftp.nlst(str(parent))
            except error_perm as missing:
                if not str(missing).startswith("550") or str(parent) == ".":
                    raise
                path, parent = str(parent), parent.parent
                continue
            if PurePosixPath(path).name in {PurePosixPath(e).name for e in entries}:
                raise
            return None
    return buf.getvalue()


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
    queue = []
    # The BASE commit is the backup, but only when it matches byte for byte.
    for path in sorted(files, key=lambda n: (n != "index.html", n)):
        old, new = files[path]
        found = read(ftp, path)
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
            try:
                ftp.cwd("/" + str(directory))
                ftp.cwd("/")
            except error_perm:
                ftp.cwd("/")
                ftp.mkd(str(directory))
                created.append(str(directory))
        # A visitor can request the new page only after all dependent assets exist.
        for path in sorted(queue, key=lambda n: (n == "index.html", n.endswith((".html", ".xml")), n)):
            old, new = files[path]
            if read(ftp, path) != old:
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
    with FTP_TLS(context=context, timeout=35) as ftp:
        ftp.connect(host)
        ftp.login(user, password)
        ftp.prot_p()
        publish(ftp, files, os.getenv("OPERATION") == "publish")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit("FTPS deployment stopped: " + type(exc).__name__)
