"""Trafic des sites, lu dans les journaux d'accès JSON de Caddy (STACK.md §14).

Aucun script dans les sites, aucun cookie, et l'IP n'est jamais stockée : un visiteur est une empreinte
sha256(sel du jour + IP + navigateur), donc compté une fois par jour, sans pouvoir être suivi d'un jour à l'autre.
"""

import hashlib
import json
import re
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit

from app import config, db

BOTS = re.compile(
    r"bot|crawl|spider|slurp|preview|monitor|uptime|scan|curl|wget|python|httpx|go-http|java/|headless|lighthouse",
    re.IGNORECASE,
)
EXCLUS = ("/static/", "/healthz", "/api/", "/partials/")
GARDE_JOURS = 400


def _sel(conn: sqlite3.Connection, jour: str, sels: dict[str, str]) -> str:
    if jour not in sels:
        sels[jour] = db.setting(conn, f"sel:{jour}") or secrets.token_hex(16)
        db.set_setting(conn, f"sel:{jour}", sels[jour])
    return sels[jour]


def _entete(headers: dict, nom: str) -> str:
    valeurs = headers.get(nom) or [""]
    return valeurs[0]


def vue(ligne: bytes, site: str, sel_du_jour) -> tuple | None:
    """Ligne du journal → (jour, site, chemin, référent, appareil, visiteur), ou None si pas une page vue."""
    try:
        e = json.loads(ligne)
        r = e["request"]
    except (ValueError, KeyError, TypeError):
        return None
    h = r.get("headers") or {}
    type_contenu = _entete(e.get("resp_headers") or {}, "Content-Type")
    path = urlsplit(r.get("uri", "")).path
    ua = _entete(h, "User-Agent")
    if (
        r.get("method") != "GET"
        or e.get("status") != 200
        or not type_contenu.startswith("text/html")
        or path.startswith(EXCLUS)
        or "Hx-Request" in h  # fragment HTMX : pas une page
        or not ua
        or BOTS.search(ua)
    ):
        return None
    hote = (r.get("host") or "").removeprefix("www.")
    referent = (urlsplit(_entete(h, "Referer")).hostname or "").removeprefix("www.")
    if referent == hote:
        referent = ""
    jour = datetime.fromtimestamp(e.get("ts", 0), config.TZ).date().isoformat()
    ip = r.get("client_ip") or r.get("remote_ip") or ""
    visiteur = hashlib.sha256(f"{sel_du_jour(jour)}{ip}{ua}".encode()).hexdigest()[:16]
    appareil = "mobile" if "Mobi" in ua else "ordinateur"
    return jour, site, path[:300], referent, appareil, visiteur


def lire_journaux(conn: sqlite3.Connection) -> int:
    """Lit la suite de chaque journal depuis la dernière position connue ; renvoie le nombre de pages vues ajoutées."""
    sels: dict[str, str] = {}
    ajoutees = 0
    for fichier in sorted(config.CADDY_LOGS.glob("*.access.log")):
        site = fichier.name.removesuffix(".access.log")
        st = fichier.stat()
        pos = conn.execute("SELECT inode, offset FROM log_position WHERE file = ?", (fichier.name,)).fetchone()
        # raccourci : quand Caddy renouvelle le fichier (50 Mo), la fin de l'ancien n'est pas lue ; rare ici.
        debut = pos["offset"] if pos and pos["inode"] == st.st_ino and pos["offset"] <= st.st_size else 0
        with fichier.open("rb") as f:
            f.seek(debut)
            donnees = f.read()
        fin = donnees.rfind(b"\n") + 1  # une ligne en cours d'écriture attendra le passage suivant
        with db.transaction(conn):
            lignes = [
                v for ligne in donnees[:fin].splitlines() if (v := vue(ligne, site, lambda j: _sel(conn, j, sels)))
            ]
            conn.executemany(
                "INSERT INTO view(day, site, path, referrer, device, visitor) VALUES (?, ?, ?, ?, ?, ?)", lignes
            )
            conn.execute(
                "INSERT INTO log_position(file, inode, offset) VALUES (?, ?, ?)"
                " ON CONFLICT(file) DO UPDATE SET inode = excluded.inode, offset = excluded.offset",
                (fichier.name, st.st_ino, debut + fin),
            )
        ajoutees += len(lignes)
    purger(conn, datetime.now(config.TZ).date())
    return ajoutees


def purger(conn: sqlite3.Connection, aujourdhui: date) -> None:
    """Les pages vues de plus de 400 jours et les sels de plus de 2 jours (un vieux sel ne doit plus exister)."""
    conn.execute("DELETE FROM view WHERE day < ?", ((aujourdhui - timedelta(days=GARDE_JOURS)).isoformat(),))
    garde = {(aujourdhui - timedelta(days=n)).isoformat() for n in range(2)}
    for row in conn.execute("SELECT key FROM settings WHERE key LIKE 'sel:%'").fetchall():
        if row["key"][4:] not in garde:
            conn.execute("DELETE FROM settings WHERE key = ?", (row["key"],))


# ——— lecture pour les écrans ———


def jours(fin: date, n: int) -> list[str]:
    return [(fin - timedelta(days=i)).isoformat() for i in range(n - 1, -1, -1)]


def sites_vus(conn: sqlite3.Connection) -> list[str]:
    return [r["site"] for r in conn.execute("SELECT DISTINCT site FROM view ORDER BY site")]


def totaux(conn: sqlite3.Connection, site: str, depuis: str) -> dict:
    """Vues et visiteurs depuis une date. Un visiteur compte une fois par jour (le sel change chaque jour)."""
    row = conn.execute(
        "SELECT count(*) AS vues, count(DISTINCT day || visitor) AS visiteurs FROM view WHERE site = ? AND day >= ?",
        (site, depuis),
    ).fetchone()
    return {"vues": row["vues"], "visiteurs": row["visiteurs"]}


def vues_par_jour(conn: sqlite3.Connection, site: str, liste_jours: list[str]) -> list[tuple[str, int]]:
    rows = conn.execute(
        "SELECT day, count(*) AS n FROM view WHERE site = ? AND day >= ? GROUP BY day", (site, liste_jours[0])
    )
    compte = {r["day"]: r["n"] for r in rows}
    return [(j, compte.get(j, 0)) for j in liste_jours]


COLONNES = {"pages": "path", "referents": "referrer", "appareils": "device"}


def classement(conn: sqlite3.Connection, site: str, quoi: str, depuis: str, n: int = 10) -> list[tuple[str, int]]:
    colonne = COLONNES[quoi]  # nom de colonne choisi dans une liste fixe, jamais venu de l'utilisateur
    rows = conn.execute(
        f"SELECT {colonne} AS cle, count(*) AS n FROM view WHERE site = ? AND day >= ? AND {colonne} != ''"
        f" GROUP BY {colonne} ORDER BY n DESC, cle LIMIT ?",
        (site, depuis, n),
    )
    return [(r["cle"], r["n"]) for r in rows]
