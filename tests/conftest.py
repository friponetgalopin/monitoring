import pytest
from fastapi.testclient import TestClient

from app import acces, config, db
from app.main import app


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """Base temporaire : chaque test part d'un DATA_DIR vide."""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.sqlite3")
    db.init()
    c = db.connect()
    acces.preparer(c)
    c.close()
    return tmp_path


@pytest.fixture
def client(data_dir):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def conn(data_dir):
    c = db.connect()
    yield c
    c.close()


@pytest.fixture
def entre(client, conn):
    """Client qui a déjà saisi le code d'accès (cookie posé)."""
    client.cookies.set(acces.COOKIE, acces.jeton(conn))
    return client
