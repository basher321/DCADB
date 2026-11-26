"""Run the API test suite on the server (against dcenter_staging) and print the result.

usage: python tools/test_api.py [pytest args]
Deploy the API code first (tools/deploy_api.py); the tests run from the deployed copy.
Exit code = pytest's exit code.
"""
import base64, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from cpanel import CPanel

APP_ROOT = "dcab_api"


def main(argv):
    c = CPanel()
    r = c.selector("run-script", {"interpreter": "python", "app-root": APP_ROOT,
                                  "script-name": "tests/run_server_tests.py", "additional-params": " ".join(argv)})
    out = base64.b64decode(r.get("data", "")).decode("utf-8", "replace")
    m = re.search(r"returncode:\s*(-?\d+)\s*\nstdout:\n(.*?)\nstderr:\n(.*)", out, re.S)
    if not m:
        print(out)
        return 1
    print(m.group(2).rstrip())
    if m.group(3).strip():
        print(m.group(3).strip(), file=sys.stderr)
    return int(m.group(1))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
