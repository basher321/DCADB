"""API tests run ON THE SERVER against dcenter_staging (sample data from DB-09), started by
tools/test_api.py through api/tests/run_server_tests.py. Every test runs inside one database
transaction that is rolled back afterwards, so tests leave no trace even when an endpoint
commits (commits become savepoints)."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import engine, get_db
from app.main import app


@pytest.fixture()
def db():
    conn = engine.connect()
    outer = conn.begin()
    session = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
        outer.rollback()
        conn.close()


@pytest.fixture()
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    try:
        yield TestClient(app, client=("203.0.113.9", 50000))
    finally:
        app.dependency_overrides.clear()
