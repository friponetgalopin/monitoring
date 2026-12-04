"""Chaque route a un test nominal et un test de refus (non connecté, formulaire invalide, introuvable)."""

from app import config, exemple


def test_accueil_vide(entre):
    r = entre.get("/")
    assert r.status_code == 200
    assert "Aucun site pour l'instant" in r.text
    assert "/static/css/app.css?v=" in r.text


def test_accueil_avec_donnees(entre, conn):
    exemple.remplir(conn)
    r = entre.get("/")
    assert r.status_code == 200 and "ebgn" in r.text and "vues en 30 jours" in r.text
    assert 'aria-label="ne répond pas"' in r.text  # iodej est tombé dans les données d'exemple


def test_site(entre, conn):
    exemple.remplir(conn)
    r = entre.get("/site/ebgn")
    assert r.status_code == 200 and "/projets" in r.text and "google.com" in r.text


def test_site_inconnu(entre):
    assert entre.get("/site/personne").status_code == 404


def test_machine(entre, conn):
    assert "Pas encore de mesure" in entre.get("/machine").text
    exemple.remplir(conn)
    r = entre.get("/machine")
    assert r.status_code == 200 and "<polyline" in r.text and "iodej" in r.text


def test_entetes_de_securite(client):
    h = client.get("/code").headers
    assert "default-src 'self'" in h["content-security-policy"]
    assert "unsafe-inline" not in h["content-security-policy"]
    assert h["x-content-type-options"] == "nosniff"


def test_statique_versionne_immuable(client):
    r = client.get("/static/css/app.css?v=x")
    assert r.status_code == 200 and "immutable" in r.headers["cache-control"]


def test_introuvable(entre):
    r = entre.get("/nulle-part")
    assert r.status_code == 404 and "Rien ici" in r.text


def test_introuvable_htmx(entre):
    r = entre.get("/nulle-part", headers={"HX-Request": "true"})
    assert r.status_code == 404 and "<html" not in r.text


def test_sante(client, data_dir):
    assert client.get("/healthz").json() == {"ok": True}
    assert client.get("/healthz/lb").status_code == 200
    (data_dir / f"drain-{config.PORT}").touch()
    assert client.get("/healthz/lb").status_code == 503
    assert client.get("/healthz").status_code == 200


def test_robots(client, monkeypatch):
    assert "Allow: /" in client.get("/robots.txt").text
    monkeypatch.setattr(config, "PUBLIC", False)
    assert "Disallow: /" in client.get("/robots.txt").text
    assert client.get("/code").headers["x-robots-tag"].startswith("noindex")


def test_pwa(client):
    m = client.get("/manifest.webmanifest")
    assert m.status_code == 200 and m.json()["name"] == config.TITLE
    sw = client.get("/sw.js")
    assert sw.status_code == 200 and sw.headers["cache-control"] == "no-cache"
