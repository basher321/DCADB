#!/usr/bin/env python3
"""Roll production code back to an earlier tag (specs/backend/11_go_live.md contract 8).
Run by the owner on this PC, from a terminal:  python deploy/rollback.py vX.Y.Z

Exports the tag, reinstalls the API packages, deploys the API and the website, records the tag, and
checks health. It never touches the database: migrations only add things, so older code still works.
"""
import subprocess
import sys

from release import CPanel, check_tag, current_release, export, healthy, run_tool, say  # same folder


def main(argv) -> int:
    if len(argv) != 1:
        print("usage: python deploy/rollback.py vX.Y.Z")
        return 2
    tag = argv[0]
    check_tag(tag)
    c = CPanel()
    now = current_release(c)
    say(f"production runs {now or '(unknown)'}; rolling the code back to {tag} (the database is not touched)")
    if input(f"Type the tag again to roll PRODUCTION back to it ({tag}): ").strip() != tag:
        say("not confirmed; nothing changed")
        return 1
    src = export(tag)
    try:
        run_tool("tools/deploy_api.py", "--src", str(src), "--release", tag, "--pip")
        run_tool("tools/deploy_web.py", "--src", str(src))
    except subprocess.CalledProcessError:
        say("rollback deploy failed; see the output above")
        return 1
    if not healthy():
        say("health check failed after the rollback")
        return 1
    say(f"production code is back on {tag}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
