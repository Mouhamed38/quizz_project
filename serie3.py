"""Série 3 : encore d'autres mécaniques (Motus, juste prix, silhouettes, horloge, rafales, réflexes, dessin…).

Même principe que la série 2 (voir serie2.py) : chaque défi vaut de 0 à 100 points, le navigateur envoie
une réponse brute en JSON et le serveur la note. Motus et le juste prix ont besoin d'indices pendant le jeu
(« plus », « moins », lettres bien placées) : le navigateur les demande au serveur avec essai(), et la note
finale est recalculée à partir de la liste complète des essais, sans faire confiance au navigateur.
"""
import datetime
import json
import math
import os
import random
import re

from cartes import point_dans_polygones
from serie2 import POINTS_MAX, _lineaire, _liste_de_textes, _melanger, _nombre, normaliser

TYPES = {"motus", "silhouette", "horloge", "vraifaux", "indices", "repartition", "justeprix", "reflexe", "kim",
         "etiquettes", "oreille", "cercle", "calcul", "date"}
ESSAIS_MOTUS = 6
ETAPES_DATE = ("annee", "mois", "jour")
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]

# Dictionnaire du Motus : mots français de 5 à 7 lettres, sans accents (liste « an-array-of-french-words », licence MIT).
# On ne peut proposer qu'un mot qui existe, comme dans le vrai jeu.
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "donnees", "mots_motus.txt"), encoding="utf-8") as _f:
    DICTIONNAIRE = {ligne.strip() for ligne in _f if ligne.strip()}


# ---------- Chargement et vérification ----------

def _verifier(q, pays):
    t = q.get("type")
    if t not in TYPES:
        return f"type inconnu ({', '.join(sorted(TYPES))})"
    if t == "motus":
        if not re.fullmatch(r"[A-Z]{5,7}", q["reponse"]):
            return "la réponse doit faire de 5 à 7 lettres majuscules sans accent"
        if q["reponse"] not in DICTIONNAIRE:
            return "la réponse n'est pas dans le dictionnaire du Motus (donnees/mots_motus.txt)"
    elif t == "date":
        jour = datetime.date.fromisoformat(q["reponse"])
        if not (q["annee_min"] <= jour.year <= q["annee_max"]) or q["essais_max"] < 6:
            return "la date doit être AAAA-MM-JJ entre annee_min et annee_max, avec au moins 6 essais"
    elif t in ("silhouette", "indices"):
        if t == "silhouette" and q["pays"] not in pays:
            return f"code pays inconnu : {q['pays']}"
        if t == "indices" and len(q["indices"]) < 2:
            return "il faut au moins deux indices"
        if not q.get("reponse"):
            return "réponse manquante"
    elif t == "horloge":
        h, m = map(int, q["reponse"].split(":"))
        if not (0 <= h < 24 and 0 <= m < 60) or q["tolerance_min"] <= 0:
            return "la réponse doit être une heure HH:MM et la tolérance positive"
    elif t == "vraifaux":
        if len(q["affirmations"]) < 2 or any(not isinstance(a["vrai"], bool) for a in q["affirmations"]):
            return "chaque affirmation doit avoir vrai: true ou false"
    elif t == "repartition":
        if len(q["categories"]) != len(q["reponse"]) or sum(q["reponse"]) != 100 or q["tolerance"] <= 0:
            return "la réponse doit avoir une valeur par catégorie et totaliser 100"
    elif t == "justeprix":
        if not (q["min"] <= q["reponse"] <= q["max"]) or q["tolerance"] < 0 or q["essais_max"] < 2:
            return "il faut min <= reponse <= max, une tolérance >= 0 et au moins 2 essais"
    elif t == "reflexe":
        if q["essais"] < 1:
            return "il faut au moins un essai"
    elif t == "kim":
        if len(set(q["montres"] + q["leurres"])) != len(q["montres"]) + len(q["leurres"]):
            return "objets montrés et leurres doivent tous être différents"
    elif t == "etiquettes":
        if len(q["pays"]) != len(q["noms"]) or len(set(q["noms"])) != len(q["noms"]) or any(p not in pays for p in q["pays"]):
            return "un nom par code pays connu, tous différents"
    elif t == "oreille":
        if not (q["min"] < q["frequence"] < q["max"]):
            return "il faut min < frequence < max"
    elif t == "cercle":
        if q["tolerance"] <= 0:
            return "la tolérance doit être positive"
    elif t == "calcul":
        if not q["operations"] or any(not isinstance(o["reponse"], (int, float)) for o in q["operations"]):
            return "chaque opération doit avoir une réponse numérique"
    return None


