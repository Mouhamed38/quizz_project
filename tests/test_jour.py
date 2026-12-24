"""Tests du défi du jour : la page, ses fichiers et la banque de questions."""
import json
import os

import pytest

import cartes
import serie_cash
import serie3

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(RACINE, "static", "jour-questions.json"), encoding="utf-8") as f:
    BANQUE = json.load(f)
CASH = ["cinema", "geo", "sciences", "histoire", "mots", "sport", "arts", "quisuisje"]


def test_page_et_fichiers(client):
    assert 'href="/jour"' in client.get("/").get_data(as_text=True)
    assert "Défi du jour" in client.get("/jour").get_data(as_text=True)
    for fichier in ("jeux.js", "jour-questions.json", "jour-cartes.json", "jour-mots.txt"):
        assert client.get("/" + fichier).status_code == 200, fichier
    assert client.get("/app.py").status_code == 404


def test_ids_uniques():
    ids = [q["id"] for questions in BANQUE.values() for q in questions]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("rubrique", CASH)
def test_questions_ecrites(rubrique, tmp_path):
    # Mêmes contrôles que les séries Cash : 3 pièges différents, aucun accepté comme bonne réponse
    chemin = tmp_path / "questions.json"
    chemin.write_text(json.dumps(BANQUE[rubrique]), encoding="utf-8")
    serie_cash.charger_questions_cash(str(chemin))


def test_curseurs():
    for q in BANQUE["estimation"]:
        assert q["min"] < q["reponse"] < q["max"] and q["tolerance"] > 0 and q["pas"] > 0, q["texte"]


def test_cartes_a_jour():
    dessins, pays = cartes.charger_cartes(os.path.join(RACINE, "donnees"))
    with open(os.path.join(RACINE, "static", "jour-cartes.json"), encoding="utf-8") as f:
        assert json.load(f) == json.loads(cartes.exporter_pour_le_navigateur(dessins, pays)), "relance python cartes.py"
    assert all(q["cible"]["pays"] in pays for q in BANQUE["monde"])
    for q in BANQUE["france"]:
        c = q["cible"]
        x, y = dessins["france"].projeter(c["lon"], c["lat"])
        assert 0 < x < dessins["france"].largeur and 0 < y < dessins["france"].hauteur, c["nom"]


def test_mots_du_motus():
    assert all(5 <= len(q["reponse"]) <= 7 and q["reponse"] in serie3.DICTIONNAIRE for q in BANQUE["motus"])
