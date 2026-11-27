"""Local side of db/migrate.sh and db/tests/run_tests.sh.

Uploads D:\\DCAB\\db to ~/dcab_api/db on the server and runs db/server/dbtool.py there
through the cPanel Python app runner (no SSH or remote PostgreSQL on this host).
Exit code = the remote tool's exit code.

  remote_db.py setup-config            write ~/.dcab_db.json (mode 600) from .deploy.env
  remote_db.py migrate [--live] [--dry-run] [--src <dir>]   (--src: the db/ of an exported release tag)
  remote_db.py test <dir>
  remote_db.py sql <staging|live> <read-only query>
"""
import base64, json, os, re, sys, tempfile, zipfile, pathlib
sys.path.insert(0, os.path.dirname(__file__))
from cpanel import CPanel, ROOT

APP_ROOT = "dcab_api"


def sync_db(c, root=ROOT):
    out = pathlib.Path(tempfile.gettempdir()) / "dcab_db.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in (root / "db").rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts:
                z.write(p, ("db" / p.relative_to(root / "db")).as_posix())
    names = {f["file"] for f in c.uapi("Fileman", "list_files", dir=APP_ROOT)}
    if "db" in names:  # replace wholesale so deleted files don't linger on the server
        c.delete(f"{c.home}/{APP_ROOT}/db")
    c.upload(str(out), APP_ROOT)
    c.extract(f"{c.home}/{APP_ROOT}/{out.name}", f"{c.home}/{APP_ROOT}")
    c.delete(f"{c.home}/{APP_ROOT}/{out.name}")
    out.unlink()


def setup_config(c):
    e = c.env
    conf = {
        "roles": {"app": {"user": e["PG_USER"], "password": e["PG_PASS"]},
                  "migrator": {"user": e["PG_MIGRATOR_USER"], "password": e["PG_MIGRATOR_PASS"]}},
        "databases": {"staging": e["PG_STAGING_DB"], "live": e["PG_DB"]},
        "backup_dir": f"{c.home}/dcab_backups",
    }
    c.write(c.home, ".dcab_db.json", json.dumps(conf, indent=1))
    c.api2("Fileman", "fileop", op="chmod", sourcefiles=f"{c.home}/.dcab_db.json", metadata="0600", doubledecode=0)
    print("wrote ~/.dcab_db.json (mode 600)")


def run(c, args):
    r = c.selector("run-script", {"interpreter": "python", "app-root": APP_ROOT,
                                  "script-name": "db/server/dbtool.py", "additional-params": " ".join(args)})
    text = base64.b64decode(r.get("data", "")).decode("utf-8", "replace")
    m = re.search(r"returncode:\s*(-?\d+)\s*\nstdout:\n(.*?)\nstderr:\n(.*)", text, re.S)
    if not m:
        print(text)
        return 1
    code, out, err = int(m.group(1)), m.group(2).rstrip(), m.group(3).strip()
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)
    return code


if __name__ == "__main__":
    a = sys.argv[1:]
    c = CPanel()
    if a[:1] == ["setup-config"]:
        setup_config(c)
        sys.exit(0)
    if a[:1] == ["sql"]:
        a = ["sql", a[1], base64.b64encode(" ".join(a[2:]).encode()).decode()]
    root = ROOT
    if "--src" in a:
        i = a.index("--src")
        root = pathlib.Path(a[i + 1])
        del a[i:i + 2]
        if not (root / "db" / "migrations").is_dir():
            sys.exit(f"not a project folder with db/migrations: {root}")
    sync_db(c, root)
    sys.exit(run(c, a))
