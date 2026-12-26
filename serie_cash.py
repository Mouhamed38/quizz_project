"""Séries « Cash, Carré ou Duo » : on tape sa réponse sans propositions, ou on achète de l'aide.

- Cash  : le joueur écrit la réponse lui-même -> 100 points.
- Carré : il demande 4 propositions -> 50 points s'il clique la bonne.
- Duo   : il demande 2 propositions -> 25 points.

L'orthographe n'a pas besoin d'être parfaite : accents, majuscules, lettres doublées, « an »/« en »,
« ph »/« f », lettres muettes en fin de mot et petites fautes de frappe sont pardonnés, et le joueur
voit alors la bonne orthographe. Si c'est « presque » ça, il a droit à un deuxième essai.

Tout se joue avec le serveur pendant la partie (route /serie<n>/essai/<id>) : l'état de chaque question
est gardé dans la session Flask, pas dans le navigateur. Recharger la page ne permet donc pas de
retenter une question ratée, ni de répondre « cash » après avoir vu les propositions.

Types de questions :
- "cash"   : réponse en texte (champ "reponse", "variantes" acceptées, "refus" = réponses proches mais fausses)
- "nombre" : réponse chiffrée, juste si l'écart est <= "tolerance"
- "liste"  : il faut citer plusieurs éléments ("elements" = liste de [nom, variantes…], "attendus" = combien) ;
             pas de carré ni de duo, les points dépendent du nombre d'éléments trouvés.
Règle d'or, comme pour les autres séries : ne jamais changer ni réutiliser l'id d'une question.
"""
import json
import random
import re
import unicodedata

POINTS_MAX = 100
POINTS = {"cash": 100, "carre": 50, "duo": 25}
ESSAIS_CASH = 2          # un deuxième essai n'est possible qu'après un « presque »
TEXTE_MAX = 80
TYPES = {"cash", "nombre", "liste"}
# « c'est Zidane », « je pense que c'est Zidane », « la réponse est Zidane » -> « Zidane »
BLABLA = re.compile(r"^((c est|cest|ce serait|je (pense|crois|dirais|dis)( que)?( c est)?|il s agit d[eu]?|la reponse est|reponse) )+")
ARTICLES = {"le", "la", "les", "l", "un", "une", "des", "du", "de", "d", "the", "el", "los", "las"}


# ---------- Comparaison tolérante ----------

def cle(texte):
    """« L'Île-de-France ! » -> « iledefrance » : minuscules, sans accents, sans articles du début ni ponctuation."""
    texte = str(texte).replace("œ", "oe").replace("Œ", "oe").replace("æ", "ae")
    texte = unicodedata.normalize("NFD", texte).encode("ascii", "ignore").decode().lower()
    texte = " ".join(re.sub(r"[^a-z0-9]+", " ", texte).split())
    texte = BLABLA.sub("", texte)
    mots = texte.split()
    while len(mots) > 1 and mots[0] in ARTICLES:
        mots = mots[1:]
    return "".join(mots)


REMPLACEMENTS = [("ph", "f"), ("ch", "§"), ("sh", "§"), ("th", "t"), ("qu", "k"), ("ck", "k"), ("cc", "k"),
                 ("eau", "o"), ("au", "o"), ("ai", "e"), ("ei", "e"), ("er", "e"), ("ez", "e"), ("et", "e"),
                 ("em", "an"), ("en", "an"), ("am", "an"), ("y", "i"), ("w", "v"), ("z", "s"), ("h", "")]


def phonetique(texte):
    """Écriture « à l'oreille » : Bonapart, Bonaparte et Bonnaparte donnent la même chose."""
    t = cle(texte)
    t = re.sub(r"c(?=[aou])", "k", t)
    t = re.sub(r"c(?=[eiy])", "s", t)
    t = re.sub(r"g(?=[ei])", "j", t)
    for avant, apres in REMPLACEMENTS:
        t = t.replace(avant, apres)
    t = re.sub(r"(.)\1+", r"\1", t)           # lettres doublées : Rolling -> Roling
    t = re.sub(r"(?<=.)[estxd]+$", "", t)     # lettres muettes à la fin : Bonaparte -> Bonapart
    return t


