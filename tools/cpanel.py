"""Minimal cPanel client for deploying DCAB to the live server (no SSH shell on this host).

Credentials come from D:\\DCAB\\.deploy.env (CPANEL_HOST, CPANEL_USER, CPANEL_PASS). Never commit that file.

PROTECTED — never delete: public_html/dcaban-bimi.svg, mailbox dmarc@dcaban.org.
"""
import json, os, sys, time, base64, pathlib, urllib.parse
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
PROTECTED = {"public_html/dcaban-bimi.svg"}


def load_env(path=ROOT / ".deploy.env"):
    env = {}
    for line in pathlib.Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


class CPanel:
    def __init__(self):
        e = load_env()
        self.env = e
        self.base = f"https://{e['CPANEL_HOST']}:2083"
        self.s = requests.Session()
        r = self.s.post(f"{self.base}/login/?login_only=1",
                        data={"user": e["CPANEL_USER"], "pass": e["CPANEL_PASS"]}, timeout=60)
        r.raise_for_status()
        self.tok = r.json()["security_token"]
        self.home = f"/home/{e['CPANEL_USER']}"

    # ---- UAPI / API2 ----
    def uapi(self, module, func, **params):
        r = self.s.post(f"{self.base}{self.tok}/execute/{module}/{func}", data=params, timeout=300)
        d = r.json()
        if not d.get("status"):
            raise RuntimeError(f"{module}/{func}: {d.get('errors')}")
        return d.get("data")

    def api2(self, module, func, **params):
        q = {"cpanel_jsonapi_user": self.env["CPANEL_USER"], "cpanel_jsonapi_apiversion": 2,
             "cpanel_jsonapi_module": module, "cpanel_jsonapi_func": func, **params}
        r = self.s.post(f"{self.base}{self.tok}/json-api/cpanel", data=q, timeout=600)
        return r.json()

    # ---- files ----
    def upload(self, local, remote_dir, overwrite=True):
        with open(local, "rb") as fh:
            r = self.s.post(f"{self.base}{self.tok}/execute/Fileman/upload_files",
                            data={"dir": remote_dir, "overwrite": int(overwrite)},
                            files={"file-1": (os.path.basename(local), fh)}, timeout=1800)
        d = r.json()
        if not d.get("status") or d["data"].get("failed"):
            raise RuntimeError(f"upload {local}: {d}")
        return d

    def write(self, remote_dir, name, content):
        return self.uapi("Fileman", "save_file_content", dir=remote_dir, file=name, content=content)

    def read(self, remote_dir, name):
        return self.uapi("Fileman", "get_file_content", dir=remote_dir, file=name)["content"]

    def mkdir(self, path):
        parent, name = path.rsplit("/", 1)
        return self.api2("Fileman", "mkdir", path=parent, name=name)

    def extract(self, archive, dest):
        return self.api2("Fileman", "fileop", op="extract", sourcefiles=archive, destfiles=dest, doubledecode=0)

    def delete(self, path):
        rel = path.replace(self.home + "/", "")
        if rel in PROTECTED or any(rel == p or p.startswith(rel.rstrip("/") + "/") for p in PROTECTED):
            raise PermissionError(f"refusing to delete protected path {path}")
        return self.api2("Fileman", "fileop", op="unlink", sourcefiles=path, doubledecode=0)

    # ---- CloudLinux app selector ----
    def selector(self, method, params=None):
        data = {"command": "cloudlinux-selector", "method": method}
        for k, v in (params or {}).items():
            data[f"params[{k}]"] = v
        r = self.s.post(f"{self.base}{self.tok}/3rdparty/cloudlinux/cloudlinux-selector.cgi?cgiaction=sendRequest",
                        data=data, timeout=1800)
        try:
            d = r.json()
        except Exception:
            raise RuntimeError(r.text[:500])
        if d.get("result") != "success":
            raise RuntimeError(f"selector {method}: {d}")
        return d


if __name__ == "__main__":
    c = CPanel()
    args = sys.argv[1:]
    if args and args[0] == "uapi":
        print(json.dumps(c.uapi(args[1], args[2], **dict(a.split("=", 1) for a in args[3:])), indent=1))
    elif args and args[0] == "selector":
        print(json.dumps(c.selector(args[1], dict(a.split("=", 1) for a in args[2:])), indent=1))
