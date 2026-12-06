"""Settings > Backup (specs/backend/22_manual_backup.md). The backup script itself is not run here
(it dumps the live database); its run is replaced by the output it prints. Rolled back."""
import pytest
from sqlalchemy import text

from app.core.errors import AppError
from app.services import backup_service

OUTPUT = """2026-12-06 10:00:00 dumping dcenter_dcab to /home/dcenter/dcab_backups/prod/db/dcenter_dcab_20261206_1000.dump
2026-12-06 10:00:01 checking the dump with pg_restore --list
2026-12-06 10:00:01 dump ok: dcenter_dcab_20261206_1000.dump (512000 bytes)
2026-12-06 10:00:01 copying /home/dcenter/dcab_files/live to /home/dcenter/dcab_backups/prod/files/20261206 (unchanged files linked to 20261202)
2026-12-06 10:00:02 files ok: 7 copied, 60 linked
2026-12-06 10:00:02 rotation skipped (manual backup)
2026-12-06 10:00:02 backup finished
"""


@pytest.fixture()
def live(tmp_path, monkeypatch):
    s = tmp_path / "dcab_backup.py"
    s.write_text("# stand-in\n")
    monkeypatch.setattr(backup_service, "HOME", tmp_path)
    monkeypatch.setattr(backup_service, "script", lambda: s)
    monkeypatch.setattr(backup_service, "is_production", lambda: True)
    runs = []
    monkeypatch.setattr(backup_service, "_run", lambda: runs.append(1) or OUTPUT)
    return runs


def test_admin_makes_backup(client, db, signed_in, live):
    uid, _, h = signed_in("admin")
    r = client.post("/v1/admin/backup", headers=h)
    assert r.status_code == 200, r.text
    assert r.json() == {"database_file": "/home/dcenter/dcab_backups/prod/db/dcenter_dcab_20261206_1000.dump",
                        "database_bytes": 512000, "files_folder": "/home/dcenter/dcab_backups/prod/files/20261206",
                        "files_copied": 67}
    assert live == [1]
    row = db.execute(text("SELECT actor_role, entity_type, details FROM dcab.audit_logs "
                          "WHERE action = 'backup.created' AND actor_user_id = :u"), {"u": uid}).one()
    assert row.actor_role == "admin" and row.entity_type == "backup" and row.details["files_copied"] == 67
    _, _, sa = signed_in("super_admin")
    assert client.post("/v1/admin/backup", headers=sa).status_code == 200


def test_only_admins(client, signed_in, live):
    for role in ("member", "content_editor", "finance"):
        _, _, h = signed_in(role)
        assert client.post("/v1/admin/backup", headers=h).status_code == 403
    assert client.post("/v1/admin/backup").status_code == 401
    assert live == []


def test_live_only_and_failures(client, signed_in, live, monkeypatch):
    _, _, h = signed_in("admin")
    monkeypatch.setattr(backup_service, "is_production", lambda: False)
    r = client.post("/v1/admin/backup", headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "backup_live_only"
    monkeypatch.setattr(backup_service, "is_production", lambda: True)

    def failed():
        raise AppError("backup_failed", "The backup failed: pg_dump: x. Nothing was deleted.", 500)
    monkeypatch.setattr(backup_service, "_run", failed)
    r = client.post("/v1/admin/backup", headers=h)
    assert r.status_code == 500 and r.json()["error"]["code"] == "backup_failed"
    monkeypatch.setattr(backup_service, "_run", lambda: "something unexpected")
    assert client.post("/v1/admin/backup", headers=h).json()["error"]["code"] == "backup_failed"
    assert live == []


def test_parse_reads_script_lines():
    assert backup_service.parse(OUTPUT)["files_folder"].endswith("/files/20261206")
    with pytest.raises(AppError):
        backup_service.parse("dump ok: x (1 bytes)")