def distance(a, b):
    """Distance de Damerau-Levenshtein : lettres en trop, en moins, remplacées ou inversées."""
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        d[i][0] = i
    for j in range(len(b) + 1):
        d[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            cout = a[i - 1] != b[j - 1]
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cout)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


def tolerance(longueur):
    """Nombre de fautes de frappe pardonnées selon la longueur du mot."""
    return 0 if longueur <= 4 else 1 if longueur <= 7 else 2 if longueur <= 12 else 3


def comparer(saisie, attendu):
    """« juste », « presque » ou « faux » pour une saisie face à une réponse acceptée."""
    a, b = cle(saisie), cle(attendu)
    if not a or not b:
        return "faux"
    if a == b or phonetique(saisie) == phonetique(attendu):
        return "juste"
    pa, pb = phonetique(saisie), phonetique(attendu)
    ecart, ecart_phon = distance(a, b), distance(pa, pb)
    # Fautes de frappe : quelques lettres de travers ; à l'oreille, on est un cran plus sévère
    if ecart <= tolerance(len(b)) or ecart_phon <= tolerance(len(pb)) - 1:
        return "juste"
    # « Presque » : une faute de plus que permis, et au plus un tiers du mot -> deuxième essai
    proche = min(ecart, ecart_phon)
    if len(b) >= 5 and proche <= tolerance(len(b)) + 1 and proche <= len(b) // 3:
        return "presque"
    return "faux"


def juger(q, saisie):
    """Verdict d'une réponse libre pour une question « cash » ou « nombre »."""
    if q["type"] == "nombre":
        valeur = lire_nombre(saisie)
        if valeur is None:
            return "faux"
        ecart = abs(valeur - q["reponse"])
        if ecart <= q.get("tolerance", 0):
            return "juste"
        return "presque" if q.get("tolerance", 0) and ecart <= 2 * q["tolerance"] else "faux"
    if any(cle(saisie) == cle(r) for r in q.get("refus", [])):
        return "faux"
    verdicts = [comparer(saisie, r) for r in [q["reponse"]] + q.get("variantes", [])]
    return "juste" if "juste" in verdicts else "presque" if "presque" in verdicts else "faux"


def lire_nombre(texte):
    texte = str(texte).replace(" ", "").replace(" ", "").replace(",", ".")
    m = re.fullmatch(r"[-+]?\d+(\.\d+)?", texte)
    return float(texte) if m else None


def element_trouve(q, saisie):
    """Index de l'élément d'une liste reconnu dans la saisie, ou None."""
    for i, noms in enumerate(q["elements"]):
        if any(comparer(saisie, nom) == "juste" for nom in noms):
            return i
    return None


# ---------- Chargement ----------

def charger_questions_cash(chemin):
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
            elif not q.get("texte"):
                erreur = "texte manquant"
            elif q["type"] == "liste":
                if not 1 <= q["attendus"] <= len(q["elements"]) or any(not noms for noms in q["elements"]):
                    erreur = "il faut au moins « attendus » éléments, chacun avec au moins un nom"
            else:
                pieges = q["pieges"]
                if len(pieges) != 3 or len({str(p) for p in pieges} | {str(q["reponse"])}) != 4:
                    erreur = "il faut exactement 3 pièges, tous différents de la réponse"
                elif q["type"] == "cash" and not q.get("carre_direct") and any(juger(q, p) == "juste" for p in pieges):
                    erreur = "un piège serait accepté comme bonne réponse : il est trop proche"
                elif q["type"] == "nombre" and any(abs(p - q["reponse"]) <= q.get("tolerance", 0) for p in pieges):
                    erreur = "un piège est dans la tolérance"
                elif q.get("carre_direct") and q["type"] != "cash":
                    erreur = "« carre_direct » (4 propositions d'office) ne marche qu'avec le type cash"
        except (KeyError, TypeError) as e:
            erreur = f"champ manquant ou mal formé ({e})"
        if erreur:
            raise ValueError(f"{chemin.rsplit('/', 1)[-1]}, question {q.get('id')} : {erreur}")
        ids.add(q["id"])
    return questions


