"""Géométrie des graphiques SVG rendus par le serveur (aucune lib JS) : le gabarit dessine, ici on calcule."""

LARGEUR = 300  # unités du viewBox ; le SVG s'étire à la largeur de son conteneur


def barres(valeurs: list[float], hauteur: int = 48, ecart: float = 2) -> list[dict]:
    """Une barre par valeur ; une barre vide garde 1 unité de haut pour qu'on voie le jour."""
    if not valeurs:
        return []
    maxi = max(valeurs) or 1
    pas = LARGEUR / len(valeurs)
    return [
        {
            "x": round(i * pas + ecart / 2, 2),
            "w": round(pas - ecart, 2),
            "h": (h := max(v / maxi * hauteur, 1)),
            "y": hauteur - h,
        }
        for i, v in enumerate(valeurs)
    ]


def courbe(valeurs: list[float], hauteur: int = 48, maxi: float = 100) -> str:
    """Points d'une polyline, de gauche à droite ; échelle fixe 0–maxi (des pourcentages)."""
    if len(valeurs) < 2:
        return ""
    pas = LARGEUR / (len(valeurs) - 1)
    return " ".join(f"{i * pas:.1f},{hauteur - min(v, maxi) / maxi * hauteur:.1f}" for i, v in enumerate(valeurs))
