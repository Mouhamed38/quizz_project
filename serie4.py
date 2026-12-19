"""Série 4 : énigmes interactives (scènes à sauver, cadenas, rivière, Hanoï, taquin, allumettes, sons…).

Deux familles d'énigmes :
  - « à essais » : le joueur propose une solution, le serveur répond juste ou faux (essai()), et le joueur
    peut réessayer. Points : 100 au premier essai, puis 80, 60, 40 ; 0 si jamais trouvé.
  - « à coups » (rivière, lampes, Hanoï, bidons, labyrinthe, taquin) : le navigateur fait jouer les règles,
    puis envoie la liste des coups ; le serveur rejoue la partie pour vérifier qu'elle est réussie et compte
    les coups en trop par rapport à la solution la plus courte.
Comme pour les autres séries, la note finale est toujours recalculée par le serveur.
"""
import json
import re
from collections import deque
from itertools import product

from serie2 import POINTS_MAX, _liste_de_textes, _melanger, _nombre, normaliser

TYPES_ESSAIS = {"scene", "suite", "cadenas", "couleurs", "sons", "escape", "bips", "allumettes", "matrice", "morse"}
TYPES_COUPS = {"riviere", "lumieres", "hanoi", "transvasement", "labyrinthe", "taquin"}
TYPES = TYPES_ESSAIS | TYPES_COUPS | {"billes"}
ESSAIS_MAX = 10

MORSE = {"A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.", "G": "--.", "H": "....", "I": "..",
         "J": ".---", "K": "-.-", "L": ".-..", "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.",
         "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-", "Y": "-.--", "Z": "--.."}

# Allumettes : les 7 segments d'un chiffre (a en haut, puis dans le sens des aiguilles, g au milieu)
SEGMENTS = {"0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg", "5": "acdfg", "6": "acdefg",
            "7": "abc", "8": "abcdefg", "9": "abcdfg"}
CHIFFRE_DE = {frozenset(v): k for k, v in SEGMENTS.items()}


# ---------- Les règles des énigmes « à coups » ----------

def _lumieres_cliquer(grille, i):
    r, c = divmod(i, 3)
    for dr, dc in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
        if 0 <= r + dr < 3 and 0 <= c + dc < 3:
            grille[(r + dr) * 3 + c + dc] ^= 1


def _lumieres_optimal(depart):
    meilleur = None
    for clics in product((0, 1), repeat=9):
        g = list(depart)
        for i, x in enumerate(clics):
            if x:
                _lumieres_cliquer(g, i)
        if not any(g):
            meilleur = sum(clics) if meilleur is None else min(meilleur, sum(clics))
    return meilleur


def _labyrinthe(plan):
    cases = {(r, c): ch for r, ligne in enumerate(plan) for c, ch in enumerate(ligne)}
    depart = next(p for p, ch in cases.items() if ch == "S")
    fin = next(p for p, ch in cases.items() if ch == "F")
    return cases, depart, fin


DIRECTIONS = {"h": (-1, 0), "b": (1, 0), "g": (0, -1), "d": (0, 1)}


def _plus_court(depart, but, voisins):
    """Nombre minimal de coups (parcours en largeur), None si impossible."""
    vus = {depart: 0}
    file = deque([depart])
    while file:
        etat = file.popleft()
        if etat == but:
            return vus[etat]
        for v in voisins(etat):
            if v not in vus:
                vus[v] = vus[etat] + 1
                file.append(v)
    return None


def _taquin_voisins(etat):
    i = etat.index(0)
    r, c = divmod(i, 3)
    for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        if 0 <= r + dr < 3 and 0 <= c + dc < 3:
            j = (r + dr) * 3 + c + dc
            t = list(etat)
            t[i], t[j] = t[j], t[i]
            yield tuple(t)


