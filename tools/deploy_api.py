"""Deploy D:\\DCAB\\api (FastAPI) to a Python app on the cPanel host.

usage: python tools/deploy_api.py [--target production|staging] [--src <dir>] [--create] [--env] [--pip]
                                  [--migrate] [--release <tag>]

--target production (default): app ~/dcab_api on api.dcaban.org, database from .deploy.env (live).
--target staging (BE-11): app ~/dcab_api_staging on staging-api.dcaban.org, database dcenter_staging,
  files ~/dcab_files/staging, DCAB_ENV=staging, mail and SMS off. Its own keys live only on the server
  (~/.dcab_api_staging.env); they are made once and never printed.
--src <dir>: deploy the api/ folder of an exported release tag instead of the working copy.
--release <tag>: write the tag to RELEASE in the app folder (deploy/release.py).
"""
import base64, json, os, sys, zipfile, pathlib, tempfile
sys.path.insert(0, os.path.dirname(__file__))
from cpanel import CPanel, ROOT

PYVER = "3.12"
SKIP_DIRS = {".venv", "__pycache__", "staticfiles", "media"}
SKIP_FILES = {"db.sqlite3", "dev.sqlite3"}
TARGETS = {
    "production": {"app_root": "dcab_api", "domain": "api.dcaban.org", "env_file": ".dcab_api.env"},
    "staging": {"app_root": "dcab_api_staging", "domain": "staging-api.dcaban.org",
                "env_file": ".dcab_api_staging.env"},
}
APP_ROOT = TARGETS["production"]["app_root"]  # kept for older callers


def build_zip(src: pathlib.Path):
    out = pathlib.Path(tempfile.gettempdir()) / "dcab_api.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in src.rglob("*"):
            rel = p.relative_to(src)
            if any(part in SKIP_DIRS for part in rel.parts) or p.name in SKIP_FILES or p.is_dir():
                continue
            z.write(p, rel.as_posix())
    return out


def env_vars(c):
    e = c.env
    return {
        "API_DOCS": "0",  # QA audit: production does not publish /docs or /openapi.json (staging does)
        # mail.dcaban.org serves the same website (cPanel subdomain); visitors there must be able to call the API.
        "CORS_ORIGINS": "https://dcaban.org,https://www.dcaban.org,https://mail.dcaban.org,http://localhost:3000",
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
        "SSLCOMMERZ_SANDBOX": e.get("SSLCOMMERZ_SANDBOX", "true"),  # sandbox until the owner goes live
        "API_PUBLIC_URL": "https://api.dcaban.org",  # SSLCommerz callback addresses
        "MAIL_MODE": e.get("MAIL_MODE", "live"),  # owner 2026-11-27: live in production; mail waits until SMTP is set in Settings
        "MAIL_REDIRECT_TO": e.get("MAIL_REDIRECT_TO", ""),
        "SMS_MODE": "off",
        "APP_ENCRYPTION_KEY": e["APP_ENCRYPTION_KEY"],
        "DCAB_ENV": "production",
        "DCAB_EXPECTED_DB": e["PG_DB"],     # every connection is refused if it is not this database
        "DCAB_APP_ROLE": e["PG_USER"],      # ... or not this role
    }


def _server_env(c, name: str) -> dict:
    try:
        text = c.read(c.home, name)
    except Exception:
        return {}
    out = {}
    for line in (text or "").splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def staging_env_vars(c):
    """Staging: staging database (app role), its own keys (kept from the server file, else new)."""
    def new_key():  # a Fernet key: 32 random bytes, url-safe base64
        return base64.urlsafe_b64encode(os.urandom(32)).decode()
    e = c.env
    old = _server_env(c, TARGETS["staging"]["env_file"])
    return {
        "API_DOCS": "1",
        "CORS_ORIGINS": "https://staging.dcaban.org,http://localhost:3000",
        "PG_DB": e["PG_STAGING_DB"], "PG_USER": e["PG_USER"], "PG_PASS": e["PG_PASS"],
        "PG_HOST": "localhost",
        "PUBLIC_BASE_URL": "https://staging-api.dcaban.org",
        "MEDIA_BASE_URL": "https://staging-api.dcaban.org/v1/media",
        "SESSION_COOKIE_DOMAIN": "",
        "COOKIE_SECURE": "1",
        "SESSION_DAYS": "7",
        "OUTBOX_LINK_KEY": old.get("OUTBOX_LINK_KEY") or new_key(),
        "STORAGE_ROOT": f"{c.home}/dcab_files/staging",
        "UPLOAD_MAX_BYTES": "5242880",
        "SSLCOMMERZ_SANDBOX": "true",
        "API_PUBLIC_URL": "https://staging-api.dcaban.org",
        "MAIL_MODE": old.get("MAIL_MODE", "off") if old.get("MAIL_MODE") in ("off", "redirect") else "off",
        "MAIL_REDIRECT_TO": old.get("MAIL_REDIRECT_TO", ""),
        "SMS_MODE": "off",
        "APP_ENCRYPTION_KEY": old.get("APP_ENCRYPTION_KEY") or new_key(),
        "DCAB_ENV": "staging",
        "DCAB_EXPECTED_DB": e["PG_STAGING_DB"],
        "DCAB_APP_ROLE": e["PG_USER"],
    }


