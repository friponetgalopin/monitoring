"""Configuration : uniquement des variables d'environnement MONITORING_*, avec des défauts pour le dev.

En prod, stack-deploy les pose dans l'unité systemd (DATA_DIR, PORT, BASE_URL) ;
les secrets applicatifs vont dans /home/monitoring/env (voir la référence deploy du skill).
"""

import os
from pathlib import Path
from zoneinfo import ZoneInfo

PREFIX = "MONITORING_"


def env(name: str, default: str = "") -> str:
    return os.environ.get(PREFIX + name, default)


TITLE = "Monitoring"
DATA_DIR = Path(env("DATA_DIR", "data"))
DB_PATH = DATA_DIR / "monitoring.sqlite3"
HOST = env("HOST", "127.0.0.1")
PORT = int(env("PORT", "8000"))
BASE_URL = env("BASE_URL", f"http://localhost:{PORT}")
SECURE = BASE_URL.startswith("https://")  # cookies Secure + HSTS seulement en HTTPS
TZ = ZoneInfo(env("TZ", "Europe/Paris"))
PUBLIC = env("PUBLIC", "1") == "1"  # 0 = interne : robots Disallow + X-Robots-Tag noindex

# Ce que le projet monitoring lit sur le VPS (STACK.md §14). En dev ces chemins n'existent pas : écrans vides,
# ou données d'exemple avec `uv run monitoring exemple`.
CADDY_LOGS = Path(env("CADDY_LOGS", "/var/log/caddy"))
CADDY_SITES = Path(env("CADDY_SITES", "/etc/caddy/sites"))
PORTS_FILE = Path(env("PORTS_FILE", "/etc/stack/ports"))
CGROUPS = Path(env("CGROUPS", "/sys/fs/cgroup/system.slice"))
NTFY_URL = env("NTFY_URL", "https://ntfy.sh")
NTFY_TOPIC = env("NTFY_TOPIC")  # recopié depuis /etc/stack/secrets.env par stack-deploy
