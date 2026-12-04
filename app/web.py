"""Gabarits Jinja, assets versionnés, filtres d'affichage."""

import hashlib
from datetime import UTC, date, datetime
from functools import cache
from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app import config

APP = Path(__file__).resolve().parent
STATIC = APP / "static"
templates = Jinja2Templates(directory=APP / "templates")

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


@cache
def _version(path: str) -> str:
    return hashlib.md5((STATIC / path).read_bytes()).hexdigest()[:10]


def static(path: str) -> str:
    """URL d'un fichier statique avec empreinte : servi avec Cache-Control immutable (1 an)."""
    return f"/static/{path}?v={_version(path)}"


def date_fr(value: date | datetime | str) -> str:
    """« Aujourd'hui », « Hier », « Demain », sinon « Lundi 24 nov. »."""
    d = date.fromisoformat(value[:10]) if isinstance(value, str) else value
    d = d.date() if isinstance(d, datetime) else d
    delta = (d - datetime.now(config.TZ).date()).days
    if delta in (-1, 0, 1):
        return {-1: "Hier", 0: "Aujourd'hui", 1: "Demain"}[delta]
    return f"{JOURS[d.weekday()].capitalize()} {d.day} {MOIS[d.month - 1]}"


def nombre(n: int) -> str:
    """1 204 : espace fine insécable entre les milliers."""
    return f"{n:,}".replace(",", "\u202f")


def octets(n: int | None) -> str:
    if n is None:
        return "—"
    for unite, taille in (("Go", 1e9), ("Mo", 1e6), ("ko", 1e3)):
        if n >= taille:
            return f"{n / taille:.1f}".replace(".", ",").removesuffix(",0") + f"\u00a0{unite}"
    return f"{n}\u00a0o"


def heure(at_utc: str) -> str:
    """Horodatage UTC de la base (« 2026-12-04 13:05:00 ») → « 14:05 », heure de Paris."""
    return datetime.fromisoformat(at_utc).replace(tzinfo=UTC).astimezone(config.TZ).strftime("%H:%M")


templates.env.globals.update(static=static, config=config)
templates.env.filters.update(date_fr=date_fr, nombre=nombre, octets=octets, heure=heure)


def is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


def render(request: Request, name: str, status_code: int = 200, **ctx):
    return templates.TemplateResponse(request, name, ctx, status_code=status_code)
