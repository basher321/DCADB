"""Load the API settings for jobs and admin tools run outside the web app (cron, run-script).

Reads ~/.dcab_api.env (mode 600, written by tools/deploy_api.py --env) into the environment,
then makes the api package importable. Values are never printed.
"""
import os
import pathlib
import sys

ENV_FILE = pathlib.Path(os.path.expanduser("~/.dcab_api.env"))


def load() -> None:
    if not ENV_FILE.exists():
        sys.exit("~/.dcab_api.env is missing: run tools/deploy_api.py --env")
    for line in ENV_FILE.read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
