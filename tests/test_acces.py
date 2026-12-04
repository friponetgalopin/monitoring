"""Verrou par code d'accès (STACK.md §8) : tout est fermé sans le cookie, 5 essais ratés par IP → 15 min."""

from datetime import UTC, datetime, timedelta

from app import acces, db


def test_sans_cookie_page_redirige_vers_le_code(client):
    r = client.get("/machine?x=1", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/code?next=%2Fmachine%3Fx%3D1"


def test_sans_cookie_htmx_et_api(client):
    assert client.get("/", headers={"HX-Request": "true"}).headers["hx-redirect"] == "/code"
    assert client.get("/api/x").status_code == 401


def test_ouverts_sans_cookie(client):
    assert client.get("/healthz").status_code == 200
    assert client.get("/static/css/app.css").status_code == 200
    assert client.get("/code").status_code == 200


def test_bon_code_pose_le_cookie(client, conn):
    code = acces.lisible(db.setting(conn, "access_code")).lower()  # tirets et minuscules acceptés
    r = client.post("/code", data={"code": code, "next": "/machine"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/machine"
    assert "httponly" in r.headers["set-cookie"].lower()
    assert client.get("/machine").status_code == 200


def test_mauvais_code(client):
    r = client.post("/code", data={"code": "AAAA-AAAA-AAAA"})
    assert r.status_code == 400 and "ne marche pas" in r.text


def test_cinq_echecs_bloquent_meme_le_bon_code(client, conn):
    for _ in range(5):
        client.post("/code", data={"code": "faux"})
    r = client.post("/code", data={"code": db.setting(conn, "access_code")})
    assert r.status_code == 429 and "Réessaie dans 15 min" in r.text


def test_blocage_leve_apres_15_minutes(conn):
    vieux = (datetime.now(UTC) - timedelta(minutes=16)).strftime("%Y-%m-%d %H:%M:%S")
    conn.executemany("INSERT INTO attempt VALUES (?, ?)", [("1.2.3.4", vieux)] * 5)
    assert acces.minutes_de_blocage(conn, "1.2.3.4", datetime.now(UTC)) == 0


def test_next_externe_ignore(client, conn):
    r = client.post(
        "/code", data={"code": db.setting(conn, "access_code"), "next": "//exemple.fr"}, follow_redirects=False
    )
    assert r.headers["location"] == "/"


def test_nouveau_code_deconnecte(entre, conn):
    assert entre.get("/").status_code == 200
    acces.preparer(conn, nouveau=True)
    assert entre.get("/", follow_redirects=False).status_code == 303


def test_code_long_et_lisible():
    code = acces.nouveau_code()
    assert len(code) == 12 and set(code) <= set(acces.ALPHABET)
    assert acces.normaliser(acces.lisible(code).lower()) == code
