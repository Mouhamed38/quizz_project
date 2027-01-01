"""Série 2 : questions interactives (cartes, curseurs, classements, drapeaux…), corrigées par le serveur.

Chaque question rapporte de 0 à 100 points selon la précision de la réponse.
Le navigateur envoie une réponse brute en JSON (position du clic, valeur du curseur, ordre choisi…) ;
il ne reçoit jamais la bonne réponse, sauf pour la mélodie qu'il doit bien pouvoir jouer.
Règle d'or, comme pour la série 1 : ne jamais changer ni réutiliser l'id d'une question.
"""
import json
import math
import random
import unicodedata

from cartes import distance_au_pays, distance_km

POINTS_MAX = 100
NOTES = ["do", "re", "mi", "fa", "sol", "la", "si", "do2"]
TYPES = {"carte", "curseur", "classement", "drapeau", "multi", "association", "chrono", "melodie",
         "anagramme", "saisie"}


def normaliser(texte):
    """Minuscules, sans accents ni espaces superflus : « Le Népal » -> « le nepal »."""
    texte = unicodedata.normalize("NFD", str(texte)).encode("ascii", "ignore").decode()
    return " ".join(texte.lower().replace("-", " ").replace("'", " ").split())


def _verifier(q, cartes, pays):
    t = q.get("type")
    if t not in TYPES:
        return f"type inconnu ({', '.join(sorted(TYPES))})"
    if t == "carte":
        cible = q.get("cible", {})
        if q.get("carte") not in cartes:
            return "carte inconnue (france ou monde)"
        if "pays" in cible:
            if cible["pays"] not in pays:
                return f"code pays inconnu : {cible['pays']}"
        elif not isinstance(cible.get("lat"), (int, float)) or not isinstance(cible.get("lon"), (int, float)):
            return "la cible doit avoir lat et lon, ou un code pays"
        if not q.get("echelle_km", 0) > 0:
            return "echelle_km doit être positive"
    elif t == "curseur":
        if not (q["min"] <= q["reponse"] <= q["max"]) or q["tolerance"] <= 0 or q["pas"] <= 0:
            return "il faut min <= reponse <= max, et une tolérance et un pas positifs"
    elif t == "classement":
        if len(q["elements"]) < 3 or len(set(q["elements"])) != len(q["elements"]):
            return "il faut au moins trois éléments, tous différents"
        if len(q.get("details", q["elements"])) != len(q["elements"]):
            return "details doit avoir autant d'entrées que elements"
    elif t == "drapeau":
        if not q["reponse"] or any(c not in q["palette"] for c in q["reponse"]):
            return "chaque couleur de la réponse doit être dans la palette"
    elif t == "multi":
        if len(set(q["options"])) != len(q["options"]) or not set(q["bonnes"]) <= set(q["options"]) or not q["bonnes"]:
            return "les bonnes réponses doivent faire partie des options, toutes différentes"
    elif t == "association":
        if len(q["gauche"]) != len(q["droite"]) or len(set(q["droite"])) != len(q["droite"]) or len(q["gauche"]) < 2:
            return "gauche et droite doivent avoir la même longueur, et droite des éléments différents"
    elif t == "chrono":
        if q["cible_ms"] <= 0 or q["tolerance_ms"] <= 0:
            return "cible_ms et tolerance_ms doivent être positifs"
    elif t == "melodie":
        if len(q["notes"]) < 2 or any(n not in NOTES for n in q["notes"]):
            return f"les notes doivent être parmi {', '.join(NOTES)}"
    elif t == "anagramme":
        if len(set(q["reponse"])) < 2 or not q["reponse"].isalpha() or not q["reponse"].isupper():
            return "la réponse doit être un mot en majuscules sans accent, d'au moins deux lettres différentes"
    elif t == "saisie":
        if not q.get("reponse"):
            return "réponse manquante"
    return None


def charger_questions_serie2(chemin, cartes, pays):
    with open(chemin, encoding="utf-8") as f:
        questions = json.load(f)
    ids = set()
    for q in questions:
        if not isinstance(q.get("id"), int) or q["id"] in ids:
            erreur = "id manquant ou déjà utilisé"
        else:
            try:
                erreur = _verifier(q, cartes, pays)
            except (KeyError, TypeError) as e:
                erreur = f"champ manquant ou mal formé ({e})"
        if erreur:
            raise ValueError(f"questions_serie2.json, question {q.get('id')} : {erreur}")
        ids.add(q["id"])
    return questions


def _melanger(elements, rng, interdit=None):
    """Copie mélangée, différente de l'ordre d'origine (sinon le classement serait déjà fait)."""
    copie = list(elements)
    for _ in range(20):
        rng.shuffle(copie)
        if copie != list(interdit if interdit is not None else elements):
            break
    return copie


