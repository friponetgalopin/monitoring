"""État de la machine et des projets, mesuré chaque minute par le timer `mesure` (STACK.md §14), et alertes ntfy.

Projets : /etc/stack/ports (« nom port », deux instances sur port et port+1). Mémoire et CPU de chaque instance :
cgroups de systemd. Disponibilité : GET https://<domaine>/healthz, le domaine lu dans le site Caddy du projet.
"""

import json
import logging
import sqlite3
import urllib.request
from datetime import UTC, datetime, timedelta

import psutil

from app import config

log = logging.getLogger(__name__)
GARDE = timedelta(days=7)
SEUIL_DISQUE = 90


def _iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%d %H:%M:%S")


def projets() -> list[tuple[str, int]]:
    if not config.PORTS_FILE.exists():
        return []
    lignes = (ligne.split() for ligne in config.PORTS_FILE.read_text().splitlines())
    return sorted((nom, int(port)) for nom, port, *_ in (x for x in lignes if len(x) >= 2))


def domaine(nom: str) -> str | None:
    """Premier domaine du site Caddy (« ebgn.fr, www.autre.fr { »), ou None si le fichier n'existe pas."""
    site = config.CADDY_SITES / f"{nom}.caddy"
    if not site.exists():
        return None
    premiere = site.read_text().split("{", 1)[0]
    return premiere.split(",")[0].strip() or None


def _cgroup(nom: str, port: int):
    # Les instances d'une unité modèle (<nom>@.service) vivent dans system-<nom>.slice.
    for d in (
        config.CGROUPS / f"system-{nom}.slice" / f"{nom}@{port}.service",
        config.CGROUPS / f"{nom}@{port}.service",
    ):
        if d.is_dir():
            return d
    return None


def ressources(nom: str, port: int) -> tuple[int | None, int | None]:
    """Mémoire (octets) et temps CPU cumulé (µs) des deux instances du projet ; None si aucune ne tourne."""
    mem = usec = None
    for p in (port, port + 1):
        d = _cgroup(nom, p)
        if d is None:
            continue
        mem = (mem or 0) + int((d / "memory.current").read_text())
        stat = dict(ligne.split() for ligne in (d / "cpu.stat").read_text().splitlines())
        usec = (usec or 0) + int(stat["usage_usec"])
    return mem, usec


def repond(nom: str, port: int) -> bool:
    url = f"https://{d}/healthz" if (d := domaine(nom)) else f"http://127.0.0.1:{port}/healthz"
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status == 200
    except OSError:
        return False


def alerter(titre: str, message: str, priorite: int = 4) -> None:
    """Même format que stack-notify. Sans sujet ntfy (dev) : seulement dans le journal."""
    log.warning("%s : %s", titre, message)
    if not config.NTFY_TOPIC:
        return
    corps = json.dumps({"topic": config.NTFY_TOPIC, "title": titre, "message": message, "priority": priorite})
    req = urllib.request.Request(config.NTFY_URL, data=corps.encode(), method="POST")
    req.add_header("Content-Type", "application/json")
    try:
        urllib.request.urlopen(req, timeout=10)
    except OSError:
        log.exception("ntfy injoignable")


def mesurer(conn: sqlite3.Connection, now: datetime | None = None) -> None:
    now = now or datetime.now(UTC)
    at = _iso(now)
    net = psutil.net_io_counters()
    disque = psutil.disk_usage("/").percent
    precedent = conn.execute("SELECT disk FROM machine_sample ORDER BY at DESC LIMIT 1").fetchone()
    conn.execute(
        "INSERT OR REPLACE INTO machine_sample(at, cpu, mem, disk, net_rx, net_tx) VALUES (?, ?, ?, ?, ?, ?)",
        (at, psutil.cpu_percent(interval=1), psutil.virtual_memory().percent, disque, net.bytes_recv, net.bytes_sent),
    )
    if disque >= SEUIL_DISQUE and (precedent is None or precedent["disk"] < SEUIL_DISQUE):
        alerter("Disque presque plein", f"{disque:.0f} % utilisés sur le VPS.", 5)
    for nom, port in projets():
        mem, usec = ressources(nom, port)
        conn.execute(
            "INSERT OR REPLACE INTO project_sample(at, project, up, mem, cpu_usec) VALUES (?, ?, ?, ?, ?)",
            (at, nom, int(repond(nom, port)), mem, usec),
        )
        verifier_disponibilite(conn, nom)
    conn.execute("DELETE FROM machine_sample WHERE at < ?", (_iso(now - GARDE),))
    conn.execute("DELETE FROM project_sample WHERE at < ?", (_iso(now - GARDE),))


