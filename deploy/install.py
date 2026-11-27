#!/usr/bin/env python3
"""Install the files rendered by deploy/render.sh on the cPanel host (BE-11 plan section 0; runbook
parts B and D). Run from this PC: python deploy/install.py --env staging|production

- staging: makes sure the subdomain (DOMAIN in deploy/out/staging/site.env) exists, puts robots.txt
  in its document root, installs the API .htaccess block and adds the staging cron lines.
- production: installs the API block (api.<DOMAIN>) and the web block (<DOMAIN>), copies the backup
  script to ~/dcab_backup, creates ~/dcab_backups/prod (mode 700) and adds the production cron lines.

Only the text between "# BEGIN DCAB" and "# END DCAB" in a .htaccess file is ever replaced (added at
the top when missing); the file is first copied once to .htaccess.bak-dcab. cPanel's own blocks are
kept. A cron line that already exists is left alone; nothing is removed. Nothing else is deleted.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from cpanel import CPanel  # noqa: E402

BLOCK = re.compile(r"# BEGIN DCAB.*?# END DCAB\n?", re.S)


def site(env: str) -> dict:
    f = ROOT / "deploy" / "out" / env / "site.env"
    if not f.is_file():
        sys.exit(f"run deploy/render.sh --env {env} ... first")
    return dict(line.split("=", 1) for line in f.read_text().splitlines() if "=" in line)


def docroots(c) -> dict:
    d = c.uapi("DomainInfo", "domains_data")
    out = {d["main_domain"]["domain"]: d["main_domain"]["documentroot"]}
    for s in d.get("sub_domains", []):
        out[s["domain"]] = s["documentroot"]
    return out


def install_block(c, docroot: str, block: str) -> None:
    folder, name = docroot, ".htaccess"
    rel = docroot.replace(c.home + "/", "")
    files = {f["file"] for f in c.uapi("Fileman", "list_files", dir=rel, show_hidden=1)}
    old = c.read(folder, name) if name in files else ""
    if name in files and ".htaccess.bak-dcab" not in files:
        c.write(folder, ".htaccess.bak-dcab", old)
        print(f"  saved a copy: {docroot}/.htaccess.bak-dcab")
    block = block if block.endswith("\n") else block + "\n"
    new = BLOCK.sub(lambda _: block, old, count=1) if BLOCK.search(old) else block + old
    if new == old:
        print(f"  {docroot}/.htaccess already up to date")
        return
    c.write(folder, name, new)
    print(f"  installed the DCAB block in {docroot}/.htaccess")


def install_cron(c, cron_file: pathlib.Path) -> None:
    lines = c.api2("Cron", "listcron")
    data = lines.get("cpanelresult", {}).get("data", []) if isinstance(lines, dict) else []
    existing = {d.get("command", "").strip() for d in data if isinstance(d, dict)}
    for raw in cron_file.read_text().splitlines():
        if not raw.strip() or raw.startswith("#"):
            continue
        sched, command = raw.split("|", 1)
        if command.strip() in existing:
            print(f"  cron already there: {sched}  {command[:90]}...")
            continue
        minute, hour, day, month, weekday = sched.split()
        r = c.api2("Cron", "add_line", command=command, minute=minute, hour=hour, day=day, month=month,
                   weekday=weekday)
        ok = (r.get("cpanelresult", {}).get("data") or [{}])[0].get("status") if isinstance(r, dict) else None
        print(f"  cron added ({'ok' if ok else r}): {sched}  {command[:90]}...")


def main(argv) -> int:
    if argv[:1] != ["--env"] or len(argv) != 2 or argv[1] not in ("staging", "production"):
        print("usage: python deploy/install.py --env staging|production")
        return 2
    env = argv[1]
    s = site(env)
    out = ROOT / "deploy" / "out" / env
    c = CPanel()
    roots = docroots(c)
    if env == "staging":
        domain = s["DOMAIN"]
        if domain not in roots:
            sub, _, parent = domain.partition(".")
            print(f"creating the subdomain {domain}")
            c.uapi("SubDomain", "addsubdomain", domain=sub, rootdomain=parent, dir=domain)
            roots = docroots(c)
        root = roots[domain]
        print(f"staging site {domain} ({root})")
        install_block(c, root, (out / "api.htaccess").read_text())
        c.write(root, "robots.txt", (out / "robots.txt").read_text())
        print("  robots.txt written (Disallow: /)")
    else:
        api_domain, web_domain = f"api.{s['DOMAIN']}", s["DOMAIN"]
        for d in (api_domain, web_domain):
            if d not in roots:
                sys.exit(f"{d} is not a domain of this account")
        print(f"production API {api_domain} ({roots[api_domain]})")
        install_block(c, roots[api_domain], (out / "api.htaccess").read_text())
        print(f"production web {web_domain} ({roots[web_domain]})")
        install_block(c, roots[web_domain], (out / "web.htaccess").read_text())
        print("backup script -> ~/dcab_backup/dcab_backup.py; folder ~/dcab_backups/prod (mode 700)")
        c.mkdir(f"{c.home}/dcab_backup")
        c.write(f"{c.home}/dcab_backup", "dcab_backup.py",
                (ROOT / "deploy" / "backup" / "dcab_backup.py").read_text(encoding="utf-8"))
        c.mkdir(f"{c.home}/dcab_backups")
        c.mkdir(f"{c.home}/dcab_backups/prod")
        for p in (f"{c.home}/dcab_backups", f"{c.home}/dcab_backups/prod", f"{c.home}/dcab_backup"):
            c.api2("Fileman", "fileop", op="chmod", sourcefiles=p, metadata="0700", doubledecode=0)
    print("cron lines")
    install_cron(c, out / "dcab.cron")
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