def version_publique(q, rng=random):
    """Ce que le navigateur a le droit de voir : jamais la bonne réponse."""
    pub = {"id": q["id"], "type": q["type"], "texte": q["texte"], "theme": q.get("theme", "")}
    t = q["type"]
    if t == "carte":
        pub["carte"] = q["carte"]
    elif t == "curseur":
        pub.update({k: q[k] for k in ("min", "max", "pas", "unite")})
    elif t == "classement":
        pub.update(elements=_melanger(q["elements"], rng), haut=q["haut"], bas=q["bas"])
    elif t == "drapeau":
        pub.update(orientation=q["orientation"], palette=q["palette"], bandes=len(q["reponse"]))
    elif t == "multi":
        pub["options"] = q["options"]
    elif t == "association":
        pub.update(gauche=q["gauche"], droite=_melanger(q["droite"], rng))
    elif t == "melodie":
        pub["notes"] = q["notes"]  # il faut bien les jouer : c'est un test de mémoire
    elif t == "anagramme":
        pub["lettres"] = _melanger(list(q["reponse"]), rng)
    return pub


def _lineaire(erreur, tolerance):
    """100 points sans erreur, 0 à partir de la tolérance, linéaire entre les deux."""
    return round(POINTS_MAX * max(0.0, 1 - erreur / tolerance))


def _nombre(valeur):
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur):
        return None
    return float(valeur)


def _liste_de_textes(valeur):
    if not isinstance(valeur, list) or not all(isinstance(v, str) for v in valeur):
        return None
    return valeur


def _km(d):
    return f"{d:,.0f} km".replace(",", " ")


def _format(n, q):
    texte = f"{n:,.{0 if float(q['pas']).is_integer() else 1}f}".replace(",", " ")
    return f"{texte} {q['unite']}".strip()


