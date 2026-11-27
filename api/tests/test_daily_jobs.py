"""BE-09 run-daily-jobs (specs/backend/09_notifications_messages.md contract 2), on staging, rolled back.
The real jobs run on a far-future date so only rows made by the test could match."""
from datetime import date

from app import cli

DAY = date(2097, 6, 1)


def test_all_five_run_in_order(db):
    seen = []
    jobs = {name: (lambda n: (lambda d, day: seen.append((n, day)) or 0))(name) for name in cli.DAILY_JOBS}
    results = cli.daily_jobs(db, DAY, jobs)
    assert [r[0] for r in results] == list(cli.DAILY_JOBS) == [
        "expire-members", "queue-renewal-reminders", "cancel-unpaid-registrations", "cancel-stale-payments",
        "reconcile-payments"]
    assert seen == [(n, DAY) for n in cli.DAILY_JOBS]
    assert all(ok for _, ok, _ in results)


def test_failing_job_reported_others_still_run(db):
    seen = []

    def job(name):
        def run(d, day):
            seen.append(name)
            if name == "queue-renewal-reminders":
                raise RuntimeError("made to fail")
            return 0
        return run
    results = cli.daily_jobs(db, DAY, {n: job(n) for n in cli.DAILY_JOBS})
    assert seen == list(cli.DAILY_JOBS)
    status = {name: ok for name, ok, _ in results}
    assert status["queue-renewal-reminders"] is False and sum(status.values()) == 4
    assert "made to fail" in dict((n, out) for n, _, out in results)["queue-renewal-reminders"]


def test_real_jobs_are_wired():
    jobs = cli._job_functions()
    assert set(jobs) == set(cli.DAILY_JOBS) and all(callable(f) for f in jobs.values())


def test_exit_code_one_when_a_job_fails(monkeypatch, capsys):
    def fake(db, day, jobs=None):
        return [("expire-members", True, "0"), ("queue-renewal-reminders", False, "RuntimeError: x"),
                ("cancel-unpaid-registrations", True, "0"), ("cancel-stale-payments", True, "0"),
                ("reconcile-payments", True, "0")]
    monkeypatch.setattr(cli, "daily_jobs", fake)
    assert cli.main(["run-daily-jobs", "--date", str(DAY)]) == 1
    out = capsys.readouterr().out
    assert "queue-renewal-reminders: FAILED" in out and out.count(": ok") == 4
    monkeypatch.setattr(cli, "daily_jobs", lambda db, day, jobs=None: [("expire-members", True, "0")])
    assert cli.main(["run-daily-jobs", "--date", str(DAY)]) == 0
