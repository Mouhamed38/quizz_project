"""Tests de la série test 9 : jeux de mémoire et de dessin, notés par le serveur."""
import math

import app as appli
from serie9 import CONTOUR_FRANCE, corriger, echantillonner, etoile

PAR_ID = appli.SERIES[9]["par_id"]


def note(qid, brut):
    return corriger(PAR_ID[qid], brut)["points"]


def test_memoire():
    q = PAR_ID[801]
    assert note(801, q["suite"][:10]) == 100 and note(801, q["suite"][:5]) == 50 and note(801, ["violet"]) == 0
    cartes = PAR_ID[802]["cartes"]
    coups = [[i, cartes.index(c, i + 1)] for i, c in enumerate(cartes) if c not in cartes[:i]]
    assert note(802, coups) == 100
    d = PAR_ID[803]
    changees = [i for i, (a, b) in enumerate(zip(d["avant"], d["apres"])) if a != b]
    assert note(803, changees) == 100 and note(803, changees[:2] + [0]) == 50
    assert note(804, PAR_ID[804]["nombres"]) == 100 and note(804, ["4729", "faux"]) == 14
    g = PAR_ID[805]
    assert note(805, [g["grille"].index(e) for e in g["questions"]]) == 100


def test_dessins():
    assert note(806, PAR_ID[806]["points"]) == 100
    assert note(806, [[0, 0]]) == 0
    assert note(807, [list(p) for p in echantillonner(etoile(), fermer=True)]) == 100
    assert note(807, [[50 + i, 50] for i in range(100)]) < 30  # un trait n'est pas une étoile
    # La France dessinée plus petite et ailleurs : seule la forme compte
    petite = [[x * 0.5 + 20, y * 0.5 + 30] for x, y in echantillonner(CONTOUR_FRANCE, fermer=True)]
    assert note(810, petite) == 100
    cercle = [[200 + 150 * math.cos(a / 20), 200 + 150 * math.sin(a / 20)] for a in range(126)]
    assert note(810, cercle) < 100
    ligne = [[50 + i * 3, 200] for i in range(100)]
    carre = [list(p) for p in echantillonner([(100, 100), (300, 100), (300, 300), (100, 300)], fermer=True)]
    assert note(808, {"ligne": ligne, "carre": carre}) == 100
    route = [list(p) for p in echantillonner(PAR_ID[809]["route"])]
    assert note(809, {"trace": route, "temps_ms": 5000}) == 100
    assert note(809, {"trace": route[:20], "temps_ms": 5000}) == 0  # arrivée pas atteinte


def test_parcours(client, nouveau_joueur):
    joueur = nouveau_joueur()
    assert "/serie9/" not in client.get(f"/choix/{joueur}").get_data(as_text=True)  # série test : jouable, mais pas proposée
    assert client.get(f"/serie9/{joueur}").status_code == 200
    client.post(f"/serie9/{joueur}", data={})
    assert "Série 9 terminée" in client.get("/resultat_serie9").get_data(as_text=True)