def charger_questions_serie3(chemin, pays):
    with open(chemin, encoding="utf-8") as f:
        questions = json.load(f)
    ids = set()
    for q in questions:
        if not isinstance(q.get("id"), int) or q["id"] in ids:
            erreur = "id manquant ou déjà utilisé"
        else:
            try:
                erreur = _verifier(q, pays)
            except (KeyError, TypeError, ValueError) as e:
                erreur = f"champ manquant ou mal formé ({e})"
        if erreur:
            raise ValueError(f"questions_serie3.json, question {q.get('id')} : {erreur}")
        ids.add(q["id"])
    return questions


# ---------- Dessins tirés des cartes ----------

def _decaler(carte, lon):
    return lon + 360 if lon < carte.lon_min else lon


def silhouette(carte, polygones):
    """Tracé SVG d'un pays seul, et la viewBox qui l'encadre."""
    points = [carte.projeter(_decaler(carte, lon), lat) for p in polygones for anneau in p for lon, lat in anneau]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    marge = 0.08 * max(max(xs) - min(xs), max(ys) - min(ys))
    boite = (min(xs) - marge, min(ys) - marge, max(xs) - min(xs) + 2 * marge, max(ys) - min(ys) + 2 * marge)
    return carte.chemin(polygones), "{:.1f} {:.1f} {:.1f} {:.1f}".format(*boite)


def centre_du_pays(polygones):
    """Un point bien dans le pays : le milieu de son plus grand contour, rapproché vers l'intérieur si besoin."""
    anneau = max((p[0] for p in polygones), key=len)
    lon = sum(c[0] for c in anneau) / len(anneau)
    lat = sum(c[1] for c in anneau) / len(anneau)
    if point_dans_polygones(lon, lat, polygones):
        return lon, lat
    # Contour très concave : on prend le point intérieur le plus proche du milieu sur une petite grille
    lons, lats = [c[0] for c in anneau], [c[1] for c in anneau]
    candidats = [(min(lons) + (max(lons) - min(lons)) * i / 20, min(lats) + (max(lats) - min(lats)) * j / 20)
                 for i in range(1, 20) for j in range(1, 20)]
    dedans = [c for c in candidats if point_dans_polygones(c[0], c[1], polygones)]
    return min(dedans, key=lambda c: (c[0] - lon) ** 2 + (c[1] - lat) ** 2)


def etiquettes(q, carte, pays):
    """Position des points numérotés et cadrage de la carte pour une question « étiquettes »."""
    points = [carte.projeter(*centre_du_pays(pays[code])) for code in q["pays"]]
    viewbox, _ = carte.cadrage(points, part_min=0.06)
    return [(round(x, 1), round(y, 1)) for x, y in points], viewbox


# ---------- Ce que voit le navigateur ----------

