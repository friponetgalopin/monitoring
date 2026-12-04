"""Les trois écrans : accueil (tous les sites), un site, la machine. Tous derrière le verrou par code (main.py)."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request

from app import config, db, graphes, machine, trafic
from app.web import render

router = APIRouter()


def _noms(conn) -> list[str]:
    """Les projets du VPS, plus les sites qui ont du trafic sans être (ou plus) dans le registre des ports."""
    return sorted({nom for nom, _ in machine.projets()} | set(trafic.sites_vus(conn)) | set(machine.etat_projets(conn)))


@router.get("/")
def accueil(request: Request, conn=Depends(db.get_db)):
    aujourdhui = datetime.now(config.TZ).date()
    jours = trafic.jours(aujourdhui, 30)
    etats = machine.etat_projets(conn)
    sites = []
    for nom in _noms(conn):
        par_jour = trafic.vues_par_jour(conn, nom, jours)
        sites.append(
            {
                "nom": nom,
                "etat": etats.get(nom),
                "totaux": trafic.totaux(conn, nom, jours[0]),
                "hier": par_jour[-2][1],
                "barres": graphes.barres([n for _, n in par_jour]),
            }
        )
    return render(request, "index.html", sites=sites, mesure=machine.derniere_mesure(conn))


@router.get("/site/{nom}")
def site(request: Request, nom: str, conn=Depends(db.get_db)):
    if nom not in _noms(conn):
        raise HTTPException(404, "Ce site n'existe pas.")
    aujourdhui = datetime.now(config.TZ).date()
    jours = trafic.jours(aujourdhui, 30)
    par_jour = trafic.vues_par_jour(conn, nom, jours)
    return render(
        request,
        "site.html",
        nom=nom,
        domaine=machine.domaine(nom),
        statut=machine.etat_projets(conn).get(nom),
        totaux=trafic.totaux(conn, nom, jours[0]),
        par_jour=par_jour,
        graphe=graphes.barres([n for _, n in par_jour], hauteur=96),
        pages=trafic.classement(conn, nom, "pages", jours[0]),
        referents=trafic.classement(conn, nom, "referents", jours[0]),
        appareils=trafic.classement(conn, nom, "appareils", jours[0]),
    )


@router.get("/machine")
def page_machine(request: Request, conn=Depends(db.get_db)):
    depuis = datetime.now(UTC) - timedelta(hours=24)
    courbes = {c: graphes.courbe(machine.serie(conn, c, depuis)) for c in ("cpu", "mem", "disk")}
    etats = machine.etat_projets(conn)
    return render(
        request,
        "machine.html",
        mesure=machine.derniere_mesure(conn),
        courbes=courbes,
        reseau=machine.reseau(conn, depuis),
        projets=[(nom, etats.get(nom)) for nom in _noms(conn) if nom in etats],
    )