# ---------- Ce que voit le navigateur ----------

def _affiche(valeur, q):
    if q["type"] == "nombre":
        v = int(valeur) if float(valeur).is_integer() else valeur
        return f"{v:,}".replace(",", " ") + (f" {q['unite']}" if q.get("unite") else "")
    return str(valeur)


def resume(q, etat):
    """Ce que le navigateur a le droit de savoir d'une question déjà jouée (pour la réafficher)."""
    if not etat:
        return None
    r = {"mode": etat.get("mode"), "fini": bool(etat.get("fini")), "essais": etat.get("essais", [])}
    if etat.get("options"):
        r["options"] = etat["options"]
    if q["type"] == "liste":
        r["trouves"] = [q["elements"][i][0] for i in etat.get("trouves", [])]
        r["rates"] = etat.get("rates", 0)
    if etat.get("fini"):
        r.update(points=points_de(q, etat), bonne=solution(q))
        if q["type"] != "liste":
            r["option"] = _affiche(q["reponse"], q)
    return r


def version_publique(q, etat=None):
    pub = {k: q[k] for k in ("id", "type", "texte", "theme") if k in q}
    for k in ("unite", "emoji", "attendus", "indice"):
        if k in q:
            pub[k] = q[k]
    if q["type"] == "liste":
        pub["essais_max"] = essais_liste(q)
    if q.get("carre_direct"):
        pub.update(carre_direct=True, options=options_fixes(q))
    pub["deja"] = resume(q, etat)
    return pub


def essais_liste(q):
    return q["attendus"] + 3


# ---------- Pendant la partie ----------

def options(q, combien, rng=random):
    choix = [q["reponse"]] + q["pieges"][: combien - 1]
    rng.shuffle(choix)
    return [_affiche(c, q) for c in choix]


def options_fixes(q):
    """Les 4 propositions d'une question « carre_direct » : mélangées, mais toujours dans le même ordre pour cette question."""
    return options(q, 4, random.Random(q["id"]))


def essai(q, valeur, etat, rng=random):
    """Une action du joueur ; met à jour « etat » (gardé en session) et renvoie la réponse, ou None si invalide.

    valeur = {"cash": "texte"} | {"aide": 4 ou 2} | {"choix": "texte d'une option"} | {"element": "texte"}
    """
    if not isinstance(valeur, dict) or etat.get("fini"):
        return None
    t = q["type"]

    if t == "liste":
        saisie = valeur.get("element")
        if not isinstance(saisie, str) or not saisie.strip():
            return None
        saisie = saisie.strip()[:TEXTE_MAX]
        etat.setdefault("mode", "liste")
        trouves = etat.setdefault("trouves", [])
        etat.setdefault("essais", []).append(saisie)
        i = element_trouve(q, saisie)
        if i is not None and i not in trouves:
            trouves.append(i)
            rep = {"verdict": "juste", "nom": q["elements"][i][0]}
        elif i is not None:
            rep = {"verdict": "deja", "nom": q["elements"][i][0]}
        else:
            etat["rates"] = etat.get("rates", 0) + 1
            rep = {"verdict": "faux"}
        if len(trouves) >= q["attendus"] or len(etat["essais"]) >= essais_liste(q):
            etat["fini"] = True
        rep.update(fini=bool(etat.get("fini")), trouves=len(trouves))
        if etat.get("fini"):
            rep.update(points=points_de(q, etat), bonne=solution(q))
        return rep

    if q.get("carre_direct"):
        # Question à 4 propositions d'office (ex. « Que signifie pléthore ? ») : pas de cash ni de duo
        if "choix" not in valeur:
            return None
        etat.setdefault("mode", "carre")
        etat.setdefault("options", options_fixes(q))

    if "cash" in valeur:
        saisie = valeur["cash"]
        if etat.get("mode") not in (None, "cash") or not isinstance(saisie, str) or not saisie.strip():
            return None
        saisie = saisie.strip()[:TEXTE_MAX]
        etat["mode"] = "cash"
        essais = etat.setdefault("essais", [])
        essais.append(saisie)
        verdict = juger(q, saisie)
        if verdict == "presque" and len(essais) < ESSAIS_CASH:
            return {"verdict": "presque"}
        etat["fini"] = True
        verdict = "juste" if verdict == "juste" else "faux"
        return {"verdict": verdict, "bonne": solution(q), "option": _affiche(q["reponse"], q), "points": points_de(q, etat),
                "orthographe": verdict == "juste" and cle(saisie) != cle(q["reponse"]) and t == "cash"}

    if "aide" in valeur:
        combien = valeur["aide"]
        if combien not in (4, 2) or etat.get("mode") == "cash":
            return None
        if etat.get("mode") == "duo" or (etat.get("mode") == "carre" and combien == 4):
            return {"options": etat["options"]}       # déjà demandé : on renvoie les mêmes
        if etat.get("mode") == "carre":               # carré puis duo : on enlève deux pièges du carré
            garde = [o for o in etat["options"] if o in (_affiche(q["reponse"], q), _affiche(q["pieges"][0], q))]
            etat.update(mode="duo", options=garde)
        else:
            etat.update(mode="carre" if combien == 4 else "duo", options=options(q, combien, rng))
        return {"options": etat["options"]}

    if "choix" in valeur:
        choix = valeur["choix"]
        if etat.get("mode") not in ("carre", "duo") or choix not in etat.get("options", []):
            return None
        etat.update(choix=choix, fini=True)
        juste = choix == _affiche(q["reponse"], q)
        return {"verdict": "juste" if juste else "faux", "bonne": solution(q), "option": _affiche(q["reponse"], q),
                "points": points_de(q, etat)}
    return None


