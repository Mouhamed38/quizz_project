"""Série 9 (test) : 5 jeux de mémoire et 5 jeux de dessin, pour choisir lesquels garder.

Mémoire : Simon (`simon`), paires (`paires`), ce qui a changé (`differences`), suite de chiffres (`chiffres`),
où était-il ? (`ou`).
Dessin : relier les points de mémoire (`relier`), recopier une forme vue 3 secondes (`recopier`),
ligne droite et carré à main levée (`formes`), suivre un chemin (`chemin`), dessiner la France (`france`).

Même contrat que les autres séries : chaque défi vaut de 0 à 100 points, le navigateur envoie une réponse brute
en JSON et le serveur la note. Les dessins sont comparés à la forme attendue par une « distance de chanfrein » :
la distance moyenne entre chaque point du dessin et la forme, et inversement.
"""
import json
import math
import os

POINTS_MAX = 100
TYPES = {"simon", "paires", "differences", "chiffres", "ou", "relier", "recopier", "formes", "chemin", "france"}
TOILE = 400  # les dessins se font sur une toile de 400 × 400


# ---------- Géométrie ----------

def _nombre(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def _points(brut, maxi=3000):
    """Liste de points [x, y] valides sur la toile, ou None."""
    if not isinstance(brut, list) or not 0 < len(brut) <= maxi:
        return None
    pts = []
    for p in brut:
        if not (isinstance(p, list) and len(p) == 2):
            return None
        x, y = _nombre(p[0]), _nombre(p[1])
        if x is None or y is None or not (-50 <= x <= TOILE + 50 and -50 <= y <= TOILE + 50):
            return None
        pts.append((x, y))
    return pts


def echantillonner(polyligne, pas=4.0, fermer=False):
    """Points tous les « pas » pixels le long d'une ligne brisée."""
    sommets = list(polyligne) + ([polyligne[0]] if fermer else [])
    res = [sommets[0]]
    for (x1, y1), (x2, y2) in zip(sommets, sommets[1:]):
        n = max(1, int(math.hypot(x2 - x1, y2 - y1) / pas))
        res += [(x1 + (x2 - x1) * k / n, y1 + (y2 - y1) * k / n) for k in range(1, n + 1)]
    return res


def _plus_proche(p, nuage):
    return min(math.hypot(p[0] - q[0], p[1] - q[1]) for q in nuage)


def chanfrein(a, b):
    """Distance moyenne dans les deux sens entre deux nuages de points (en pixels)."""
    a, b = a[:: max(1, len(a) // 250)], b[:: max(1, len(b) // 250)]
    return (sum(_plus_proche(p, b) for p in a) / len(a) + sum(_plus_proche(p, a) for p in b) / len(b)) / 2


def normaliser_forme(points):
    """Ramène une forme dans un carré 0-100 centré, en gardant ses proportions (pour comparer sans tenir compte de la taille)."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    cote = max(max(xs) - min(xs), max(ys) - min(ys)) or 1
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    return [((x - cx) / cote * 100 + 50, (y - cy) / cote * 100 + 50) for x, y in points]


def _lineaire(ecart, tolerance):
    return max(0, round(POINTS_MAX * (1 - ecart / tolerance)))


def etoile(cx=200, cy=200, r1=150, r2=62, branches=5):
    pts = []
    for i in range(branches * 2):
        a = -math.pi / 2 + i * math.pi / branches
        r = r1 if i % 2 == 0 else r2
        pts.append((round(cx + r * math.cos(a), 1), round(cy + r * math.sin(a), 1)))
    return pts


# Contour de la France métropolitaine (le plus grand morceau du fichier), ramené sur la toile
def _contour_france():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "donnees", "france.geojson"), encoding="utf-8") as f:
        geo = json.load(f)
    anneau = max((p[0] for p in geo["geometry"]["coordinates"]), key=len)
    lat0 = math.radians(46.5)
    pts = [(lon * math.cos(lat0), -lat) for lon, lat in anneau]
    pts = normaliser_forme(pts)
    pas = max(1, len(pts) // 160)
    return [(round(30 + x * 3.4, 1), round(30 + y * 3.4, 1)) for x, y in pts[::pas]]


CONTOUR_FRANCE = _contour_france()


# ---------- Chargement ----------

def charger_questions_serie9(chemin):
    with open(chemin, encoding="utf-8") as f:
        questions = json.load(f)
    ids = set()
    for q in questions:
        erreur = None
        if not isinstance(q.get("id"), int) or q["id"] in ids:
            erreur = "id manquant ou déjà utilisé"
        elif q.get("type") not in TYPES:
            erreur = f"type inconnu ({', '.join(sorted(TYPES))})"
        elif q["type"] == "paires" and len(set(q["cartes"])) * 2 != len(q["cartes"]):
            erreur = "chaque carte doit apparaître exactement deux fois"
        elif q["type"] == "differences" and (len(q["avant"]) != len(q["apres"]) or
                                              sum(a != b for a, b in zip(q["avant"], q["apres"])) != q["nombre"]):
            erreur = "« apres » doit différer de « avant » sur exactement « nombre » cases"
        elif q["type"] == "ou" and any(e not in q["grille"] for e in q["questions"]):
            erreur = "chaque emoji demandé doit être dans la grille"
        if erreur:
            raise ValueError(f"questions_serie9.json, question {q.get('id')} : {erreur}")
        ids.add(q["id"])
    return questions


def version_publique(q):
    """Pour ces jeux de mémoire, le navigateur doit bien afficher ce qu'il faut retenir : il reçoit presque tout."""
    pub = {k: v for k, v in q.items() if k not in ("explication",)}
    if q["type"] == "differences":
        pub["nombre"] = q["nombre"]
    if q["type"] == "recopier":
        pub["forme"] = etoile()
    if q["type"] == "france":
        pub["contour"] = CONTOUR_FRANCE  # montré seulement une fois le dessin terminé
    return pub


# ---------- Correction ----------

def corriger(q, brut, cartes=None, pays=None):
    t = q["type"]
    res = {"points": 0, "ta_reponse": "Pas de réponse", "bonne_reponse": ""}

    if t == "simon":
        res["bonne_reponse"] = f"Suite à {len(q['suite'])} couleurs"
        if isinstance(brut, list) and brut and all(isinstance(c, str) for c in brut):
            n = 0
            while n < len(brut) and n < len(q["suite"]) and brut[n] == q["suite"][n]:
                n += 1
            res["ta_reponse"] = f"Suite de {n} couleur{'s' if n > 1 else ''} rejouée sans erreur"
            res["points"] = round(POINTS_MAX * min(n, q["objectif"]) / q["objectif"])

    elif t == "paires":
        res["bonne_reponse"] = f"{len(q['cartes']) // 2} paires en {q['coups_parfaits']} coups ou moins pour 100 points"
        if isinstance(brut, list) and brut:
            trouvees, coups = set(), 0
            for c in brut[:200]:
                if not (isinstance(c, list) and len(c) == 2 and all(isinstance(i, int) and 0 <= i < len(q["cartes"]) for i in c)) or c[0] == c[1]:
                    return res
                coups += 1
                if q["cartes"][c[0]] == q["cartes"][c[1]]:
                    trouvees |= {c[0], c[1]}
            if len(trouvees) == len(q["cartes"]):
                res["ta_reponse"] = f"Toutes les paires en {coups} coups"
                res["points"] = POINTS_MAX if coups <= q["coups_parfaits"] else max(30, POINTS_MAX - 6 * (coups - q["coups_parfaits"]))
            else:
                res["ta_reponse"] = f"{len(trouvees) // 2} paires trouvées sur {len(q['cartes']) // 2}"
                res["points"] = round(40 * len(trouvees) / len(q["cartes"]))

    elif t == "differences":
        changees = {i for i, (a, b) in enumerate(zip(q["avant"], q["apres"])) if a != b}
        res["bonne_reponse"] = ", ".join(f"{q['avant'][i]} → {q['apres'][i]}" for i in sorted(changees))
        if isinstance(brut, list) and all(isinstance(i, int) and 0 <= i < len(q["avant"]) for i in brut):
            clics = set(brut[: q["nombre"] + 2])
            bons, faux = len(clics & changees), len(clics - changees)
            res["ta_reponse"] = f"{bons} différence{'s' if bons > 1 else ''} trouvée{'s' if bons > 1 else ''}, {faux} erreur{'s' if faux > 1 else ''}"
            res["points"] = max(0, round(POINTS_MAX * (bons - faux / 2) / q["nombre"]))

    elif t == "chiffres":
        res["bonne_reponse"] = " · ".join(q["nombres"])
        if isinstance(brut, list):
            n = 0
            while n < len(brut) and n < len(q["nombres"]) and isinstance(brut[n], str) and brut[n].strip() == q["nombres"][n]:
                n += 1
            longueur = len(q["nombres"][n - 1]) if n else 0
            res["ta_reponse"] = f"{n} nombre{'s' if n > 1 else ''} retenu{'s' if n > 1 else ''}" + (f" (jusqu'à {longueur} chiffres)" if n else "")
            res["points"] = round(POINTS_MAX * n / len(q["nombres"]))

    elif t == "ou":
        res["bonne_reponse"] = ", ".join(f"{e} case {q['grille'].index(e) + 1}" for e in q["questions"])
        if isinstance(brut, list) and len(brut) == len(q["questions"]):
            bons = sum(isinstance(i, int) and 0 <= i < len(q["grille"]) and q["grille"][i] == e for i, e in zip(brut, q["questions"]))
            res["ta_reponse"] = f"{bons} / {len(q['questions'])} bien placés"
            res["points"] = round(POINTS_MAX * bons / len(q["questions"]))

    elif t == "relier":
        res["bonne_reponse"] = "Les points dans l'ordre"
        clics = _points(brut, 50)
        if clics:
            cibles = [tuple(p) for p in q["points"]]
            ecarts = [math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(clics, cibles)]
            ecarts += [TOILE / 2] * (len(cibles) - len(clics))  # point oublié = grosse erreur
            moyen = sum(ecarts) / len(cibles)
            res["ta_reponse"] = f"{moyen:.0f} px d'écart en moyenne par point"
            res["points"] = POINTS_MAX if moyen <= 15 else _lineaire(moyen - 15, 70)

    elif t in ("recopier", "france"):
        res["bonne_reponse"] = "Une étoile à 5 branches" if t == "recopier" else "Le contour de la France"
        trace = _points(brut)
        if trace and len(trace) >= 15:
            cible = echantillonner(etoile() if t == "recopier" else CONTOUR_FRANCE, fermer=True)
            if t == "recopier":
                ecart = chanfrein(trace, cible)  # même taille et même place que le modèle
            else:
                ecart = chanfrein(normaliser_forme(trace), normaliser_forme(cible)) * 4  # seule la forme compte
            ressemblance = max(0, 100 - ecart * 100 / q["tolerance"])
            res["ta_reponse"] = f"Ressemblance : {ressemblance:.0f} %"
            res["points"] = POINTS_MAX if ecart <= q["tolerance"] * 0.15 else _lineaire(ecart - q["tolerance"] * 0.15, q["tolerance"] * 0.85)

    elif t == "formes":
        res["bonne_reponse"] = "Une ligne bien droite et un carré parfait"
        if isinstance(brut, dict):
            ligne, carre = _points(brut.get("ligne")), _points(brut.get("carre"))
            notes, textes = [], []
            if ligne and len(ligne) >= 5:
                (x1, y1), (x2, y2) = ligne[0], ligne[-1]
                longueur = math.hypot(x2 - x1, y2 - y1)
                if longueur >= 100:
                    ecart = sum(abs((x2 - x1) * (y1 - y) - (x1 - x) * (y2 - y1)) / longueur for x, y in ligne) / len(ligne)
                    notes.append(POINTS_MAX if ecart <= 1 else _lineaire(ecart - 1, 12))
                    textes.append(f"ligne : {ecart:.1f} px d'écart moyen")
            if carre and len(carre) >= 15:
                xs, ys = [p[0] for p in carre], [p[1] for p in carre]
                cote = (max(xs) - min(xs) + max(ys) - min(ys)) / 2
                if cote >= 60:
                    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
                    modele = [(cx - cote / 2, cy - cote / 2), (cx + cote / 2, cy - cote / 2), (cx + cote / 2, cy + cote / 2), (cx - cote / 2, cy + cote / 2)]
                    ecart = chanfrein(carre, echantillonner(modele, fermer=True)) / cote * 100
                    notes.append(POINTS_MAX if ecart <= 1.5 else _lineaire(ecart - 1.5, 10))
                    textes.append(f"carré : {max(0, 100 - ecart * 10):.0f} % parfait")
            if textes:
                res["ta_reponse"] = " · ".join(textes)
                res["points"] = round(sum(notes) / 2)

    elif t == "chemin":
        res["bonne_reponse"] = "Rester sur la route jusqu'à l'arrivée"
        if isinstance(brut, dict):
            trace, temps = _points(brut.get("trace")), _nombre(brut.get("temps_ms"))
            if trace and len(trace) >= 10 and temps is not None and temps > 0:
                route = echantillonner(q["route"], pas=3)
                dedans = sum(_plus_proche(p, route) <= q["largeur"] / 2 for p in trace) / len(trace)
                arrivee = math.hypot(trace[-1][0] - q["route"][-1][0], trace[-1][1] - q["route"][-1][1]) <= q["largeur"]
                res["ta_reponse"] = f"{dedans * 100:.0f} % sur la route en {temps / 1000:.1f} s" + ("" if arrivee else ", arrivée pas atteinte")
                if arrivee:
                    retard = max(0, temps / 1000 - q["temps_ideal_s"])
                    res["points"] = max(0, round(POINTS_MAX * dedans - 3 * retard))
    return res
