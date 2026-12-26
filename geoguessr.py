"""Le petit GeoGuessr : une photo d'un lieu à deviner, un clic sur la carte, un score selon la distance.

Contrairement au vrai GeoGuessr (Street View), on ne se promène pas : chaque manche est une photo fixe
d'un lieu connu (monument, paysage...). Les photos viennent de Wikimedia Commons, sous licence libre
(CC BY ou CC BY-SA, voir questions_geo.json pour l'auteur et la source de chacune) ; elles sont copiées
une fois pour toutes dans donnees/geo/, le jeu ne dépend d'aucune connexion à un service externe.

questions_geo.json et les photos suffisent pour réutiliser ces lieux ailleurs, par exemple dans le défi du jour.
"""
import json
import math
import random

from cartes import distance_au_pays, distance_km

POINTS_MAX = 100
# En dessous de cette distance, on considère que c'est tombé pile sur le lieu
TOLERANCE_KM = 80
ECHELLE_KM = 1800


def charger_questions_geo(chemin):
    with open(chemin, encoding="utf-8") as f:
        questions = json.load(f)
    ids = set()
    for q in questions:
        erreur = None
        if not isinstance(q.get("id"), int) or q["id"] in ids:
            erreur = "id manquant ou déjà utilisé"
        elif not isinstance(q.get("lat"), (int, float)) or not isinstance(q.get("lon"), (int, float)):
            erreur = "lat et lon doivent être des nombres"
        elif not q.get("nom") or not q.get("pays"):
            erreur = "nom et pays sont obligatoires"
        elif not q.get("credit", {}).get("licence_url"):
            erreur = "le crédit photo (avec sa licence) est obligatoire"
        if erreur:
            raise ValueError(f"questions_geo.json, lieu {q.get('id')} : {erreur}")
        ids.add(q["id"])
    return questions


def choisir_partie(questions, n, exclus=(), rng=random):
    """n lieux au hasard, en évitant si possible ceux déjà vus, et en variant les pays."""
    disponibles = [q for q in questions if q["id"] not in exclus]
    if len(disponibles) < n:
        disponibles = list(questions)
    rng.shuffle(disponibles)
    choisies, pays_pris = [], set()
    for q in disponibles:  # d'abord des pays différents
        if q["pays"] not in pays_pris:
            choisies.append(q)
            pays_pris.add(q["pays"])
        if len(choisies) == n:
            return choisies
    for q in disponibles:  # complète si besoin
        if q not in choisies:
            choisies.append(q)
        if len(choisies) == n:
            break
    return choisies


def version_publique(q):
    """Ce que le navigateur a le droit de voir avant de répondre : ni le lieu, ni le pays."""
    return {"id": q["id"], "photo": f"/geo/photo/{q['id']}"}


def corriger(q, brut, carte, pays):
    """brut : {"x": .., "y": ..} (position du clic dans le dessin de la carte du monde, voir cartes.py)."""
    res = {
        "points": 0,
        "nom": q["nom"],
        "pays": q["pays"],
        "anecdote": q.get("anecdote", ""),
        "credit": q["credit"],
        "distance_km": None,
        "cible": carte.projeter(q["lon"], q["lat"]),
        "joueur": None,
        "pays_chemin": carte.chemin(pays[q["code"]]) if q.get("code") in pays else None,
    }
    if not isinstance(brut, dict):
        return res
    x, y = brut.get("x"), brut.get("y")
    if not isinstance(x, (int, float)) or not isinstance(y, (int, float)) or not (0 <= x <= carte.largeur and 0 <= y <= carte.hauteur):
        return res
    lon, lat = carte.inverser(x, y)
    res["joueur"] = (x, y)
    d = distance_km(lat, lon, q["lat"], q["lon"])
    dans_le_bon_pays = q.get("code") in pays and distance_au_pays(
        lon if lon <= 180 else lon - 360, lat, pays[q["code"]]) == 0
    res["distance_km"] = round(d)
    if d <= TOLERANCE_KM:
        points = POINTS_MAX
    else:
        points = POINTS_MAX * math.exp(-(d - TOLERANCE_KM) / ECHELLE_KM)
    if dans_le_bon_pays:
        points = max(points, 50)  # au moins la moitié des points si le bon pays est trouvé
    res["points"] = round(max(0, min(POINTS_MAX, points)))
    return res
