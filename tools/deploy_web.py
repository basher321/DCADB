"""Build D:\\DCAB\\web (Next.js standalone) and deploy it to the Node app on dcaban.org.

usage: python tools/deploy_web.py [--target production|staging] [--create] [--no-build] [--src <dir>]

--target staging: app ~/dcab_web_staging on staging.dcaban.org, built against the staging API
  (https://staging-api.dcaban.org), hidden from search engines (BE-11 staging site, QA audit).

--src <dir>: build the web/ folder of an exported release tag (BE-11 deploy/release.py); its
packages are installed with npm ci first.

The app code lives in /home/dcenter/dcab_web; public_html stays the document root and keeps its
own files (dcaban-bimi.svg must never be removed).
"""
import json, os, shutil, subprocess, sys, tempfile, time, zipfile, pathlib
sys.path.insert(0, os.path.dirname(__file__))
from cpanel import CPanel, ROOT

WEB = ROOT / "web"
STANDALONE = WEB / ".next" / "standalone"
APP_ROOT = "dcab_web"
DOMAIN = "dcaban.org"
NODE_MAJOR = "24"


def use_source(src: pathlib.Path) -> None:
    global WEB, STANDALONE
    WEB = src / "web"
    STANDALONE = WEB / ".next" / "standalone"
    if not (WEB / "package.json").is_file():
        sys.exit(f"not a web folder: {WEB}")
    if not (WEB / "node_modules").is_dir():
        subprocess.run("npm ci", cwd=WEB, shell=True, check=True)


API_URL = "https://api.dcaban.org"


def build():
    env = dict(os.environ, NEXT_PUBLIC_API_URL=API_URL)
    subprocess.run("npm run build", cwd=WEB, shell=True, check=True, env=env)
    for sub, src in [("public", WEB / "public"), (".next/static", WEB / ".next" / "static")]:
        dst = STANDALONE / sub
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(src, dst)


def build_zip():
    out = pathlib.Path(tempfile.gettempdir()) / "dcab_web.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in STANDALONE.rglob("*"):
            rel = p.relative_to(STANDALONE)
            if p.is_dir() or "sharp-win32" in rel.as_posix():  # Windows-only binary, unused on the host
                continue
            z.write(p, rel.as_posix())
    return out


def main(argv):
    global APP_ROOT, DOMAIN, API_URL
    target = argv[argv.index("--target") + 1] if "--target" in argv else "production"
    if target == "staging":
        APP_ROOT, DOMAIN, API_URL = "dcab_web_staging", "staging.dcaban.org", "https://staging-api.dcaban.org"
    elif target != "production":
        sys.exit("--target must be production or staging")
    if "--src" in argv:
        use_source(pathlib.Path(argv[argv.index("--src") + 1]))
    if "--no-build" not in argv:
        build()
    c = CPanel()
    home = c.home

    if target == "staging":
        _staging_site(c)
    # One-time safety backup of the original placeholder page.
    files = {f["file"] for f in c.uapi("Fileman", "list_files", dir="public_html")}
    if target == "production" and "index.html" in files and "index.html.bak-placeholder" not in files:
        c.api2("Fileman", "fileop", op="copy", sourcefiles=f"{home}/public_html/index.html",
               destfiles=f"{home}/public_html/index.html.bak-placeholder", doubledecode=0)
        print("backed up public_html/index.html")

    z = build_zip()
    print(f"bundle {z.stat().st_size/1e6:.1f} MB")
    c.mkdir(f"{home}/{APP_ROOT}")
    # Replace the previous build's .next so stale chunks don't pile up.
    if ".next" in {f["file"] for f in c.uapi("Fileman", "list_files", dir=APP_ROOT)}:
        c.delete(f"{home}/{APP_ROOT}/.next")
    c.upload(str(z), APP_ROOT)
    res = c.extract(f"{home}/{APP_ROOT}/{z.name}", f"{home}/{APP_ROOT}")
    print("extract:", (res.get("cpanelresult", {}).get("data") or [{}])[0].get("result"))
    c.delete(f"{home}/{APP_ROOT}/{z.name}")

    if "--create" in argv:
        r = c.selector("create", {"interpreter": "nodejs", "app-root": APP_ROOT, "domain": DOMAIN,
                                  "app-uri": "/", "version": NODE_MAJOR, "app-mode": "production",
                                  "startup-file": "server.js",
                                  "env-vars": json.dumps({"NODE_ENV": "production", "NEXT_PUBLIC_API_URL": API_URL})})
        print("create:", r.get("result"))
    print("restart:", c.selector("restart", {"interpreter": "nodejs", "app-root": APP_ROOT}).get("result"))


def _staging_site(c):
    """Create staging.dcaban.org if needed and mark it noindex (deploy/htaccess web block + robots.txt)."""
    sys.path.insert(0, str(ROOT / "deploy"))
    from install import docroots, install_block
    roots = docroots(c)
    if DOMAIN not in roots:
        print(f"creating the subdomain {DOMAIN}")
        c.uapi("SubDomain", "addsubdomain", domain="staging", rootdomain="dcaban.org", dir=DOMAIN)
        roots = docroots(c)
    out = ROOT / "deploy" / "out" / "staging"
    if (out / "web.htaccess").is_file():
        install_block(c, roots[DOMAIN], (out / "web.htaccess").read_text())
        c.write(roots[DOMAIN], "robots.txt", (out / "robots.txt").read_text())


if __name__ == "__main__":
    main(sys.argv[1:])
