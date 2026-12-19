"""Tests de la série 3 : correction de chaque mécanique, indices pendant le jeu, parcours complet."""
import json
import math

import app as appli
from app import CARTES, PAYS, QUESTIONS_SERIE3, ReponseInteractive, db
from serie3 import corriger, couleurs_motus, essai, version_publique

PAR_ID = {q["id"]: q for q in QUESTIONS_SERIE3}


def note(qid, brut):
    return corriger(PAR_ID[qid], brut, CARTES, PAYS)["points"]


def cercle(n=200, rayon=150, bruit=0.0):
    return [[210 + rayon * (1 + bruit * math.sin(7 * a)) * math.cos(a), 210 + rayon * (1 + bruit * math.sin(7 * a)) * math.sin(a)]
            for a in (2 * math.pi * i / n for i in range(n + 1))]


def reponses_parfaites():
    rep = {}
    for q in QUESTIONS_SERIE3:
        t = q["type"]
        if t == "motus":
            brut = [{5: "TABLE", 6: "TABLES", 7: "TABLEAU"}[len(q["reponse"])], q["reponse"]]
        elif t == "silhouette":
            brut = q["reponse"]
        elif t == "horloge":
            h, m = map(int, q["reponse"].split(":"))
            brut = {"h": h % 12, "m": m}
        elif t == "vraifaux":
            brut = [a["vrai"] for a in q["affirmations"]]
        elif t == "indices":
            brut = {"indices": 1, "reponse": q["reponse"]}
        elif t == "repartition":
            brut = q["reponse"]
        elif t == "justeprix":
            brut = [q["reponse"]]
        elif t == "reflexe":
            brut = [200] * q["essais"]
        elif t == "kim":
            brut = q["montres"]
        elif t == "etiquettes":
            brut = q["noms"]
        elif t == "oreille":
            brut = q["frequence"]
        elif t == "cercle":
            brut = cercle()
        elif t == "calcul":
            brut = [o["reponse"] for o in q["operations"]]
        elif t == "date":
            a, m, j = map(int, q["reponse"].split("-"))
            brut = [{"etape": "annee", "valeur": a}, {"etape": "mois", "valeur": m}, {"etape": "jour", "valeur": j}]
        rep[f"rep_{q['id']}"] = json.dumps(brut)
    return rep


def test_vingt_defis_et_aucun_type_de_la_serie_2():
    types = {q["type"] for q in QUESTIONS_SERIE3}
    assert len(QUESTIONS_SERIE3) == 20 and len(types) >= 12
    assert not types & set(appli.serie2.TYPES)


def test_motus():
    assert couleurs_motus("TERRE", "TIGRE") == ["bien", "absente", "absente", "bien", "bien"]
    assert couleurs_motus("GRRRR", "TIGRE") == ["mal", "absente", "absente", "bien", "absente"]
    assert note(201, ["TIGRE"]) == 100
    assert note(201, ["TABLE", "TERRE", "TIGRE"]) == 90
    assert note(201, ["TABLE"] * 6) == 0
    assert note(201, ["TIG"]) == 0
    assert essai(PAR_ID[201], "tigre") == {"couleurs": ["bien"] * 5}
    assert essai(PAR_ID[201], "TI GR") is None


def test_juste_prix():
    assert note(207, [8849]) == 100 and note(207, [8000, 9000, 8860]) == 100
    assert note(207, [1, 2, 3, 4, 8849]) == 76
    assert note(207, [1000] * 8) == 0
    assert essai(PAR_ID[207], 5000) == {"verdict": "plus"}
    assert essai(PAR_ID[207], 9000) == {"verdict": "moins"}
    assert essai(PAR_ID[207], 99999) is None


def test_autres_mecaniques():
    assert note(218, {"h": 11, "m": 40}) == 100 and note(218, {"h": 0, "m": 40}) == 54
    assert note(204, [None] * 8) == 0
    vrais = [a["vrai"] for a in PAR_ID[204]["affirmations"]]
    assert note(204, vrais[:6] + [None, None]) == 75
    assert note(205, {"indices": 1, "reponse": "marie curie"}) == 100
    assert note(205, {"indices": 4, "reponse": "Curie"}) == 25
    assert note(205, {"indices": 9, "reponse": "Curie"}) == 0
    assert note(206, [78, 21, 1]) == 100 and note(206, [58, 41, 1]) == 0 and note(206, [50, 50, 10]) == 0
    assert note(208, [200, 250, 300]) == 100 and note(208, [600, 600, 600]) == 0
    assert note(209, PAR_ID[209]["montres"] + PAR_ID[209]["leurres"]) == 25
    assert note(210, PAR_ID[210]["noms"][:2] + [None] * 3) == 40
    assert note(211, 440) == 100 and note(211, 466.16) == 0 and 0 < note(211, 450) < 100
    assert note(215, [68, 403, 643, 12, None, 0]) == 67


