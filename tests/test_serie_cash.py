"""Tests des séries 5 à 8 (Cash, Carré ou Duo) : orthographe tolérante, aides, état gardé par le serveur."""
import json
import random

import pytest

import app as appli
from serie_cash import comparer, corriger, essai, juger

SERIES_CASH = (5, 6, 7, 8)


def question(qid):
    for n in SERIES_CASH:
        if qid in appli.SERIES[n]["par_id"]:
            return appli.SERIES[n]["par_id"][qid]
    raise KeyError(qid)


@pytest.mark.parametrize("saisie, attendu", [
    ("napoleon bonapart", "Napoléon Bonaparte"), ("rolingstone", "Rolling Stones"), ("Rosa Park", "Rosa Parks"),
    ("erare humanum est", "Errare humanum est"), ("hipocamp", "hippocampe"), ("Boutflika", "Bouteflika"),
    ("Euritmiks", "Eurythmics"), ("Woodie", "Woody"), ("Kilimanjaro", "Kilimandjaro"), ("Croutar", "Croûtard"),
    ("Expeliarmus", "Expelliarmus"), ("les rolling stones", "Rolling Stones"), ("c'est Zinédine Zidane", "Zinedine Zidane"), ("je pense que c'est Varsovie", "Varsovie"),
])
def test_fautes_pardonnees(saisie, attendu):
    assert comparer(saisie, attendu) == "juste"


@pytest.mark.parametrize("saisie, attendu", [
    ("Iran", "Irak"), ("Mozart", "Monet"), ("Seine", "Danube"), ("Australie", "Autriche"), ("tibia", "péroné"),
])
def test_mauvaises_reponses_refusees(saisie, attendu):
    assert comparer(saisie, attendu) == "faux"


def test_presque_donne_un_deuxieme_essai():
    assert comparer("Fedon", "Frodon") == "presque"
    q = question(415)  # Louis XVI : les autres Louis sont refusés même s'ils s'écrivent presque pareil
    assert juger(q, "louis 16") == "juste"
    assert juger(q, "Louis XIV") == "faux"
    etat = {}
    q = question(608)  # Athletic Bilbao
    assert essai(q, {"cash": "Bulbau"}, etat)["verdict"] == "presque"
    rep = essai(q, {"cash": "bilbao"}, etat)
    assert rep["verdict"] == "juste" and rep["points"] == 100
    assert essai(q, {"cash": "bilbao"}, etat) is None  # question terminée


def test_nombre_avec_tolerance():
    q = question(404)  # Everest, à 100 m près
    assert juger(q, "8 800") == "juste" and juger(q, "8849") == "juste"
    assert juger(q, "8700") == "presque" and juger(q, "8000") == "faux" and juger(q, "huit mille") == "faux"


def test_carre_puis_choix():
    q = question(401)
    etat = {}
    options = essai(q, {"aide": 4}, etat, random.Random(1))["options"]
    assert len(options) == 4 and "Varsovie" in options
    assert essai(q, {"cash": "Varsovie"}, etat) is None  # plus de cash après avoir vu les propositions
    assert essai(q, {"aide": 2}, etat)["options"] == [o for o in options if o in ("Varsovie", "Cracovie")]
    rep = essai(q, {"choix": "Varsovie"}, etat)
    assert rep["verdict"] == "juste" and rep["points"] == 25  # carré puis duo : c'est le duo qui compte
    assert corriger(q, etat)["points"] == 25


def test_liste():
    q = question(611)
    etat = {}
    assert essai(q, {"element": "bayern"}, etat)["verdict"] == "juste"
    assert essai(q, {"element": "Bayern Munich"}, etat)["verdict"] == "deja"
    assert essai(q, {"element": "Schalke"}, etat)["verdict"] == "faux"
    assert corriger(q, etat)["points"] == 33
    essai(q, {"element": "dortmund"}, etat)
    rep = essai(q, {"element": "Hambourg"}, etat)
    assert rep["fini"] and rep["points"] == 100


def test_parcours_complet(client, nouveau_joueur):
    joueur = nouveau_joueur()
    page_choix = client.get(f"/choix/{joueur}").get_data(as_text=True)
    assert all(f"/serie{n}/{joueur}" in page_choix for n in SERIES_CASH)
    page = client.get(f"/serie5/{joueur}").get_data(as_text=True)
    assert "Varsovie" not in page  # le navigateur ne reçoit ni réponses ni pièges
    assert client.post("/serie5/essai/401", json={"essai": {"cash": "varsovi"}}).get_json()["verdict"] == "juste"
    assert client.post("/serie5/essai/402", json={"essai": {"aide": 2}}).get_json()["options"]
    assert client.post("/serie5/essai/402", json={"essai": {"choix": "Algérie"}}).get_json()["points"] == 25
    assert client.post("/serie5/essai/408", json={"essai": {"cash": "Saturne"}}).get_json()["verdict"] == "faux"
    # Recharger la page ne permet pas de retenter : la question 408 reste ratée
    page = client.get(f"/serie5/{joueur}").get_data(as_text=True)
    assert '"fini": true' in page
    assert client.post("/serie5/essai/408", json={"essai": {"cash": "Jupiter"}}).status_code == 400
    # Le formulaire envoyé par le navigateur est ignoré : seul l'état du serveur compte
    client.post(f"/serie5/{joueur}", data={"rep_403": json.dumps({"mode": "cash", "essais": ["Indien"]})})
    resultat = client.get("/resultat_serie5").get_data(as_text=True)
    assert 'class="gros">125 pts' in resultat
    assert client.post("/serie5/essai/403", json={"essai": {"cash": "Indien"}}).status_code == 400


def test_toutes_les_questions_ont_une_solution_acceptee():
    for n in SERIES_CASH:
        for q in appli.SERIES[n]["questions"]:
            if q["type"] == "liste":
                for noms in q["elements"]:
                    assert all(comparer(nom, noms[0]) == "juste" or nom in noms for nom in noms)
            else:
                assert juger(q, str(q["reponse"])) == "juste", q["id"]


def test_pas_de_reponse_a_tiroirs():
    assert comparer("Saturne ou Jupiter", "Jupiter") == "faux"
