"""Lecture des journaux Caddy : ce qui compte comme page vue, reprise à la bonne position, aucune IP gardée."""

import json
from datetime import date

import pytest

from app import config, db, trafic

TS = 1764849600  # 2025-12-04 12:00 UTC


def ligne(uri="/", status=200, ua="Mozilla/5.0 (iPhone) Mobile", ctype="text/html; charset=utf-8", **headers):
    h = {"User-Agent": [ua], **{k: [v] for k, v in headers.items()}}
    e = {
        "ts": TS,
        "request": {"client_ip": "203.0.113.9", "method": "GET", "host": "www.ebgn.fr", "uri": uri, "headers": h},
        "status": status,
        "resp_headers": {"Content-Type": [ctype]},
    }
    return json.dumps(e).encode()


def sel(_jour):
    return "sel"


def test_page_vue():
    v = trafic.vue(ligne("/projets?x=1", Referer="https://www.google.com/search"), "ebgn", sel)
    assert v[:5] == ("2025-12-04", "ebgn", "/projets", "google.com", "mobile")
    assert "203.0.113.9" not in v[5] and len(v[5]) == 16


@pytest.mark.parametrize(
    "brute",
    [
        ligne("/static/css/app.css", ctype="text/css"),
        ligne("/healthz", ctype="application/json"),
        ligne("/absent", status=404),
        ligne("/", ua="Googlebot/2.1"),
        ligne("/", ua="curl/8.0"),
        ligne("/partials/x", **{"Hx-Request": "true"}),
        b"pas du json",
    ],
)
def test_pas_une_page_vue(brute):
    assert trafic.vue(brute, "ebgn", sel) is None


def test_referent_du_site_lui_meme_ignore():
    assert trafic.vue(ligne(Referer="https://ebgn.fr/cv"), "ebgn", sel)[3] == ""


def test_lecture_reprend_ou_elle_sest_arretee(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CADDY_LOGS", tmp_path)
    journal = tmp_path / "ebgn.access.log"
    journal.write_bytes(ligne("/a") + b"\n" + ligne("/b") + b"\n" + ligne("/c")[:20])  # dernière ligne en cours
    assert trafic.lire_journaux(conn) == 2
    assert trafic.lire_journaux(conn) == 0
    journal.write_bytes(journal.read_bytes()[:-20] + ligne("/c") + b"\n")
    assert trafic.lire_journaux(conn) == 1
    journal.unlink()
    journal.write_bytes(ligne("/d") + b"\n")  # fichier renouvelé par Caddy : nouvel inode
    assert trafic.lire_journaux(conn) == 1
    assert [r["path"] for r in conn.execute("SELECT path FROM view ORDER BY id")] == ["/a", "/b", "/c", "/d"]


def test_visiteur_compte_une_fois_par_jour(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CADDY_LOGS", tmp_path)
    (tmp_path / "ebgn.access.log").write_bytes(b"\n".join([ligne("/a"), ligne("/b"), ligne("/c")]) + b"\n")
    trafic.lire_journaux(conn)
    assert trafic.totaux(conn, "ebgn", "2025-01-01") == {"vues": 3, "visiteurs": 1}


def test_purge_des_vieux_sels(conn):
    for j in ("2026-12-01", "2026-12-03", "2026-12-04"):
        db.set_setting(conn, f"sel:{j}", "x")
    trafic.purger(conn, date(2026, 12, 4))
    restants = {r["key"] for r in conn.execute("SELECT key FROM settings WHERE key LIKE 'sel:%'")}
    assert restants == {"sel:2026-12-03", "sel:2026-12-04"}


def test_classement_et_jours(conn):
    conn.executemany(
        "INSERT INTO view(day, site, path, referrer, device, visitor) VALUES (?, 'ebgn', ?, '', 'mobile', 'v')",
        [("2026-12-03", "/"), ("2026-12-04", "/"), ("2026-12-04", "/cv")],
    )
    assert trafic.classement(conn, "ebgn", "pages", "2026-12-01") == [("/", 2), ("/cv", 1)]
    jours = trafic.jours(date(2026, 12, 4), 3)
    assert trafic.vues_par_jour(conn, "ebgn", jours) == [("2026-12-02", 0), ("2026-12-03", 1), ("2026-12-04", 2)]