def version_publique(q, cartes, pays, rng=random):
    pub = {"id": q["id"], "type": q["type"], "texte": q["texte"], "theme": q.get("theme", "")}
    t = q["type"]
    if t == "motus":
        pub.update(premiere=q["reponse"][0], longueur=len(q["reponse"]), essais_max=ESSAIS_MOTUS)
    elif t == "silhouette":
        pub["chemin"], pub["viewbox"] = silhouette(cartes["monde"], pays[q["pays"]])
    elif t == "vraifaux":
        pub.update(affirmations=[a["texte"] for a in q["affirmations"]], duree_s=q["duree_s"])
    elif t == "indices":
        pub["indices"] = q["indices"]  # ce sont des indices, pas la réponse : le joueur choisit combien il en voit
    elif t == "repartition":
        pub["categories"] = q["categories"]
    elif t == "justeprix":
        pub.update({k: q[k] for k in ("min", "max", "unite", "essais_max", "duree_s") if k in q})
    elif t == "date":
        pub.update({k: q[k] for k in ("annee_min", "annee_max", "essais_max")})
    elif t == "reflexe":
        pub["essais"] = q["essais"]
    elif t == "kim":
        pub.update(montres=q["montres"], choix=_melanger(q["montres"] + q["leurres"], rng), duree_s=q["duree_s"])
    elif t == "etiquettes":
        pub["points"], pub["viewbox"] = etiquettes(q, cartes["monde"], pays)
        pub["noms"] = _melanger(q["noms"], rng)
    elif t == "oreille":
        pub.update(frequence=q["frequence"], min=q["min"], max=q["max"])
    elif t == "calcul":
        pub.update(operations=[o["texte"] for o in q["operations"]], duree_s=q["duree_s"])
    return pub


# ---------- Indices en cours de jeu (Motus, juste prix) ----------

def couleurs_motus(essai, mot):
    """Pour chaque lettre : « bien » (bien placée), « mal » (dans le mot mais ailleurs) ou « absente »."""
    resultat = ["absente"] * len(mot)
    restantes = {}
    for i, (a, b) in enumerate(zip(essai, mot)):
        if a == b:
            resultat[i] = "bien"
        else:
            restantes[b] = restantes.get(b, 0) + 1
    for i, a in enumerate(essai):
        if resultat[i] != "bien" and restantes.get(a, 0) > 0:
            resultat[i] = "mal"
            restantes[a] -= 1
    return resultat


def _essai_motus_valide(valeur, q):
    """Bonne longueur, et un vrai mot (ou la réponse elle-même)."""
    return (isinstance(valeur, str) and re.fullmatch(rf"[A-Z]{{{len(q['reponse'])}}}", valeur) is not None
            and (valeur in DICTIONNAIRE or valeur == q["reponse"]))


def _verdict_date(q, etape, valeur):
    """« plus », « moins » ou « trouve » pour l'année, le mois ou le jour ; None si la valeur est impossible."""
    cible = datetime.date.fromisoformat(q["reponse"])
    v = _nombre(valeur)
    bornes = {"annee": (q["annee_min"], q["annee_max"]), "mois": (1, 12), "jour": (1, 31)}
    if etape not in bornes or v is None or not float(v).is_integer() or not bornes[etape][0] <= v <= bornes[etape][1]:
        return None
    attendu = {"annee": cible.year, "mois": cible.month, "jour": cible.day}[etape]
    return "trouve" if v == attendu else "plus" if v < attendu else "moins"


def _rejouer_date(q, essais):
    """Rejoue les essais d'une date : (nombre d'étapes trouvées, nombre d'essais) ou None si la partie est incohérente."""
    etape, n = 0, 0
    for e in essais[:q["essais_max"]]:
        if not isinstance(e, dict) or etape >= 3 or e.get("etape") != ETAPES_DATE[etape]:
            return None
        verdict = _verdict_date(q, e["etape"], e.get("valeur"))
        if verdict is None:
            return None
        n += 1
        if verdict == "trouve":
            etape += 1
    return etape, n


def _verdict_prix(v, q):
    if abs(v - q["reponse"]) <= q["tolerance"]:
        return "trouve"
    return "plus" if v < q["reponse"] else "moins"


def essai(q, valeur):
    """Réponse du serveur à un essai pendant le jeu ; None si l'essai est invalide."""
    if q["type"] == "motus":
        valeur = valeur.upper() if isinstance(valeur, str) else valeur
        if isinstance(valeur, str) and re.fullmatch(rf"[A-Z]{{{len(q['reponse'])}}}", valeur) and not _essai_motus_valide(valeur, q):
            return {"inconnu": True}  # pas dans le dictionnaire : l'essai ne compte pas
        return {"couleurs": couleurs_motus(valeur, q["reponse"])} if _essai_motus_valide(valeur, q) else None
    if q["type"] == "date":
        if not isinstance(valeur, dict):
            return None
        verdict = _verdict_date(q, valeur.get("etape"), valeur.get("valeur"))
        return {"verdict": verdict} if verdict else None
    if q["type"] == "justeprix":
        v = _nombre(valeur)
        return {"verdict": _verdict_prix(v, q)} if v is not None and q["min"] <= v <= q["max"] else None
    return None


