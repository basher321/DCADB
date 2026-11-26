"""Create (or promote) a super admin on the LIVE site and print their one-time setup link.

usage: python tools/create_admin.py <email> <full name>
Runs api/jobs/create_admin.py on the server. The person opens the link (24 hours, once) and
chooses their own password; nobody else ever knows it. Deploy the API first.
"""
import base64, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from cpanel import CPanel


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    c = CPanel()
    args = " ".join(a.replace('"', "") for a in argv)
    r = c.selector("run-script", {"interpreter": "python", "app-root": "dcab_api",
                                  "script-name": "jobs/create_admin.py", "additional-params": args})
    out = base64.b64decode(r.get("data", "")).decode("utf-8", "replace")
    m = re.search(r"returncode:\s*(-?\d+)\s*\nstdout:\n(.*?)\nstderr:\n(.*)", out, re.S)
    print(m.group(2).strip() if m else out)
    if m and m.group(3).strip():
        print(m.group(3).strip(), file=sys.stderr)
    return int(m.group(1)) if m else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
