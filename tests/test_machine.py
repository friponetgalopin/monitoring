"""Mesures de la machine et des projets, et alertes : au 2ᵉ échec d'affilée, puis au retour."""

from datetime import UTC, datetime, timedelta

import pytest

from app import config, machine


@pytest.fixture
def alertes(monkeypatch):
    envoyees = []
    monkeypatch.setattr(machine, "alerter", lambda titre, message, priorite=4: envoyees.append(titre))
    return envoyees


@pytest.fixture
def vps(tmp_path, monkeypatch):
    """Un faux VPS : registre des ports, site Caddy et cgroups du projet ebgn."""
    (tmp_path / "ports").write_text("ebgn 8000\niodej 8010\n")
    (tmp_path / "sites").mkdir()
    (tmp_path / "sites/ebgn.caddy").write_text("ebgn.fr, www.autre.fr {\n    encode zstd gzip\n}\n")
    for port, mem, usec in ((8000, 50, 1000), (8001, 30, 500)):
        d = tmp_path / f"cg/system-ebgn.slice/ebgn@{port}.service"
        d.mkdir(parents=True)
        (d / "memory.current").write_text(f"{mem}\n")
        (d / "cpu.stat").write_text(f"usage_usec {usec}\nuser_usec 1\n")
    monkeypatch.setattr(config, "PORTS_FILE", tmp_path / "ports")
    monkeypatch.setattr(config, "CADDY_SITES", tmp_path / "sites")
    monkeypatch.setattr(config, "CGROUPS", tmp_path / "cg")
    monkeypatch.setattr(machine.psutil, "cpu_percent", lambda interval=None: 12.0)
    return tmp_path


def test_lecture_du_vps(vps):
    assert machine.projets() == [("ebgn", 8000), ("iodej", 8010)]
    assert machine.domaine("ebgn") == "ebgn.fr" and machine.domaine("iodej") is None
    assert machine.ressources("ebgn", 8000) == (80, 1500)
    assert machine.ressources("iodej", 8010) == (None, None)


def test_alerte_au_deuxieme_echec_puis_au_retour(conn, vps, alertes, monkeypatch):
    t0 = datetime(2026, 12, 4, 12, tzinfo=UTC)
    for i, iodej_up in enumerate([True, False, False, False, True, True]):
        monkeypatch.setattr(machine, "repond", lambda nom, port, up=iodej_up: nom == "ebgn" or up)
        machine.mesurer(conn, t0 + timedelta(minutes=i))
    assert alertes == ["iodej ne répond plus", "iodej répond de nouveau"]


def test_un_seul_echec_ne_previent_pas(conn, vps, alertes, monkeypatch):
    t0 = datetime(2026, 12, 4, 12, tzinfo=UTC)
    for i, up in enumerate([True, False, True]):
        monkeypatch.setattr(machine, "repond", lambda nom, port, up=up: up)
        machine.mesurer(conn, t0 + timedelta(minutes=i))
    assert alertes == []


def test_disque_plein_une_seule_alerte(conn, vps, alertes, monkeypatch):
    monkeypatch.setattr(machine, "repond", lambda nom, port: True)
    t0 = datetime(2026, 12, 4, 12, tzinfo=UTC)
    for i, pct in enumerate([80, 91, 92, 70, 95]):
        monkeypatch.setattr(machine.psutil, "disk_usage", lambda _p, pct=pct: type("D", (), {"percent": pct}))
        machine.mesurer(conn, t0 + timedelta(minutes=i))
    assert alertes == ["Disque presque plein", "Disque presque plein"]


def test_cpu_par_projet_et_reseau(conn, monkeypatch):
    rows = [("2026-12-04 12:00:00", 0, 100), ("2026-12-04 12:01:00", 60_000_000, 300)]
    for at, usec, net in rows:
        conn.execute("INSERT INTO project_sample VALUES (?, 'ebgn', 1, 10, ?)", (at, usec))
        conn.execute("INSERT INTO machine_sample VALUES (?, 1, 1, 1, ?, ?)", (at, net, net))
    monkeypatch.setattr(machine.psutil, "cpu_count", lambda: 2)  # 1 cœur occupé pendant 1 min sur 2 → 50 %
    assert machine.etat_projets(conn)["ebgn"]["cpu"] == pytest.approx(50)
    assert machine.reseau(conn, datetime(2026, 12, 4, tzinfo=UTC)) == (200, 200)


def test_purge_apres_7_jours(conn, vps, alertes, monkeypatch):
    monkeypatch.setattr(machine, "repond", lambda nom, port: True)
    machine.mesurer(conn, datetime(2026, 11, 1, tzinfo=UTC))
    machine.mesurer(conn, datetime(2026, 12, 4, tzinfo=UTC))
    assert conn.execute("SELECT count(*) FROM machine_sample").fetchone()[0] == 1
