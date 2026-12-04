"""Données d'exemple pour le dev et les captures (`uv run monitoring exemple`). Jamais lancé en prod."""

import random
import sqlite3
from datetime import UTC, datetime, timedelta

from app import config

SITES = {"ebgn": 60, "iodej": 25, "monitoring": 3}  # vues moyennes par jour
PAGES = {"ebgn": ["/", "/projets", "/cv"], "iodej": ["/", "/vote", "/resultats"], "monitoring": ["/", "/machine"]}
REFERENTS = ["", "", "", "google.com", "github.com", "linkedin.com", "news.ycombinator.com"]


def remplir(conn: sqlite3.Connection) -> None:
    rnd = random.Random(4)
    aujourdhui = datetime.now(config.TZ).date()
    vues = []
    for site, moyenne in SITES.items():
        for j in range(30):
            jour = (aujourdhui - timedelta(days=29 - j)).isoformat()
            for k in range(max(0, int(rnd.gauss(moyenne, moyenne / 3)))):
                appareil = "mobile" if rnd.random() < 0.6 else "ordinateur"
                visiteur = f"{site}{jour}{k % max(1, moyenne // 2)}"
                vues.append((jour, site, rnd.choice(PAGES[site]), rnd.choice(REFERENTS), appareil, visiteur))
    conn.executemany("INSERT INTO view(day, site, path, referrer, device, visitor) VALUES (?, ?, ?, ?, ?, ?)", vues)

    now = datetime.now(UTC).replace(second=0, microsecond=0)
    usec = dict.fromkeys(SITES, 0)
    rx = tx = 0
    for m in range(24 * 60, -1, -5):
        at = (now - timedelta(minutes=m)).strftime("%Y-%m-%d %H:%M:%S")
        rx, tx = rx + rnd.randint(2_000_000, 9_000_000), tx + rnd.randint(1_000_000, 30_000_000)
        cpu = 6 + 4 * rnd.random() + (25 if 470 < m < 500 else 0)
        conn.execute(
            "INSERT OR REPLACE INTO machine_sample VALUES (?, ?, ?, ?, ?, ?)",
            (at, cpu, 41 + 3 * rnd.random(), 63.2, rx, tx),
        )
        for site in SITES:
            usec[site] += rnd.randint(1_000_000, 6_000_000)
            up = 0 if site == "iodej" and m < 10 else 1  # iodej vient de tomber
            mem = {"ebgn": 92_000_000, "iodej": 118_000_000, "monitoring": 74_000_000}[site]
            conn.execute(
                "INSERT OR REPLACE INTO project_sample VALUES (?, ?, ?, ?, ?)", (at, site, up, mem, usec[site])
            )