def verifier_disponibilite(conn: sqlite3.Connection, nom: str) -> None:
    """Alerte au 2ᵉ échec d'affilée (une seule fois), et quand le site revient après une alerte."""
    etats = [
        r["up"]
        for r in conn.execute("SELECT up FROM project_sample WHERE project = ? ORDER BY at DESC LIMIT 3", (nom,))
    ]
    if etats[:2] == [0, 0] and (len(etats) == 2 or etats[2] == 1):
        alerter(f"{nom} ne répond plus", f"Deux vérifications ratées d'affilée sur /healthz de {nom}.", 5)
    elif etats == [1, 0, 0]:
        alerter(f"{nom} répond de nouveau", f"{nom} est revenu en ligne.", 3)


# ——— lecture pour les écrans ———


def derniere_mesure(conn: sqlite3.Connection):
    return conn.execute("SELECT * FROM machine_sample ORDER BY at DESC LIMIT 1").fetchone()


def etat_projets(conn: sqlite3.Connection) -> dict[str, dict]:
    """Par projet : en ligne, mémoire, et CPU (% de la machine) entre ses deux dernières mesures."""
    coeurs = psutil.cpu_count() or 1
    etats = {}
    for nom in {r["project"] for r in conn.execute("SELECT DISTINCT project FROM project_sample")}:
        d = conn.execute(
            "SELECT at, up, mem, cpu_usec FROM project_sample WHERE project = ? ORDER BY at DESC LIMIT 2", (nom,)
        ).fetchall()
        cpu = None
        if len(d) == 2 and d[0]["cpu_usec"] is not None and d[1]["cpu_usec"] is not None:
            duree = (datetime.fromisoformat(d[0]["at"]) - datetime.fromisoformat(d[1]["at"])).total_seconds()
            ecart = d[0]["cpu_usec"] - d[1]["cpu_usec"]  # négatif après un redémarrage : pas de valeur
            if duree > 0 and ecart >= 0:
                cpu = ecart / (duree * 1e6 * coeurs) * 100
        etats[nom] = {"up": bool(d[0]["up"]), "mem": d[0]["mem"], "cpu": cpu, "at": d[0]["at"]}
    return etats


def serie(conn: sqlite3.Connection, colonne: str, depuis: datetime) -> list[float]:
    assert colonne in {"cpu", "mem", "disk"}  # nom de colonne fixe, jamais venu de l'utilisateur
    rows = conn.execute(f"SELECT {colonne} AS v FROM machine_sample WHERE at >= ? ORDER BY at", (_iso(depuis),))
    return [r["v"] for r in rows]


def reseau(conn: sqlite3.Connection, depuis: datetime) -> tuple[int, int]:
    """Octets reçus et envoyés depuis une date : somme des écarts positifs (un redémarrage remet les compteurs à 0)."""
    rows = conn.execute(
        "SELECT net_rx, net_tx FROM machine_sample WHERE at >= ? ORDER BY at", (_iso(depuis),)
    ).fetchall()
    rx = sum(max(b["net_rx"] - a["net_rx"], 0) for a, b in zip(rows, rows[1:], strict=False))
    tx = sum(max(b["net_tx"] - a["net_tx"], 0) for a, b in zip(rows, rows[1:], strict=False))
    return rx, tx