# ---------- Correction ----------

def _qualite_cercle(points):
    """Note de 0 à 1 du cercle dessiné (1 = parfait), et un petit texte d'explication."""
    if len(points) < 20:
        return 0.0, "Trop court pour être un cercle"
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    rayons = [math.hypot(x - cx, y - cy) for x, y in points]
    moyen = sum(rayons) / len(rayons)
    if moyen < 20:
        return 0.0, "Cercle beaucoup trop petit"
    ecart = math.sqrt(sum((r - moyen) ** 2 for r in rayons) / len(rayons)) / moyen
    # Tour complet ? On additionne les angles parcourus autour du centre
    angles = [math.atan2(y - cy, x - cx) for x, y in points]
    tour = sum(abs(math.remainder(b - a, math.tau)) for a, b in zip(angles, angles[1:]))
    fermeture = math.hypot(points[0][0] - points[-1][0], points[0][1] - points[-1][1]) / moyen
    if tour < 0.9 * math.tau or fermeture > 0.6:
        return 0.0, "Le cercle n'est pas fermé"
    return max(0.0, 1 - ecart), f"Cercle parfait à {max(0.0, 1 - ecart) * 100:.0f} %"


def corriger(q, brut, cartes, pays):
    """Même contrat que serie2.corriger : points (0-100), ta_reponse, bonne_reponse, et des extras pour l'affichage."""
    t = q["type"]
    res = {"points": 0, "ta_reponse": "Pas de réponse", "bonne_reponse": ""}

    if t == "motus":
        mot = q["reponse"]
        res["bonne_reponse"] = mot
        essais = _liste_de_textes(brut)
        if essais:
            essais = [e.upper() for e in essais[:ESSAIS_MOTUS]]
            if all(_essai_motus_valide(e, q) for e in essais):
                res["grille"] = [list(zip(e, couleurs_motus(e, mot))) for e in essais]
                if mot in essais:
                    n = essais.index(mot) + 1
                    res["grille"] = res["grille"][:n]
                    res["ta_reponse"] = f"Trouvé en {n} essai{'s' if n > 1 else ''}"
                    res["points"] = [100, 100, 90, 75, 60, 45][n - 1]
                else:
                    res["ta_reponse"] = "Pas trouvé en 6 essais"

    elif t in ("silhouette", "indices"):
        res["bonne_reponse"] = q["reponse"]
        if t == "silhouette":
            res["silhouette"] = silhouette(cartes["monde"], pays[q["pays"]])
        texte, nb = (brut, 1) if t == "silhouette" else (None, None)
        if t == "indices" and isinstance(brut, dict):
            texte, nb = brut.get("reponse"), _nombre(brut.get("indices"))
            if nb is None or not (1 <= nb <= len(q["indices"])) or not float(nb).is_integer():
                texte = None
        if isinstance(texte, str) and texte.strip():
            acceptees = {normaliser(q["reponse"])} | {normaliser(a) for a in q.get("acceptees", [])}
            juste = normaliser(texte) in acceptees
            res["ta_reponse"] = texte.strip()[:100]
            if t == "indices":
                nb = int(nb)
                res["ta_reponse"] += f" (avec {nb} indice{'s' if nb > 1 else ''})"
                res["points"] = round(POINTS_MAX * (1 - (nb - 1) / len(q["indices"]))) if juste else 0
            else:
                res["points"] = POINTS_MAX if juste else 0

    elif t == "horloge":
        h, m = map(int, q["reponse"].split(":"))
        res["bonne_reponse"] = f"{h} h {m:02d}"
        res["aiguilles"] = {"bon": [h % 12, m]}
        if isinstance(brut, dict):
            hj, mj = _nombre(brut.get("h")), _nombre(brut.get("m"))
            if hj is not None and mj is not None and 0 <= hj < 12 and 0 <= mj < 60:
                hj, mj = int(hj), int(mj)
                res["ta_reponse"] = f"{hj if hj else 12} h {mj:02d} sur le cadran"
                res["aiguilles"]["joueur"] = [hj, mj]
                ecart = abs((hj * 60 + mj) - ((h % 12) * 60 + m)) % 720
                ecart = min(ecart, 720 - ecart)  # sur un cadran de 12 heures
                res["points"] = POINTS_MAX if ecart <= 5 else _lineaire(ecart - 5, q["tolerance_min"])

    elif t == "vraifaux":
        attendus = [a["vrai"] for a in q["affirmations"]]
        res["bonne_reponse"] = ""  # le détail affirmation par affirmation est affiché en dessous
        if isinstance(brut, list) and len(brut) == len(attendus) and all(v in (True, False, None) for v in brut):
            bonnes = sum(v is a for v, a in zip(brut, attendus))
            mauvaises = sum(v is not None and v is not a for v, a in zip(brut, attendus))
            res["ta_reponse"] = f"{bonnes} bonne{'s' if bonnes > 1 else ''}, {mauvaises} erreur{'s' if mauvaises > 1 else ''}, {len(attendus) - bonnes - mauvaises} sans réponse"
            res["points"] = round(POINTS_MAX * max(0.0, bonnes - mauvaises / 2) / len(attendus))
            res["detail_vf"] = [{"texte": a["texte"], "vrai": a["vrai"], "joueur": v} for a, v in zip(q["affirmations"], brut)]

    elif t == "repartition":
        res["bonne_reponse"] = ", ".join(f"{c} {v} %" for c, v in zip(q["categories"], q["reponse"]))
        if (isinstance(brut, list) and len(brut) == len(q["reponse"])
                and all(_nombre(v) is not None and 0 <= v <= 100 for v in brut) and round(sum(brut)) == 100):
            res["ta_reponse"] = ", ".join(f"{c} {v:g} %" for c, v in zip(q["categories"], brut))
            res["points"] = _lineaire(sum(abs(v - r) for v, r in zip(brut, q["reponse"])), q["tolerance"])

    elif t == "justeprix":
        res["bonne_reponse"] = f"{q['reponse']} {q['unite']}".strip()
        if isinstance(brut, list) and brut:
            essais = [_nombre(v) for v in brut[:q["essais_max"]]]
            if all(v is not None and q["min"] <= v <= q["max"] for v in essais):
                verdicts = [_verdict_prix(v, q) for v in essais]
                res["ta_reponse"] = " → ".join(f"{v:g}" for v in essais)
                if "trouve" in verdicts:
                    n = verdicts.index("trouve") + 1
                    res["ta_reponse"] = f"Trouvé en {n} essai{'s' if n > 1 else ''} ({res['ta_reponse']})"
                    parfaits, malus = q.get("essais_parfaits", 3), q.get("malus", 12)
                    res["points"] = POINTS_MAX if n <= parfaits else max(30, POINTS_MAX - malus * (n - parfaits))
                else:
                    # Pas trouvé : quelques points si le dernier essai était proche
                    ecart = abs(essais[-1] - q["reponse"]) / (q["max"] - q["min"])
                    res["points"] = round(25 * max(0.0, 1 - ecart * 10))

    elif t == "reflexe":
        res["bonne_reponse"] = "Moins de 250 ms pour 100 points"
        if isinstance(brut, list) and len(brut) == q["essais"]:
            temps = [_nombre(v) for v in brut]
            if all(v is not None and 0 < v <= 2000 for v in temps):
                moyenne = sum(temps) / len(temps)
                res["ta_reponse"] = f"{moyenne:.0f} ms en moyenne ({', '.join(f'{v:.0f}' for v in temps)} ms)"
                res["points"] = POINTS_MAX if moyenne <= 250 else _lineaire(moyenne - 250, 350)

    elif t == "kim":
        montres = set(q["montres"])
        res["bonne_reponse"] = " ".join(q["montres"])
        choix = _liste_de_textes(brut)
        if choix is not None and set(choix) <= montres | set(q["leurres"]):
            choix = set(choix)
            res["ta_reponse"] = " ".join(c for c in q["montres"] + q["leurres"] if c in choix) or "Rien sélectionné"
            res["points"] = round(POINTS_MAX * max(0, len(choix & montres) - len(choix - montres)) / len(montres))

    elif t == "etiquettes":
        res["bonne_reponse"] = ", ".join(f"{i + 1} = {n}" for i, n in enumerate(q["noms"]))
        points, viewbox = etiquettes(q, cartes["monde"], pays)
        res["etiquettes"] = {"points": points, "viewbox": viewbox, "bons": q["noms"]}
        if isinstance(brut, list) and len(brut) == len(q["noms"]) and all(v is None or v in q["noms"] for v in brut):
            res["ta_reponse"] = ", ".join(f"{i + 1} = {v or '?'}" for i, v in enumerate(brut))
            res["etiquettes"]["joueur"] = brut
            res["points"] = round(POINTS_MAX * sum(v == n for v, n in zip(brut, q["noms"])) / len(q["noms"]))

    elif t == "oreille":
        res["bonne_reponse"] = f"{q['frequence']} Hz"
        v = _nombre(brut)
        if v is not None and q["min"] <= v <= q["max"]:
            cents = abs(1200 * math.log2(v / q["frequence"]))  # 100 cents = un demi-ton
            res["ta_reponse"] = f"{v:.1f} Hz ({cents:.0f} cents d'écart)"
            res["points"] = POINTS_MAX if cents <= 5 else _lineaire(cents - 5, 95)

    elif t == "cercle":
        res["bonne_reponse"] = "Un cercle parfait"
        if isinstance(brut, list) and 0 < len(brut) <= 3000 and all(
                isinstance(p, list) and len(p) == 2 and all(_nombre(c) is not None and 0 <= c <= 1000 for c in p) for p in brut):
            qualite, texte = _qualite_cercle(brut)
            res["ta_reponse"] = texte
            res["trace"] = " ".join(f"{x:.0f},{y:.0f}" for x, y in brut[::max(1, len(brut) // 300)])
            # 1 - écart relatif : 0,8 (tolérance 0,2) ou moins = 0 point, 1 = 100 points
            res["points"] = _lineaire(max(0.0, 1 - qualite - 0.02), q["tolerance"])  # 98 % de rondeur = parfait

    elif t == "calcul":
        ops = q["operations"]
        res["bonne_reponse"] = ""  # détail opération par opération, en liste, dans « lignes »
        valeurs = [_nombre(v) for v in brut] if isinstance(brut, list) and len(brut) == len(ops) else [None] * len(ops)
        justes = sum(v is not None and abs(v - o["reponse"]) < 1e-9 for v, o in zip(valeurs, ops))
        res["lignes"] = [("✅ " if v is not None and abs(v - o["reponse"]) < 1e-9 else "❌ ")
                         + f"{o['texte']} = {o['reponse']:g}" + ("" if v is None else f" (toi : {v:g})")
                         for v, o in zip(valeurs, ops)]
        if isinstance(brut, list) and len(brut) == len(ops):
            res["ta_reponse"] = f"{justes} / {len(ops)} justes"
            res["points"] = round(POINTS_MAX * justes / len(ops))

    elif t == "date":
        cible = datetime.date.fromisoformat(q["reponse"])
        res["bonne_reponse"] = f"{cible.day} {MOIS[cible.month - 1]} {cible.year}"
        rejeu = _rejouer_date(q, brut) if isinstance(brut, list) and brut else None
        if rejeu:
            etapes, n = rejeu
            noms = ["l'année", "le mois", "le jour"]
            if etapes == 3:
                res["ta_reponse"] = f"Date complète trouvée en {n} essais"
                res["points"] = POINTS_MAX if n <= q.get("essais_parfaits", 12) else max(40, POINTS_MAX - 4 * (n - q.get("essais_parfaits", 12)))
            else:
                res["ta_reponse"] = (f"Trouvé : {', '.join(noms[:etapes])} ({n} essais)" if etapes else f"Rien trouvé en {n} essais")
                res["points"] = 20 * etapes

    return res