def run(c, script, args="", app_root=APP_ROOT):
    r = c.selector("run-script", {"interpreter": "python", "app-root": app_root,
                                  "script-name": script, "additional-params": args})
    try:
        return base64.b64decode(r.get("data", "")).decode("utf-8", "replace")
    except Exception:
        return str(r)


def _opt(argv, name, default=None):
    if name in argv:
        i = argv.index(name)
        if i + 1 >= len(argv):
            sys.exit(f"{name} needs a value")
        return argv[i + 1]
    return default


def main(argv):
    target = _opt(argv, "--target", "production")
    if target not in TARGETS:
        sys.exit("--target must be production or staging")
    t = TARGETS[target]
    app_root = t["app_root"]
    src = pathlib.Path(_opt(argv, "--src", str(ROOT))) / "api"
    if not (src / "passenger_wsgi.py").is_file():
        sys.exit(f"not an api folder: {src}")
    c = CPanel()
    home = c.home
    z = build_zip(src)
    c.mkdir(f"{home}/{app_root}")
    if "--create" in argv:  # before the code: cPanel writes its own passenger_wsgi.py when it creates an app
        if target == "staging":
            c.mkdir(f"{home}/dcab_files")
            c.mkdir(f"{home}/dcab_files/staging")
        r = c.selector("create", {"interpreter": "python", "app-root": app_root, "domain": t["domain"],
                                  "app-uri": "/", "version": PYVER, "startup-file": "passenger_wsgi.py",
                                  "entry-point": "application",
                                  "env-vars": json.dumps(env_vars(c) if target == "production" else staging_env_vars(c))})
        print("create:", r.get("result"))
    c.upload(str(z), app_root)
    res = c.extract(f"{home}/{app_root}/{z.name}", f"{home}/{app_root}")
    print("extract:", json.dumps(res.get("cpanelresult", {}).get("data"))[:300])
    c.delete(f"{home}/{app_root}/{z.name}")
    tag = _opt(argv, "--release")
    if tag:
        c.write(f"{home}/{app_root}", "RELEASE", tag + "\n")
        print(f"release tag {tag} written")

    envs = env_vars(c) if target == "production" else staging_env_vars(c)
    if "--env" in argv:
        r = c.selector("set", {"interpreter": "python", "app-root": app_root, "env-vars": json.dumps(envs)})
        print("env:", r.get("result"))
        # Same settings for cron jobs and admin tools (jobs/*.py), readable only by the account.
        c.write(home, t["env_file"], "".join(f"{k}={v}\n" for k, v in envs.items()))
        c.api2("Fileman", "fileop", op="chmod", sourcefiles=f"{home}/{t['env_file']}", metadata="0600",
               doubledecode=0)
        print(f"wrote ~/{t['env_file']} (mode 600)")
    if "--pip" in argv or "--create" in argv:
        try:
            r = c.selector("install-modules", {"interpreter": "python", "app-root": app_root,
                                               "requirements-file": "requirements.txt"})
            print("pip:", r.get("result"))
        except RuntimeError as e:
            # CloudLinux flags a changed response content-type as an error even though pip succeeded.
            if "check availability of application has failed" not in str(e):
                raise
            print("pip: installed (availability-check warning ignored)")
    if "--migrate" in argv:
        print(run(c, "migrate.py", app_root=app_root))
    print("restart:", c.selector("restart", {"interpreter": "python", "app-root": app_root}).get("result"))


if __name__ == "__main__":
    main(sys.argv[1:])