def rejouer(q, coups):
    """Rejoue une partie « à coups » ; renvoie True si elle finit résolue en respectant les règles."""
    t = q["type"]
    if not isinstance(coups, list) or len(coups) > 500:
        return False
    if t == "riviere":
        # Chaque coup = ce que le fermier emmène dans la barque (loup, chevre, chou ou rien)
        rive = {"fermier": 0, "loup": 0, "chevre": 0, "chou": 0}
        for passager in coups:
            if passager not in ("loup", "chevre", "chou", None):
                return False
            if passager and rive[passager] != rive["fermier"]:
                return False
            rive["fermier"] ^= 1
            if passager:
                rive[passager] ^= 1
            seuls = [k for k in ("loup", "chevre", "chou") if rive[k] != rive["fermier"]]
            if ("loup" in seuls and "chevre" in seuls) or ("chevre" in seuls and "chou" in seuls):
                return False
        return all(v == 1 for v in rive.values())
    if t == "lumieres":
        g = [int(ch) for ligne in q["depart"] for ch in ligne]
        for i in coups:
            if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < 9:
                return False
            _lumieres_cliquer(g, i)
        return not any(g)
    if t == "hanoi":
        piquets = [list(range(q["disques"], 0, -1)), [], []]
        for coup in coups:
            if not (isinstance(coup, list) and len(coup) == 2 and all(isinstance(x, int) and 0 <= x < 3 for x in coup)):
                return False
            de, vers = coup
            if not piquets[de] or (piquets[vers] and piquets[vers][-1] < piquets[de][-1]):
                return False
            piquets[vers].append(piquets[de].pop())
        return len(piquets[2]) == q["disques"]
    if t == "transvasement":
        petit, grand = 0, 0
        for action in coups:
            if action == "remplir_petit":
                petit = q["petit"]
            elif action == "remplir_grand":
                grand = q["grand"]
            elif action == "vider_petit":
                petit = 0
            elif action == "vider_grand":
                grand = 0
            elif action == "petit_vers_grand":
                verse = min(petit, q["grand"] - grand)
                petit, grand = petit - verse, grand + verse
            elif action == "grand_vers_petit":
                verse = min(grand, q["petit"] - petit)
                petit, grand = petit + verse, grand - verse
            else:
                return False
        return grand == q["but"]
    if t == "labyrinthe":
        cases, (r, c), fin = _labyrinthe(q["plan"])
        for d in coups:
            if d not in DIRECTIONS:
                return False
            dr, dc = DIRECTIONS[d]
            if cases.get((r + dr, c + dc), "#") == "#":
                return False
            r, c = r + dr, c + dc
        return (r, c) == fin
    if t == "taquin":
        etat = list(q["depart"])
        for case in coups:
            if not isinstance(case, int) or isinstance(case, bool) or not 0 <= case < 9:
                return False
            vide = etat.index(0)
            if abs(case // 3 - vide // 3) + abs(case % 3 - vide % 3) != 1:
                return False
            etat[vide], etat[case] = etat[case], 0
        return etat == [1, 2, 3, 4, 5, 6, 7, 8, 0]
    return False


def coups_optimaux(q):
    t = q["type"]
    if t == "riviere":
        return 7
    if t == "lumieres":
        return _lumieres_optimal([int(ch) for ligne in q["depart"] for ch in ligne])
    if t == "hanoi":
        return 2 ** q["disques"] - 1
    if t == "transvasement":
        def voisins(e):
            p, g = e
            P, G = q["petit"], q["grand"]
            yield (P, g); yield (p, G); yield (0, g); yield (p, 0)
            v = min(p, G - g); yield (p - v, g + v)
            v = min(g, P - p); yield (p + v, g - v)
        vus = {(0, 0): 0}
        file = deque([(0, 0)])
        while file:
            e = file.popleft()
            if e[1] == q["but"]:
                return vus[e]
            for v in voisins(e):
                if v not in vus:
                    vus[v] = vus[e] + 1
                    file.append(v)
        return None
    if t == "labyrinthe":
        cases, depart, fin = _labyrinthe(q["plan"])
        return _plus_court(depart, fin, lambda p: [(p[0] + dr, p[1] + dc) for dr, dc in DIRECTIONS.values()
                                                    if cases.get((p[0] + dr, p[1] + dc), "#") != "#"])
    if t == "taquin":
        return _plus_court(tuple(q["depart"]), (1, 2, 3, 4, 5, 6, 7, 8, 0), _taquin_voisins)
    return None


# ---------- Les énigmes « à essais » ----------

def _allumettes_depart(texte):
    """« 5+7=2 » -> ensemble des emplacements occupés, ex. {"0a", "0c", …, "1v", "1h", …}."""
    a, op, b, _, c = texte
    places = {f"0{s}" for s in SEGMENTS[a]} | {f"2{s}" for s in SEGMENTS[b]} | {f"4{s}" for s in SEGMENTS[c]}
    places |= {"1h", "1v"} if op == "+" else {"1h"}
    return places


def _allumettes_lire(places):
    """Ensemble d'emplacements -> calcul lisible (« 9-7=2 ») ou None si un chiffre n'existe pas."""
    texte = ""
    for pos in "024":
        segs = frozenset(p[1] for p in places if p[0] == pos)
        if segs not in CHIFFRE_DE:
            return None
        texte += CHIFFRE_DE[segs]
        if pos == "0":
            op = {"1h", "1v"} & places
            if op == {"1h", "1v"}:
                texte += "+"
            elif op == {"1h"}:
                texte += "-"
            else:
                return None
        elif pos == "2":
            texte += "="
    return texte


def _calcul_juste(texte):
    a, op, b, c = int(texte[0]), texte[1], int(texte[2]), int(texte[4])
    return (a + b if op == "+" else a - b) == c


def verifier(q, tentative):
    """(juste, message) pour une tentative d'énigme ; None si elle est mal formée."""
    t = q["type"]
    if t == "scene":
        if not isinstance(tentative, str) or tentative not in q["messages"]:
            return None
        return tentative == q["bonne"], q["messages"][tentative]
    if t in ("suite", "bips"):
        v = _nombre(tentative)
        if v is None:
            return None
        return v == q["reponse"], None
    if t in ("cadenas", "escape"):
        if not isinstance(tentative, str) or not re.fullmatch(r"\d{1,8}", tentative):
            return None
        return tentative == q["reponse"], None
    if t == "couleurs":
        choix = _liste_de_textes(tentative)
        if choix is None or len(choix) != len(q["reponse"]) or any(c not in q["palette"] for c in choix):
            return None
        return choix == q["reponse"], None
    if t == "sons":
        choix = _liste_de_textes(tentative)
        bon = [a["emoji"] for a in sorted(q["animaux"], key=lambda a: a["frequence"])]
        if choix is None or sorted(choix) != sorted(bon):
            return None
        return choix == bon, None
    if t == "matrice":
        if not (isinstance(tentative, list) and len(tentative) == 3):
            return None
        forme, couleur, nombre = tentative
        if forme not in q["formes"] or couleur not in q["couleurs"] or _nombre(nombre) not in (1, 2, 3):
            return None
        return [forme, couleur, int(nombre)] == q["reponse"], None
    if t == "morse":
        if not isinstance(tentative, str) or not tentative.strip():
            return None
        return normaliser(tentative).replace(" ", "").upper() == q["reponse"], None
    if t == "allumettes":
        places = _liste_de_textes(tentative)
        if places is None:
            return None
        places, depart = set(places), _allumettes_depart(q["depart"])
        # Exactement une allumette déplacée : autant d'allumettes, une seule a changé de place
        if len(places) != len(depart) or len(places - depart) != 1:
            return None
        calcul = _allumettes_lire(places)
        if calcul is None:
            return False, "Ce n'est même plus un chiffre 🙃"
        joli = calcul.replace("-", " − ").replace("+", " + ").replace("=", " = ")
        return (True, f"✅ {joli} : bien vu !") if _calcul_juste(calcul) else (False, f"{joli}… ce n'est toujours pas juste.")
    if t in TYPES_COUPS:
        return rejouer(q, tentative), None
    return False, None


def peser(q, gauche, droite):
    """Résultat d'une pesée de billes : « gauche », « droite » ou « equilibre » ; None si la pesée est invalide."""
    billes = range(1, q["nombre"] + 1)
    if not (isinstance(gauche, list) and isinstance(droite, list)):
        return None
    if any(b not in billes or isinstance(b, bool) for b in gauche + droite) or set(gauche) & set(droite):
        return None
    if len(set(gauche)) != len(gauche) or len(set(droite)) != len(droite):
        return None
    poids_g = len(gauche) + (0.5 if q["lourde"] in gauche else 0)
    poids_d = len(droite) + (0.5 if q["lourde"] in droite else 0)
    return "gauche" if poids_g > poids_d else "droite" if poids_d > poids_g else "equilibre"


def essai(q, valeur):
    """Réponse du serveur pendant le jeu ; None si la demande est invalide."""
    if q["type"] == "billes":
        if not isinstance(valeur, dict):
            return None
        if "choix" in valeur:
            v = valeur["choix"]
            return {"ok": v == q["lourde"]} if isinstance(v, int) and 1 <= v <= q["nombre"] else None
        resultat = peser(q, valeur.get("gauche"), valeur.get("droite"))
        return {"resultat": resultat} if resultat else None
    verdict = verifier(q, valeur)
    if verdict is None:
        return None
    juste, message = verdict
    reponse = {"ok": juste}
    if message:
        reponse["message"] = message
    if juste and q["type"] == "scene":
        reponse["apres"] = q["apres"]
    return reponse


# ---------- Chargement, version publique, correction ----------

def charger_questions_serie4(chemin):
    with open(chemin, encoding="utf-8") as f:
        questions = json.load(f)
    ids = set()
    for q in questions:
        erreur = None
        try:
            if not isinstance(q.get("id"), int) or q["id"] in ids:
                erreur = "id manquant ou déjà utilisé"
            elif q.get("type") not in TYPES:
                erreur = f"type inconnu ({', '.join(sorted(TYPES))})"
            elif q["type"] == "scene" and (q["bonne"] not in q["messages"] or
                                           {o["id"] for o in q["objets"]} != set(q["messages"])):
                erreur = "chaque objet doit avoir un message, et la bonne réponse doit être un objet"
            elif q["type"] in TYPES_COUPS:
                q["optimal"] = coups_optimaux(q)
                if not q["optimal"]:
                    erreur = "cette énigme n'a pas de solution"
            elif q["type"] == "allumettes":
                if _allumettes_lire(_allumettes_depart(q["depart"])) != q["depart"]:
                    erreur = "calcul de départ illisible"
            elif q["type"] == "morse" and any(ch not in MORSE for ch in q["reponse"]):
                erreur = "le mot doit être en majuscules sans accent"
            elif q["type"] == "billes" and not 1 <= q["lourde"] <= q["nombre"]:
                erreur = "la bille lourde doit exister"
        except (KeyError, TypeError, ValueError, IndexError, StopIteration) as e:
            erreur = f"champ manquant ou mal formé ({e})"
        if erreur:
            raise ValueError(f"questions_serie4.json, question {q.get('id')} : {erreur}")
        ids.add(q["id"])
    return questions


CACHES = {"reponse", "bonne", "messages", "apres", "lourde", "explication", "optimal"}


def version_publique(q, rng=__import__("random")):
    """Tout sauf la solution ; les règles des énigmes à coups sont rejouées par le navigateur."""
    pub = {k: v for k, v in q.items() if k not in CACHES}
    if q["type"] == "sons":
        pub["animaux"] = _melanger(q["animaux"], rng)  # il faut bien les fréquences pour jouer les sons
    elif q["type"] == "morse":
        pub["code"] = " ".join(MORSE[ch] for ch in q["reponse"])  # le son à jouer ; le décoder, c'est l'énigme
        pub["table"] = MORSE
    elif q["type"] == "allumettes":
        pub["places"] = sorted(_allumettes_depart(q["depart"]))
    return pub


def _texte(valeur):
    if valeur is None:
        return "—"
    if isinstance(valeur, list):
        return " ".join(str(v) for v in valeur)
    return str(valeur)


def corriger(q, brut, cartes=None, pays=None):
    """Même contrat que les autres séries : points (0-100), ta_reponse, bonne_reponse."""
    t = q["type"]
    res = {"points": 0, "ta_reponse": "Pas de réponse", "bonne_reponse": _solution(q)}
    if not isinstance(brut, dict):
        return res

    if t in TYPES_ESSAIS:
        tentatives = brut.get("tentatives")
        if not isinstance(tentatives, list) or not tentatives:
            return res
        tentatives = tentatives[:ESSAIS_MAX]
        for n, tentative in enumerate(tentatives, start=1):
            verdict = verifier(q, tentative)
            if verdict and verdict[0]:
                res["points"] = max(40, POINTS_MAX - 20 * (n - 1))
                res["ta_reponse"] = f"Résolu au {'premier' if n == 1 else f'{n}e'} essai"
                return res
        res["ta_reponse"] = f"Pas trouvé en {len(tentatives)} essai{'s' if len(tentatives) > 1 else ''}"
        if t == "scene" and isinstance(tentatives[-1], str) and tentatives[-1] in q["messages"]:
            res["ta_reponse"] += f" (dernier choix : {next(o['nom'] for o in q['objets'] if o['id'] == tentatives[-1])})"
        return res

    if t in TYPES_COUPS:
        coups = brut.get("coups")
        echecs = _nombre(brut.get("echecs")) or 0
        if isinstance(coups, list) and coups:
            if rejouer(q, coups):
                en_trop = max(0, len(coups) - q["optimal"])
                res["points"] = max(40, round(POINTS_MAX - 5 * en_trop - 10 * min(echecs, 6)))
                res["ta_reponse"] = (f"Résolu en {len(coups)} coups (le minimum est {q['optimal']})"
                                     + (f", après {int(echecs)} échec{'s' if echecs > 1 else ''}" if echecs else ""))
            else:
                res["ta_reponse"] = "Pas résolu"
        return res

    if t == "billes":
        pesees = brut.get("pesees") if isinstance(brut.get("pesees"), list) else []
        valides = [p for p in pesees if isinstance(p, dict) and peser(q, p.get("gauche"), p.get("droite"))]
        choix = brut.get("choix")
        if isinstance(choix, int) and not isinstance(choix, bool) and 1 <= choix <= q["nombre"]:
            n = len(valides)
            res["ta_reponse"] = f"Bille n° {choix} après {n} pesée{'s' if n > 1 else ''}"
            if choix == q["lourde"]:
                res["points"] = 100 if n <= 2 else 70 if n == 3 else 40
        return res
    return res


def _solution(q):
    t = q["type"]
    if t == "scene":
        return next(o["nom"] for o in q["objets"] if o["id"] == q["bonne"]) + " — " + q["messages"][q["bonne"]].lstrip("✅ ")
    if t == "suite":
        return f"{q['reponse']} : {q['explication']}"
    if t in ("cadenas", "escape", "morse"):
        return q["reponse"] + (" (8 pattes, 3 côtés, 5 h, 8+3+5−9 = 7)" if t == "escape" else "")
    if t == "bips":
        return f"{q['reponse']} bips aigus"
    if t == "couleurs":
        return " · ".join(q["reponse"])
    if t == "sons":
        return " ".join(a["emoji"] for a in sorted(q["animaux"], key=lambda a: a["frequence"]))
    if t == "matrice":
        forme, couleur, nombre = q["reponse"]
        return f"{nombre} × {forme} {couleur} (une forme par colonne, une couleur par ligne et par colonne, le nombre = la ligne)"
    if t == "allumettes":
        return "9−7=2 : la barre verticale du + complète le 5 en 9"
    if t == "billes":
        return f"La bille n° {q['lourde']}. Méthode : 3 contre 3, puis 1 contre 1 dans le bon groupe"
    if t in TYPES_COUPS:
        return f"Solution la plus courte : {q['optimal']} coups"
    return ""
