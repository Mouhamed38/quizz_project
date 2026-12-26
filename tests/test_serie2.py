"""Tests de la série 2 : choix de la série, cartes, correction de chaque type de question, page de résultat."""
import json
import re

import pytest

import app as appli
from app import CARTES, PAYS, QUESTIONS_SERIE2, ReponseInteractive, db
from cartes import distance_km
from serie2 import corriger, version_publique

PAR_ID = {q["id"]: q for q in QUESTIONS_SERIE2}


def note(qid, brut):
    return corriger(PAR_ID[qid], brut, CARTES, PAYS)["points"]


def clic(nom_carte, lon, lat):
    x, y = CARTES[nom_carte].projeter(lon, lat)
    return {"x": x, "y": y}


def reponses_parfaites():
    """La réponse idéale à chaque question, telle que le navigateur l'enverrait."""
    rep = {}
    for q in QUESTIONS_SERIE2:
        t = q["type"]
        if t == "carte":
            cible = q["cible"]
            if "pays" in cible:
                # Un point bien à l'intérieur du pays : la moyenne des sommets de son plus grand contour
                anneau = max((p[0] for p in PAYS[cible["pays"]]), key=len)
                lon = sum(p[0] for p in anneau) / len(anneau)
                lat = sum(p[1] for p in anneau) / len(anneau)
            else:
                lon, lat = cible["lon"], cible["lat"]
            brut = clic(q["carte"], lon, lat)
        elif t == "curseur":
            brut = q["reponse"]
        elif t == "classement":
            brut = q["elements"]
        elif t in ("drapeau", "anagramme", "saisie"):
            brut = q["reponse"]
        elif t == "multi":
            brut = q["bonnes"]
        elif t == "association":
            brut = q["droite"]
        elif t == "chrono":
            brut = q["cible_ms"]
        elif t == "melodie":
            brut = q["notes"]
        rep[f"rep_{q['id']}"] = json.dumps(brut)
    return rep


def test_vingt_questions_sans_qcm():
    assert len(QUESTIONS_SERIE2) == 20
    assert len({q["type"] for q in QUESTIONS_SERIE2}) >= 8


@pytest.mark.parametrize("nom", ["france", "monde"])
def test_la_projection_fait_l_aller_retour(nom):
    carte = CARTES[nom]
    for lon, lat in [(2.35, 48.85), (3.08, 45.77), (-1.55, 43.48)] if nom == "france" else [(105, 46), (-70, -15), (151, -33)]:
        x, y = carte.projeter(lon, lat)
        lon2, lat2 = carte.inverser(x, y)
        assert abs(lon - lon2) < 1e-6 and abs(lat - lat2) < 1e-6


def test_distance_paris_marseille():
    assert 650 < distance_km(48.8566, 2.3522, 43.2965, 5.3698) < 670


def test_les_cartes_scorent_selon_la_distance():
    assert note(101, clic("france", 3.087, 45.777)) == 100  # Clermont-Ferrand pile dessus
    pres = note(101, clic("france", 3.9, 45.9))  # ~65 km
    lyon = note(101, clic("france", 4.835, 45.764))  # ~135 km
    paris = note(101, clic("france", 2.35, 48.85))  # ~350 km
    assert 100 > pres > lyon > paris > 0
    assert note(102, clic("monde", 103.8, 47.0)) == 100  # en Mongolie
    assert 0 < note(102, clic("monde", 110.0, 38.0)) < 100  # en Chine, pas loin
    assert note(102, clic("monde", -60, -10)) == 0  # au Brésil


def test_un_clic_hors_carte_ou_trafique_vaut_zero():
    for brut in [None, {"x": -5, "y": 10}, {"x": "a", "y": 1}, [1, 2], {"x": 1e9, "y": 1e9}, {"x": float("nan"), "y": 2}]:
        assert note(101, brut) == 0


def test_correction_des_autres_types():
    assert note(103, 1889) == 100 and note(103, 1914) == 50 and note(103, 1999) == 0 and note(103, 3000) == 0
    q104 = PAR_ID[104]["elements"]
    assert note(104, q104) == 100 and note(104, q104[::-1]) == 0
    assert 0 < note(104, [q104[1], q104[0]] + q104[2:]) < 100
    assert note(104, ["n'importe quoi"]) == 0
    assert note(105, ["vert", "blanc", "orange"]) == 100
    assert note(105, ["orange", "blanc", "vert"]) == 20  # le drapeau de la Côte d'Ivoire : seul le blanc est bon
    assert note(105, ["violet", "blanc", "orange"]) == 0
    assert note(106, PAR_ID[106]["bonnes"]) == 100
    assert note(106, PAR_ID[106]["options"]) == 40  # tout cocher : 5 bonnes - 3 mauvaises
    assert note(106, []) == 0
    assert note(108, PAR_ID[108]["droite"]) == 100
    assert note(108, [PAR_ID[108]["droite"][0], None, None, None]) == 25
    assert note(109, 10000) == 100 and note(109, 11500) == 50 and note(109, 0) == 0
    assert note(110, PAR_ID[110]["notes"]) == 100 and note(110, ["la"] * 6) == 0
    assert note(113, "cameleon") == 100 and note(113, "CAMELONE") < 100
    assert note(120, "le Népal") == 100 and note(120, "NEPAL") == 100 and note(120, "Inde") == 0


def test_la_page_ne_donne_pas_les_reponses():
    for q in QUESTIONS_SERIE2:
        pub = version_publique(q)
        assert "reponse" not in pub and "cible" not in pub and "bonnes" not in pub
        if q["type"] == "classement":
            assert sorted(pub["elements"]) == sorted(q["elements"]) and pub["elements"] != q["elements"]


def test_parcours_complet(client, nouveau_joueur):
    joueur = nouveau_joueur()
    choix = client.get(f"/choix/{joueur}").get_data(as_text=True)
    assert f"/quizz/{joueur}" in choix and f"/serie2/{joueur}" in choix
    page = client.get(f"/serie2/{joueur}").get_data(as_text=True)
    assert "Clermont" in page and "45.7772" not in page and "CAMELEON" not in page

    reponse = client.post(f"/serie2/{joueur}", data={**reponses_parfaites(), "temps_101": "4321"})
    assert reponse.status_code == 302
    resultat = client.get("/resultat_serie2").get_data(as_text=True)
    assert "2000 pts" in resultat and "20,0 / 20" in resultat
    with appli.app.app_context():
        lignes = db.session.execute(db.select(ReponseInteractive).filter_by(user_id=joueur)).scalars().all()
    assert len(lignes) == 20 and all(l.points == 100 for l in lignes)
    assert next(l.temps_ms for l in lignes if l.question_id == 101) == 4321

    # Rejouer ne change rien : on retombe sur le résultat enregistré
    client.post(f"/serie2/{joueur}", data={})
    assert "2000 pts" in client.get("/resultat_serie2").get_data(as_text=True)
    # La série 1 reste jouable par le même joueur
    assert client.get(f"/quizz/{joueur}").status_code == 200


def test_reponses_vides_ou_trafiquees(client, nouveau_joueur):
    joueur = nouveau_joueur()
    client.post(f"/serie2/{joueur}", data={"rep_101": "{pas du json", "rep_103": "\"1889\"", "rep_105": "[1,2,3]"})
    resultat = client.get("/resultat_serie2").get_data(as_text=True)
    assert re.search(r">\s*0 pts", resultat)
    assert resultat.count("Pas de réponse") == 20


def test_resultat_sans_partie_renvoie_a_l_accueil(client):
    assert client.get("/resultat_serie2").status_code == 302
    assert client.get("/serie2/99999").status_code == 404