# ---------- Correction ----------

def points_de(q, etat):
    if not isinstance(etat, dict):
        return 0
    if q["type"] == "liste":
        trouves = {i for i in etat.get("trouves", []) if isinstance(i, int) and 0 <= i < len(q["elements"])}
        return round(POINTS_MAX * min(len(trouves), q["attendus"]) / q["attendus"])
    mode = etat.get("mode")
    if mode == "cash":
        essais = [e for e in etat.get("essais", []) if isinstance(e, str)][:ESSAIS_CASH]
        return POINTS["cash"] if any(juger(q, e) == "juste" for e in essais) else 0
    if mode in ("carre", "duo"):
        return POINTS[mode] if etat.get("choix") == _affiche(q["reponse"], q) else 0
    return 0


def solution(q):
    if q["type"] == "liste":
        noms = [noms[0] for noms in q["elements"]]
        return ", ".join(noms)
    texte = _affiche(q["reponse"], q)
    if q["type"] == "nombre" and q.get("tolerance"):
        texte += f" (à {_affiche(q['tolerance'], q)} près)"
    return texte + (f" — {q['info']}" if q.get("info") else "")


def corriger(q, brut, cartes=None, pays=None):
    """Même contrat que les autres séries ; « brut » est l'état gardé par le serveur pendant la partie."""
    res = {"points": 0, "ta_reponse": "Pas de réponse", "bonne_reponse": solution(q)}
    if not isinstance(brut, dict) or not brut.get("mode"):
        return res
    res["points"] = points_de(q, brut)
    mode = brut["mode"]
    essais = [e for e in brut.get("essais", []) if isinstance(e, str)]
    if q["type"] == "liste":
        trouves = [q["elements"][i][0] for i in brut.get("trouves", []) if isinstance(i, int) and 0 <= i < len(q["elements"])]
        res["ta_reponse"] = (f"{len(trouves)}/{q['attendus']} trouvé{'s' if len(trouves) > 1 else ''}"
                             + (f" : {', '.join(trouves)}" if trouves else ""))
    elif mode == "cash":
        res["ta_reponse"] = "💰 Cash : « " + " », puis « ".join(essais) + " »" if essais else "Pas de réponse"
    else:
        res["ta_reponse"] = ("🟨 Carré" if mode == "carre" else "✌️ Duo") + (f" : {brut['choix']}" if brut.get("choix") else " (pas de choix)")
    res["mode"] = mode
    return res
