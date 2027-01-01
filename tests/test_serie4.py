"""Tests de la série 4 : règles des énigmes, essais pendant le jeu, parcours complet."""
import json

import app as appli
from app import QUESTIONS_SERIE4, ReponseInteractive, db
from serie4 import corriger, essai, rejouer, version_publique

PAR_ID = {q["id"]: q for q in QUESTIONS_SERIE4}

SOLUTIONS_COUPS = {
    304: ["chevre", None, "loup", "chevre", "chou", None, "chevre"],
    306: None,  # calculée dans le test
    309: [[0, 2], [0, 1], [2, 1], [0, 2], [1, 0], [1, 2], [0, 2]],
    312: ["remplir_grand", "grand_vers_petit", "vider_petit", "grand_vers_petit", "remplir_grand", "grand_vers_petit"],
}


def note(qid, brut):
    return corriger(PAR_ID[qid], brut)["points"]


def solution_lumieres(q):
    from itertools import product
    for clics in sorted(product((0, 1), repeat=9), key=sum):
        coups = [i for i, x in enumerate(clics) if x]
        if rejouer(q, coups):
            return coups


def solution_bfs(q):
    """Plus court chemin pour le labyrinthe et le taquin, pour vérifier que l'optimum annoncé est atteignable."""
    from collections import deque
    if q["type"] == "labyrinthe":
        plan = q["plan"]
        depart = next((r, c) for r, l in enumerate(plan) for c, ch in enumerate(l) if ch == "S")
        dirs = {"h": (-1, 0), "b": (1, 0), "g": (0, -1), "d": (0, 1)}
        vus, file = {depart: []}, deque([depart])
        while file:
            p = file.popleft()
            if plan[p[0]][p[1]] == "F":
                return vus[p]
            for d, (dr, dc) in dirs.items():
                v = (p[0] + dr, p[1] + dc)
                if plan[v[0]][v[1]] != "#" and v not in vus:
                    vus[v] = vus[p] + [d]
                    file.append(v)
    depart = tuple(q["depart"])
    vus, file = {depart: []}, deque([depart])
    while file:
        e = file.popleft()
        if e == (1, 2, 3, 4, 5, 6, 7, 8, 0):
            return vus[e]
        z = e.index(0)
        for i in range(9):
            if abs(i // 3 - z // 3) + abs(i % 3 - z % 3) == 1:
                t = list(e)
                t[z], t[i] = t[i], 0
                t = tuple(t)
                if t not in vus:
                    vus[t] = vus[e] + [i]
                    file.append(t)


def reponses_parfaites():
    rep = {}
    for q in QUESTIONS_SERIE4:
        t = q["type"]
        if t == "scene":
            brut = {"tentatives": [q["bonne"]]}
        elif t in ("suite", "bips", "cadenas", "escape", "couleurs", "matrice", "morse"):
            brut = {"tentatives": [q["reponse"]]}
        elif t == "sons":
            brut = {"tentatives": [[a["emoji"] for a in sorted(q["animaux"], key=lambda a: a["frequence"])]]}
        elif t == "allumettes":
            places = set(version_publique(q)["places"])
            brut = {"tentatives": [sorted(places - {"1v"} | {"0b"})]}
        elif t == "billes":
            brut = {"pesees": [{"gauche": [1, 2, 3], "droite": [4, 5, 6]}, {"gauche": [4], "droite": [5]}], "choix": q["lourde"]}
        elif t == "lumieres":
            brut = {"coups": solution_lumieres(q), "echecs": 0}
        elif t in ("labyrinthe", "taquin"):
            brut = {"coups": solution_bfs(q), "echecs": 0}
        else:
            brut = {"coups": SOLUTIONS_COUPS[q["id"]], "echecs": 0}
        rep[f"rep_{q['id']}"] = json.dumps(brut)
    return rep


def test_vingt_enigmes_toutes_resolubles():
    assert len(QUESTIONS_SERIE4) == 20
    for cle, valeur in reponses_parfaites().items():
        qid = int(cle.split("_")[1])
        assert note(qid, json.loads(valeur)) == 100, qid


def test_les_essais_coutent_des_points():
    assert note(301, {"tentatives": ["eau", "couvercle"]}) == 80
    assert note(301, {"tentatives": ["eau", "ventilo", "farine", "eau", "couvercle"]}) == 40
    assert note(301, {"tentatives": ["eau", "farine"]}) == 0
    assert note(303, {"tentatives": ["123", "042"]}) == 80
    assert note(303, {"tentatives": [[1, 2]]}) == 0


def test_regles_des_enigmes_a_coups():
    riviere = PAR_ID[304]
    assert not rejouer(riviere, ["loup"])  # la chèvre mange le chou… c'est perdu d'avance
    assert not rejouer(riviere, ["chou", None, "chevre"])
    assert rejouer(riviere, SOLUTIONS_COUPS[304])
    assert not rejouer(PAR_ID[309], [[0, 1], [0, 1]])  # gros disque sur un petit
    assert not rejouer(PAR_ID[315], ["g"])  # dans le mur
    assert not rejouer(PAR_ID[316], [0])  # case pas voisine du trou
    # Plus long que la solution optimale : 5 points de moins par coup en trop, 10 par échec
    assert note(309, {"coups": [[0, 1], [1, 0]] + SOLUTIONS_COUPS[309], "echecs": 0}) == 90
    assert note(304, {"coups": SOLUTIONS_COUPS[304], "echecs": 2}) == 80
    assert note(304, {"coups": ["loup"], "echecs": 0}) == 0


def test_allumettes():
    q = PAR_ID[311]
    places = set(version_publique(q)["places"])
    assert essai(q, sorted(places - {"1v"} | {"0b"})) == {"ok": True, "message": "✅ 9 − 7 = 2 : bien vu !"}
    assert essai(q, sorted(places))is None  # rien n'a bougé
    assert essai(q, sorted(places - {"1v", "0a"} | {"0b", "0e"})) is None  # deux allumettes bougées
    assert essai(q, sorted(places - {"0a"} | {"0e"}))["ok"] is False


def test_billes():
    q = PAR_ID[320]
    assert essai(q, {"gauche": [1, 2, 3], "droite": [4, 5, 6]}) == {"resultat": "droite"}
    assert essai(q, {"gauche": [1], "droite": [1]}) is None
    assert essai(q, {"choix": 6}) == {"ok": True}
    assert note(320, {"pesees": [{"gauche": [1], "droite": [2]}] * 3, "choix": 6}) == 70
    assert note(320, {"pesees": [], "choix": 2}) == 0


def test_la_page_ne_donne_pas_les_reponses():
    for q in QUESTIONS_SERIE4:
        pub = version_publique(q)
        for cle in ("reponse", "bonne", "messages", "lourde", "explication"):
            assert cle not in pub


def test_parcours_complet(client, nouveau_joueur):
    joueur = nouveau_joueur()
    assert f"/serie4/{joueur}" in client.get(f"/choix/{joueur}").get_data(as_text=True)
    page = client.get(f"/serie4/{joueur}").get_data(as_text=True)
    assert "8357" not in page and "312211" not in page
    assert client.post("/serie4/essai/303", json={"essai": "042"}).get_json() == {"ok": True}
    assert client.post("/serie4/essai/301", json={"essai": "eau"}).get_json()["ok"] is False
    assert client.post("/serie4/essai/301", json={"essai": ["x"]}).status_code == 400

    client.post(f"/serie4/{joueur}", data=reponses_parfaites())
    resultat = client.get("/resultat_serie4").get_data(as_text=True)
    assert 'class="gros">2000 pts' in resultat
    with appli.app.app_context():
        lignes = db.session.execute(db.select(ReponseInteractive).filter_by(user_id=joueur, serie=4)).scalars().all()
    assert len(lignes) == 20


def test_reponses_vides(client, nouveau_joueur):
    joueur = nouveau_joueur()
    client.post(f"/serie4/{joueur}", data={"rep_304": "{\"coups\": 5}", "rep_320": "[]"})
    assert 'class="gros">0 pts' in client.get("/resultat_serie4").get_data(as_text=True)
