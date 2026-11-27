"""Deploy D:\\DCAB\\api (FastAPI) to the Python app on api.dcaban.org.

usage: python tools/deploy_api.py [--create] [--env] [--pip] [--migrate]
"""
import json, os, sys, zipfile, pathlib, tempfile
sys.path.insert(0, os.path.dirname(__file__))
from cpanel import CPanel, ROOT

SRC = ROOT / "api"
APP_ROOT = "dcab_api"            # /home/dcenter/dcab_api
DOMAIN = "api.dcaban.org"
PYVER = "3.12"
SKIP_DIRS = {".venv", "__pycache__", "staticfiles", "media"}
SKIP_FILES = {"db.sqlite3", "dev.sqlite3"}


def build_zip():
    out = pathlib.Path(tempfile.gettempdir()) / "dcab_api.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in SRC.rglob("*"):
            rel = p.relative_to(SRC)
            if any(part in SKIP_DIRS for part in rel.parts) or p.name in SKIP_FILES or p.is_dir():
                continue
            z.write(p, rel.as_posix())
    return out


def env_vars(c):
    e = c.env
    return {
        "API_DOCS": "1",
        "CORS_ORIGINS": "https://dcaban.org,https://www.dcaban.org,http://localhost:3000",
        "PG_DB": e["PG_DB"], "PG_USER": e["PG_USER"], "PG_PASS": e["PG_PASS"],
        "PG_HOST": "localhost",
        "PUBLIC_BASE_URL": "https://dcaban.org",   # only used to build links in emails
        "MEDIA_BASE_URL": "https://dcaban.org/media",
        "SESSION_COOKIE_DOMAIN": ".dcaban.org",
        "COOKIE_SECURE": "1",
        "SESSION_DAYS": "7",
        "OUTBOX_LINK_KEY": e["OUTBOX_LINK_KEY"],  # Fernet key; the owner puts it in .deploy.env
        "STORAGE_ROOT": f"{c.home}/dcab_files/live",  # private uploads, outside the app folder
        "UPLOAD_MAX_BYTES": "5242880",
        "SSLCOMMERZ_SANDBOX": "true",  # BE-06: sandbox until the owner goes live (deployment step)
        "API_PUBLIC_URL": "https://api.dcaban.org",  # SSLCommerz callback addresses
        "MAIL_MODE": e.get("MAIL_MODE", "off"),   # BE-09: off until the deployment step; live only in production
        "MAIL_REDIRECT_TO": e.get("MAIL_REDIRECT_TO", ""),
        "SMS_MODE": "off",
        "APP_ENCRYPTION_KEY": e["APP_ENCRYPTION_KEY"],
        "DCAB_ENV": "production",
        "DCAB_EXPECTED_DB": e["PG_DB"],     # every connection is refused if it is not this database
        "DCAB_APP_ROLE": e["PG_USER"],      # ... or not this role
    }


def run(c, script, args=""):
    r = c.selector("run-script", {"interpreter": "python", "app-root": APP_ROOT,
                                  "script-name": script, "additional-params": args})
    import base64
    try:
        return base64.b64decode(r.get("data", "")).decode("utf-8", "replace")
    except Exception:
        return str(r)


def main(argv):
    c = CPanel()
    home = c.home
    z = build_zip()
    c.mkdir(f"{home}/{APP_ROOT}")
    c.upload(str(z), APP_ROOT)
    res = c.extract(f"{home}/{APP_ROOT}/{z.name}", f"{home}/{APP_ROOT}")
    print("extract:", json.dumps(res.get("cpanelresult", {}).get("data"))[:300])
    c.delete(f"{home}/{APP_ROOT}/{z.name}")

    if "--create" in argv:
        r = c.selector("create", {"interpreter": "python", "app-root": APP_ROOT, "domain": DOMAIN,
                                  "app-uri": "/", "version": PYVER, "startup-file": "passenger_wsgi.py",
                                  "entry-point": "application", "env-vars": json.dumps(env_vars(c))})
        print("create:", r.get("result"))
    if "--env" in argv:
        r = c.selector("set", {"interpreter": "python", "app-root": APP_ROOT,
                               "env-vars": json.dumps(env_vars(c))})
        print("env:", r.get("result"))
        # Same settings for cron jobs and admin tools (jobs/*.py), readable only by the account.
        c.write(home, ".dcab_api.env", "".join(f"{k}={v}\n" for k, v in env_vars(c).items()))
        c.api2("Fileman", "fileop", op="chmod", sourcefiles=f"{home}/.dcab_api.env", metadata="0600", doubledecode=0)
        print("wrote ~/.dcab_api.env (mode 600)")
    if "--pip" in argv or "--create" in argv:
        try:
            r = c.selector("install-modules", {"interpreter": "python", "app-root": APP_ROOT,
                                               "requirements-file": "requirements.txt"})
            print("pip:", r.get("result"))
        except RuntimeError as e:
            # CloudLinux flags a changed response content-type as an error even though pip succeeded.
            if "check availability of application has failed" not in str(e):
                raise
            print("pip: installed (availability-check warning ignored)")
    if "--migrate" in argv:
        print(run(c, "migrate.py"))
    print("restart:", c.selector("restart", {"interpreter": "python", "app-root": APP_ROOT}).get("result"))


if __name__ == "__main__":
    main(sys.argv[1:])
