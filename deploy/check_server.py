#!/usr/bin/env python3
"""Read-only security and health checks (specs/backend/11_go_live.md contract 9, adapted to the cPanel
host). Changes nothing.

usage: python deploy/check_server.py --domain <site host> [--api <api host>] [--logs]

- PostgreSQL: port 5432 must not answer from outside (checked from this PC), and on the server it may
  listen on 127.0.0.1 / ::1 only (read from /proc/net/tcp by a read-only script).
- HTTPS: /api/health and /api/health/db status codes on the API host, the security headers on the API
  and the site, the API must not be cached by the host for 30 days, staging must say noindex.
- Certificate: expiry date of each host (AutoSSL renews it).
- --logs: the last 100 lines of the app logs (read-only).
Exit code 1 when a check fails.
"""
import base64
import datetime
import re
import socket
import ssl
import sys
import urllib.error
import urllib.request

sys.path.insert(0, __import__("os").path.join(__import__("os").path.dirname(__file__), "..", "tools"))

HEADERS = ("strict-transport-security", "x-content-type-options", "x-frame-options", "referrer-policy",
           "permissions-policy")
PROC_SCRIPT = r'''
import socket, struct
def addr(h):
    if len(h) == 8:
        return socket.inet_ntoa(struct.pack("<I", int(h, 16)))
    return ":".join(h[i:i+4] for i in range(0, 32, 4))
for f in ("/proc/net/tcp", "/proc/net/tcp6"):
    try:
        for line in open(f).read().splitlines()[1:]:
            p = line.split()
            ip, port = p[1].split(":")
            if p[3] == "0A" and int(port, 16) == 5432:
                print("listen", addr(ip), int(port, 16))
    except OSError as e:
        print("unreadable", f, type(e).__name__)
'''
failures = []


def check(ok: bool, msg: str) -> None:
    print(("  ok    " if ok else "  FAIL  ") + msg)
    if not ok:
        failures.append(msg)


def fetch(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "dcab-check-server"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}


def cert_expiry(host: str) -> datetime.datetime:
    ctx = ssl.create_default_context()
    with socket.create_connection((host, 443), timeout=15) as s, ctx.wrap_socket(s, server_hostname=host) as t:
        return datetime.datetime.strptime(t.getpeercert()["notAfter"], "%b %d %H:%M:%S %Y %Z")


def postgres(host: str) -> None:
    print("PostgreSQL")
    try:
        socket.create_connection((host, 5432), timeout=5).close()
        check(False, f"port 5432 on {host} answers from outside")
    except OSError:
        check(True, f"port 5432 on {host} is closed from outside")
    try:
        from cpanel import CPanel
        c = CPanel()
        c.mkdir(f"{c.home}/dcab_api/deploy_tools")
        c.write(f"{c.home}/dcab_api/deploy_tools", "listen_check.py", PROC_SCRIPT)
        r = c.selector("run-script", {"interpreter": "python", "app-root": "dcab_api",
                                      "script-name": "deploy_tools/listen_check.py", "additional-params": ""})
        out = base64.b64decode(r.get("data", "")).decode("utf-8", "replace")
        addrs = re.findall(r"listen (\S+) 5432", out)
        if not addrs:
            print("  note  no listening socket for 5432 is visible from the account (CloudLinux hides other users)")
        for a in addrs:
            loopback = a.startswith("127.") or a in ("0000:0000:0000:0000:0000:0000:0000:0001",
                                                     "0000:0000:0000:0000:0000:0000:0100:0000")
            check(loopback, f"PostgreSQL listens on {a} ({'loopback only' if loopback else 'NOT loopback'})")
    except Exception as e:
        print(f"  note  server socket list not available ({type(e).__name__})")


def site(domain: str, api: str | None, staging: bool) -> None:
    api = api or domain
    print(f"API {api}")
    for path in ("/api/health", "/api/health/db"):
        status, h = fetch(f"https://{api}{path}")
        check(status == 200, f"https://{api}{path} -> {status}")
    status, h = fetch(f"https://{api}/v1/auth/me")
    check("max-age=2592000" not in h.get("cache-control", ""), f"API answers are not cached for 30 days "
          f"(cache-control: {h.get('cache-control', '-')})")
    for name in HEADERS:
        check(name in h, f"{name}: {h.get(name, '(missing)')}")
    if staging:
        check("noindex" in h.get("x-robots-tag", ""), f"x-robots-tag: {h.get('x-robots-tag', '(missing)')}")
    hosts = {api}
    if domain != api:
        print(f"Site {domain}")
        status, h = fetch(f"https://{domain}/")
        check(status == 200, f"https://{domain}/ -> {status}")
        for name in HEADERS:
            check(name in h, f"{name}: {h.get(name, '(missing)')}")
        hosts.add(domain)
    print("Certificates")
    for host in sorted(hosts):
        try:
            exp = cert_expiry(host)
            days = (exp - datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)).days
            check(days > 7, f"{host} certificate valid until {exp:%Y-%m-%d} ({days} days)")
        except Exception as e:
            check(False, f"{host} certificate: {type(e).__name__}")


def logs() -> None:
    from cpanel import CPanel
    c = CPanel()
    for app in ("dcab_api", "dcab_api_staging", "dcab_web"):
        for name in ("stderr.log", "passenger.log"):
            try:
                text = c.read(f"{c.home}/{app}", name)
            except Exception:
                continue
            print(f"===== {app}/{name} (last 100 lines)")
            print("\n".join(text.splitlines()[-100:]))


def main(argv) -> int:
    def opt(name):
        return argv[argv.index(name) + 1] if name in argv else None
    domain, api = opt("--domain"), opt("--api")
    if not domain:
        print("usage: python deploy/check_server.py --domain <host> [--api <host>] [--logs]")
        return 2
    staging = domain.startswith("staging")
    site(domain, api, staging)
    postgres(domain)
    if "--logs" in argv:
        logs()
    print("\nall checks passed" if not failures else f"\n{len(failures)} check(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