def corriger(q, brut, cartes, pays):
    """Note une réponse brute (déjà décodée du JSON).

    Renvoie un dictionnaire : points (0-100), ta_reponse et bonne_reponse (textes pour la correction),
    et pour les cartes, de quoi dessiner le clic et la cible sur la page de résultat.
    Une réponse absente ou trafiquée vaut 0 point, sans jamais lever d'erreur.
    """
    t = q["type"]
    res = {"points": 0, "ta_reponse": "Pas de réponse", "bonne_reponse": ""}

    if t == "carte":
        carte = cartes[q["carte"]]
        cible = q["cible"]
        res["bonne_reponse"] = cible["nom"][0].upper() + cible["nom"][1:]
        dessin = {"carte": q["carte"], "joueur": None}
        if "pays" in cible:
            dessin["pays_chemin"] = carte.chemin(pays[cible["pays"]])
        else:
            dessin["cible"] = carte.projeter(cible["lon"], cible["lat"])
        res["dessin"] = dessin
        if not isinstance(brut, dict):
            return res
        x, y = _nombre(brut.get("x")), _nombre(brut.get("y"))
        if x is None or y is None or not (0 <= x <= carte.largeur and 0 <= y <= carte.hauteur):
            return res
        lon, lat = carte.inverser(x, y)
        dessin["joueur"] = (x, y)
        if "pays" in cible:
            d = distance_au_pays(lon if lon <= 180 else lon - 360, lat, pays[cible["pays"]])
            res["ta_reponse"] = "En plein dedans !" if d == 0 else f"À {_km(d)} de la frontière"
            res["points"] = POINTS_MAX if d == 0 else round(POINTS_MAX * math.exp(-d / q["echelle_km"]))
        else:
            d = distance_km(lat, lon, cible["lat"], cible["lon"])
            res["ta_reponse"] = f"À {_km(d)} de la cible"
            # Plein pot à moins de 10 km, puis les points fondent avec la distance
            res["points"] = POINTS_MAX if d <= 10 else round(POINTS_MAX * math.exp(-(d - 10) / q["echelle_km"]))
        res["distance_km"] = round(d)
        # Cadrage de la mini-carte de correction autour du clic et de la bonne réponse
        if "pays" in cible:
            decalage = lambda lon: lon + 360 if lon < carte.lon_min else lon
            reperes = [carte.projeter(decalage(lo), la) for p in pays[cible["pays"]] for lo, la in p[0]]
        else:
            reperes = [dessin["cible"]]
        dessin["viewbox"], largeur_vue = carte.cadrage(reperes + [(x, y)], part_min=0.75 if q["carte"] == "france" else 0.35)
        dessin["rayon"] = round(largeur_vue / 90, 1)

    elif t == "curseur":
        res["bonne_reponse"] = _format(q["reponse"], q)
        v = _nombre(brut)
        if v is not None and q["min"] <= v <= q["max"]:
            res["ta_reponse"] = _format(v, q)
            res["points"] = _lineaire(abs(v - q["reponse"]), q["tolerance"])

    elif t == "classement":
        bon = q["elements"]
        details = q.get("details")
        res["bonne_reponse"] = " → ".join(f"{e} ({d})" for e, d in zip(bon, details)) if details else " → ".join(bon)
        ordre = _liste_de_textes(brut)
        if ordre is not None and sorted(ordre) == sorted(bon):
            res["ta_reponse"] = " → ".join(ordre)
            # Paires dans le bon ordre moins paires inversées : 100 si parfait, 0 si au hasard ou à l'envers
            rang = {e: i for i, e in enumerate(bon)}
            n = len(ordre)
            score = sum(1 if rang[ordre[i]] < rang[ordre[j]] else -1 for i in range(n) for j in range(i + 1, n))
            res["points"] = round(POINTS_MAX * max(0, score) / (n * (n - 1) / 2))

    elif t == "drapeau":
        bon = q["reponse"]
        res["bonne_reponse"] = " | ".join(bon)
        res["couleurs"] = {"bon": [q["palette"][c] for c in bon], "orientation": q["orientation"]}
        choix = _liste_de_textes(brut)
        if choix is not None and len(choix) == len(bon) and all(c in q["palette"] for c in choix):
            res["ta_reponse"] = " | ".join(choix)
            res["couleurs"]["joueur"] = [q["palette"][c] for c in choix]
            justes = sum(a == b for a, b in zip(choix, bon))
            res["points"] = POINTS_MAX if justes == len(bon) else round(POINTS_MAX * justes / len(bon) * 0.6)

    elif t == "multi":
        bonnes = set(q["bonnes"])
        res["bonne_reponse"] = ", ".join(o for o in q["options"] if o in bonnes)
        choix = _liste_de_textes(brut)
        if choix is not None and set(choix) <= set(q["options"]):
            choix = set(choix)
            res["ta_reponse"] = ", ".join(o for o in q["options"] if o in choix) or "Aucune case cochée"
            # Chaque bonne case cochée rapporte, chaque mauvaise case cochée fait perdre autant
            res["points"] = round(POINTS_MAX * max(0, len(choix & bonnes) - len(choix - bonnes)) / len(bonnes))

    elif t == "association":
        res["bonne_reponse"] = " · ".join(f"{g} → {d}" for g, d in zip(q["gauche"], q["droite"]))
        choix = brut if isinstance(brut, list) and len(brut) == len(q["gauche"]) else None
        if choix is not None and all(c is None or c in q["droite"] for c in choix):
            res["ta_reponse"] = " · ".join(f"{g} → {c or '?'}" for g, c in zip(q["gauche"], choix))
            justes = sum(c == d for c, d in zip(choix, q["droite"]))
            res["points"] = round(POINTS_MAX * justes / len(q["gauche"]))

    elif t == "chrono":
        res["bonne_reponse"] = f"{q['cible_ms'] / 1000:.2f} s"
        v = _nombre(brut)
        if v is not None and 0 < v <= 120_000:
            res["ta_reponse"] = f"{v / 1000:.2f} s"
            res["points"] = _lineaire(abs(v - q["cible_ms"]), q["tolerance_ms"])

    elif t == "melodie":
        bon = q["notes"]
        res["bonne_reponse"] = " ".join(n.replace("do2", "do aigu") for n in bon)
        choix = _liste_de_textes(brut)
        if choix is not None and choix and all(n in NOTES for n in choix):
            res["ta_reponse"] = " ".join(n.replace("do2", "do aigu") for n in choix)
            justes = sum(a == b for a, b in zip(choix, bon))
            res["points"] = round(POINTS_MAX * justes / max(len(bon), len(choix)))

    elif t == "anagramme":
        res["bonne_reponse"] = q["reponse"]
        if isinstance(brut, str) and brut.strip():
            mot = brut.strip().upper()[:50]
            res["ta_reponse"] = mot
            if mot == q["reponse"]:
                res["points"] = POINTS_MAX
            else:
                bien_places = sum(a == b for a, b in zip(mot, q["reponse"]))
                res["points"] = round(POINTS_MAX * 0.5 * bien_places / len(q["reponse"]))

    elif t == "saisie":
        res["bonne_reponse"] = q["reponse"]
        if isinstance(brut, str) and brut.strip():
            res["ta_reponse"] = brut.strip()[:100]
            acceptees = {normaliser(q["reponse"])} | {normaliser(a) for a in q.get("acceptees", [])}
            res["points"] = POINTS_MAX if normaliser(brut) in acceptees else 0

    return res


def decoder(texte):
    """Réponse brute envoyée par le navigateur (JSON), ou None si elle est absente ou illisible."""
    if not texte or len(texte) > 60_000:  # un cercle dessiné peut faire quelques centaines de points
        return None
    try:
        return json.loads(texte)
    except ValueError:
        return None
