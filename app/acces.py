"""Verrou par code d'accès (STACK.md §8) : un seul code partagé, demandé pour tout le site.

Plus long que le défaut (12 caractères au lieu de 6) : monitoring montre toute la machine.
"""

import hashlib
import hmac
import math
import secrets
import sqlite3
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse

from app import config, db
from app.web import render

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sans 0/O ni 1/I
LONGUEUR = 12
ESSAIS = 5
FENETRE = timedelta(minutes=15)
COOKIE = "acces"
OUVERTS = {"/code", "/healthz", "/healthz/lb", "/robots.txt", "/manifest.webmanifest", "/sw.js"}

router = APIRouter()


def nouveau_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(LONGUEUR))


def lisible(code: str) -> str:
    """ABCD-EFGH-JKLM : plus facile à recopier."""
    return "-".join(code[i : i + 4] for i in range(0, len(code), 4))


def normaliser(saisie: str) -> str:
    """Insensible à la casse, aux espaces et aux tirets."""
    return "".join(c for c in saisie.upper() if c.isalnum())


def preparer(conn: sqlite3.Connection, nouveau: bool = False) -> str:
    """Crée le code et la clé de signature au premier lancement ; `nouveau` change le code (tous déconnectés)."""
    if nouveau or not db.setting(conn, "access_code"):
        db.set_setting(conn, "access_code", nouveau_code())
    if not db.setting(conn, "secret_key"):
        db.set_setting(conn, "secret_key", secrets.token_hex(32))
    return db.setting(conn, "access_code")


def jeton(conn: sqlite3.Connection) -> str:
    key, code = db.setting(conn, "secret_key", ""), db.setting(conn, "access_code", "")
    return hmac.new(key.encode(), code.encode(), hashlib.sha256).hexdigest()


def ouvert(path: str) -> bool:
    return path in OUVERTS or path.startswith("/static/")


def autorise(conn: sqlite3.Connection, cookie: str | None) -> bool:
    return bool(cookie) and hmac.compare_digest(cookie, jeton(conn))


def _iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%d %H:%M:%S")


def minutes_de_blocage(conn: sqlite3.Connection, ip: str, now: datetime) -> int:
    """0 si l'IP peut essayer ; sinon le nombre de minutes à attendre (arrondi au-dessus)."""
    conn.execute("DELETE FROM attempt WHERE at < ?", (_iso(now - FENETRE),))
    rows = conn.execute("SELECT at FROM attempt WHERE ip = ? ORDER BY at", (ip,)).fetchall()
    if len(rows) < ESSAIS:
        return 0
    libre = datetime.fromisoformat(rows[-ESSAIS]["at"]).replace(tzinfo=UTC) + FENETRE
    return max(1, math.ceil((libre - now).total_seconds() / 60))


def suite_sure(next_: str) -> str:
    """Seulement un chemin du site : jamais //autre-site.fr ni une URL complète."""
    return next_ if next_.startswith("/") and not next_.startswith("//") and "\\" not in next_ else "/"


@router.get("/code")
def page_code(request: Request, next: str = "/"):
    return render(request, "code.html", next=suite_sure(next))


@router.post("/code")
def entrer(request: Request, code: str = Form(""), next: str = Form("/"), conn=Depends(db.get_db)):
    ip, now = request.client.host, datetime.now(UTC)
    if minutes := minutes_de_blocage(conn, ip, now):
        erreur = f"Trop d'essais. Réessaie dans {minutes} min."
        return render(request, "code.html", status_code=429, error=erreur, next=suite_sure(next))
    if not hmac.compare_digest(normaliser(code), db.setting(conn, "access_code", "")):
        conn.execute("INSERT INTO attempt(ip, at) VALUES (?, ?)", (ip, _iso(now)))
        erreur = "Ce code ne marche pas. Vérifie-le et recommence."
        return render(request, "code.html", status_code=400, error=erreur, next=suite_sure(next))
    conn.execute("DELETE FROM attempt WHERE ip = ?", (ip,))
    response = RedirectResponse(suite_sure(next), status_code=303)
    response.set_cookie(COOKIE, jeton(conn), max_age=365 * 86400, httponly=True, samesite="lax", secure=config.SECURE)
    return response