def test_le_cercle():
    assert note(213, cercle()) == 100
    assert 0 < note(213, cercle(bruit=0.08)) < 100
    assert note(213, cercle()[:60]) == 0  # pas fermé
    assert note(213, [[10, 10]] * 30) == 0
    assert note(213, "n'importe quoi") == 0


def test_etiquettes_tombent_dans_leur_pays():
    from cartes import point_dans_polygones
    q = PAR_ID[210]
    pub = version_publique(q, CARTES, PAYS)
    for (x, y), code in zip(pub["points"], q["pays"]):
        lon, lat = CARTES["monde"].inverser(x, y)
        assert point_dans_polygones(lon, lat, PAYS[code])


def test_la_page_ne_donne_pas_les_reponses():
    for q in QUESTIONS_SERIE3:
        pub = version_publique(q, CARTES, PAYS)
        assert "reponse" not in pub and "leurres" not in pub and "pays" not in pub


def test_parcours_complet_et_essais(client, nouveau_joueur):
    joueur = nouveau_joueur()
    assert f"/serie3/{joueur}" in client.get(f"/choix/{joueur}").get_data(as_text=True)
    page = client.get(f"/serie3/{joueur}").get_data(as_text=True)
    assert "TIGRE" not in page and "8849" not in page

    assert client.post("/serie3/essai/201", json={"essai": "TIGRE"}).get_json() == {"couleurs": ["bien"] * 5}
    assert client.post("/serie3/essai/207", json={"essai": 100}).get_json() == {"verdict": "plus"}
    assert client.post("/serie3/essai/207", json={"essai": "abc"}).status_code == 400
    assert client.post("/serie3/essai/221", json={"essai": "x"}).status_code == 400
    assert client.post("/serie99/essai/201", json={"essai": "TIGRE"}).status_code == 404

    client.post(f"/serie3/{joueur}", data=reponses_parfaites())
    resultat = client.get("/resultat_serie3").get_data(as_text=True)
    assert "2000 pts" in resultat and "Série 3 terminée" in resultat
    with appli.app.app_context():
        lignes = db.session.execute(db.select(ReponseInteractive).filter_by(user_id=joueur, serie=3)).scalars().all()
    assert len(lignes) == 20 and all(l.points == 100 for l in lignes)

    # Les séries sont indépendantes : la 2 reste à jouer
    assert client.get(f"/serie2/{joueur}").status_code == 200


def test_reponses_vides(client, nouveau_joueur):
    joueur = nouveau_joueur()
    client.post(f"/serie3/{joueur}", data={"rep_201": "[1,2]", "rep_213": "{}"})
    resultat = client.get("/resultat_serie3").get_data(as_text=True)
    assert 'class="gros">0 pts' in resultat


def test_motus_seulement_des_vrais_mots():
    q = PAR_ID[201]
    assert essai(q, "ZZZZZ") == {"inconnu": True}
    assert "couleurs" in essai(q, "CHIEN")
    assert note(201, ["ZZZZZ", "TIGRE"]) == 0  # un faux mot rend la partie invalide


def test_date_exacte():
    q = PAR_ID[221]  # chute du mur de Berlin, 9 novembre 1989
    assert essai(q, {"etape": "annee", "valeur": 1980}) == {"verdict": "plus"}
    assert essai(q, {"etape": "mois", "valeur": 13}) is None
    parfait = [{"etape": "annee", "valeur": 1989}, {"etape": "mois", "valeur": 11}, {"etape": "jour", "valeur": 9}]
    assert note(221, parfait) == 100
    assert note(221, parfait[:2]) == 40
    assert note(221, [{"etape": "mois", "valeur": 11}]) == 0  # le mois avant l'année : incohérent


def test_nombre_contre_la_montre():
    q = PAR_ID[222]
    essais = list(range(1, 18)) + [q["reponse"]]  # trouvé au 18e essai : un de plus que les 17 parfaits
    assert note(222, essais) == 95
