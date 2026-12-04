"""CLI de prod : `uv run monitoring serve|init|code|mesure|trafic|exemple`.

stack-deploy appelle `init` à chaque déploiement, systemd `serve`, les timers de stack.toml `mesure` et `trafic`.
"""

import argparse
import sys
from contextlib import closing

from app import acces, config, db


def main() -> None:
    parser = argparse.ArgumentParser(prog="monitoring")
    sub = parser.add_subparsers(dest="cmd", required=True)
    serve = sub.add_parser("serve", help="lance le serveur")
    serve.add_argument("--host", default=config.HOST)
    serve.add_argument("--port", type=int, default=config.PORT)
    sub.add_parser("init", help="crée ou met à jour la base (idempotent)")
    code = sub.add_parser("code", help="affiche le code d'accès (terminal interactif seulement)")
    code.add_argument("--nouveau", action="store_true", help="change le code : tout le monde est déconnecté")
    sub.add_parser("mesure", help="mesure la machine et les projets, envoie les alertes (timer, chaque minute)")
    sub.add_parser("trafic", help="lit les journaux Caddy (timer, toutes les 5 minutes)")
    sub.add_parser("exemple", help="remplit la base de données d'exemple (dev seulement)")
    args = parser.parse_args()

    if args.cmd == "serve":
        import uvicorn

        uvicorn.run("app.main:app", host=args.host, port=args.port, proxy_headers=True, forwarded_allow_ips="127.0.0.1")
        return
    db.init()
    with closing(db.connect()) as conn:
        acces.preparer(conn)
        if args.cmd == "init":
            print(f"✔ Base prête : {config.DB_PATH}")
        elif args.cmd == "code":
            if not sys.stdout.isatty():
                sys.exit("Le code ne s'affiche que dans un terminal interactif.")
            print(acces.lisible(acces.preparer(conn, nouveau=args.nouveau)))
        elif args.cmd == "mesure":
            from app import machine

            machine.mesurer(conn)
        elif args.cmd == "trafic":
            from app import trafic

            print(f"✔ {trafic.lire_journaux(conn)} pages vues ajoutées")
        elif args.cmd == "exemple":
            from app import exemple

            if config.SECURE:  # en prod (HTTPS), de fausses données se mêleraient aux vraies
                sys.exit("Données d'exemple refusées en production.")

            exemple.remplir(conn)
            print("✔ Données d'exemple ajoutées")
