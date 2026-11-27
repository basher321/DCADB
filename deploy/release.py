#!/usr/bin/env python3
"""Production release from a git tag (specs/backend/11_go_live.md contract 7; plan section 5).
Run by the owner on this PC, from a terminal:  python deploy/release.py vX.Y.Z

1. Refuses without a terminal, or unless the tag looks like vMAJOR.MINOR.PATCH and exists.
2. Shows the commits since the release now running and the migrations live has not applied.
3. Asks you to type the tag again.
4. Backs up production (dcab_backup.py on the server); a failed backup stops here.
5. Exports the tag (git archive) - the working copy is never deployed.
6. Applies new migrations to dcenter_dcab from the tag; a failing file is rolled back by the runner
   and the release stops before any code changes (the old code keeps running).
7. Deploys the API (pip only when requirements.txt changed) and records the tag in ~/dcab_api/RELEASE.
8. Builds and deploys the website from the tag.
9. Waits up to 30 s for https://api.dcaban.org/api/health/db and https://dcaban.org/.
Any failure after step 6 prints the rollback command. Never loads sample data.
"""
import base64
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from cpanel import CPanel  # noqa: E402

TAG_RE = re.compile(r"^v\d+\.\d+\.\d+$")
APP_ROOT = "dcab_api"
HEALTH = ("https://api.dcaban.org/api/health/db", "https://dcaban.org/")
PY = sys.executable


def say(msg: str) -> None:
    print(f"==> {msg}", flush=True)


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def check_tag(tag: str) -> None:
    if not sys.stdin.isatty():
        sys.exit("refused: run this from a terminal")
    if not TAG_RE.fullmatch(tag or ""):
        sys.exit("refused: the tag must look like v1.2.3")
    if subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}"], cwd=ROOT,
                      capture_output=True).returncode != 0:
        sys.exit(f"refused: tag {tag} does not exist (git tag {tag} first)")


def current_release(c) -> str | None:
    try:
        t = c.read(f"{c.home}/{APP_ROOT}", "RELEASE").strip()
        return t if TAG_RE.fullmatch(t) else None
    except Exception:
        return None


def export(tag: str) -> pathlib.Path:
    out = pathlib.Path(tempfile.mkdtemp(prefix=f"dcab_{tag}_"))
    z = out / "src.zip"
    subprocess.run(["git", "archive", "--format=zip", "-o", str(z), tag], cwd=ROOT, check=True)
    with zipfile.ZipFile(z) as f:
        f.extractall(out / "tree")
    z.unlink()
    return out / "tree"


def run_tool(*args: str) -> None:
    say(" ".join(args))
    subprocess.run([PY, *args], cwd=ROOT, check=True)


def server_script(c, local: pathlib.Path, args: str = "") -> int:
    c.mkdir(f"{c.home}/{APP_ROOT}/deploy_tools")
    c.write(f"{c.home}/{APP_ROOT}/deploy_tools", local.name, local.read_text(encoding="utf-8"))
    r = c.selector("run-script", {"interpreter": "python", "app-root": APP_ROOT,
                                  "script-name": f"deploy_tools/{local.name}", "additional-params": args})
    text = base64.b64decode(r.get("data", "")).decode("utf-8", "replace")
    m = re.search(r"returncode:\s*(-?\d+)\s*\nstdout:\n(.*?)\nstderr:\n(.*)", text, re.S)
    if not m:
        print(text)
        return 1
    print(m.group(2).rstrip())
    if m.group(3).strip():
        print(m.group(3).strip(), file=sys.stderr)
    return int(m.group(1))


def healthy(timeout: int = 30) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        ok = True
        for url in HEALTH:
            try:
                with urllib.request.urlopen(url, timeout=10) as r:
                    ok = ok and r.status == 200
            except Exception:
                ok = False
        if ok:
            return True
        time.sleep(3)
    return False


def main(argv) -> int:
    if len(argv) != 1:
        print("usage: python deploy/release.py vX.Y.Z")
        return 2
    tag = argv[0]
    check_tag(tag)
    c = CPanel()
    previous = current_release(c)
    say(f"production now runs {previous or '(no tagged release yet)'}; releasing {tag}")
    print(git("log", "--oneline", f"{previous}..{tag}") if previous else git("log", "--oneline", "-15", tag))
    src = export(tag)
    say("migrations live has not applied yet (dry run):")
    subprocess.run([PY, "tools/remote_db.py", "migrate", "--live", "--dry-run", "--src", str(src)], cwd=ROOT)
    if input(f"\nType the tag again to release it to PRODUCTION ({tag}): ").strip() != tag:
        say("not confirmed; nothing changed")
        return 1
    say("1/5 backing up production")
    if server_script(c, ROOT / "deploy" / "backup" / "dcab_backup.py") != 0:
        say("backup failed; nothing changed")
        return 1
    rollback = f"python deploy/rollback.py {previous}" if previous else "(no earlier release to roll back to)"
    try:
        say("2/5 applying new migrations to dcenter_dcab")
        run_tool("tools/remote_db.py", "migrate", "--live", "--src", str(src))
    except subprocess.CalledProcessError:
        say("migration failed and was rolled back; the old code is still running. Fix on staging and tag again.")
        return 1
    try:
        pip = []
        if previous and subprocess.run(["git", "diff", "--quiet", previous, tag, "--", "api/requirements.txt"],
                                       cwd=ROOT).returncode != 0:
            pip = ["--pip"]
        say("3/5 deploying the API")
        run_tool("tools/deploy_api.py", "--src", str(src), "--release", tag, *pip)
        say("4/5 building and deploying the website")
        run_tool("tools/deploy_web.py", "--src", str(src))
    except subprocess.CalledProcessError:
        say(f"deploy failed. Roll back with: {rollback}")
        return 1
    say("5/5 waiting for health checks")
    if not healthy():
        say(f"health check failed for {', '.join(HEALTH)}. Roll back with: {rollback}")
        return 1
    say(f"released {tag}: {', '.join(HEALTH)} answer 200")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
