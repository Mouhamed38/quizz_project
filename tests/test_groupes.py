"""Tests des groupes d'amis du défi du jour (groupes.py)."""
import secrets

import pytest

import groupes


class Joueur:
    def __init__(self, client, pseudo):
        self.client, self.pseudo, self.cle = client, pseudo, secrets.token_hex(16)

    def appeler(self, chemin, **corps):
        return self.client.post("/api/" + chemin, json={"cle": self.cle, "pseudo": self.pseudo, **corps})

    def jouer(self, points, jour=None):
        return self.appeler("score", jour=jour or groupes.numero_du_jour(), points=[points] * 20, duree=300)

    def groupes(self):
        return self.appeler("mes-groupes", jour=groupes.numero_du_jour()).get_json()["groupes"]


@pytest.fixture
def equipe(client):
    lea, sam = Joueur(client, "Léa"), Joueur(client, "Sam")
    code = lea.appeler("groupes", nom="Les potes").get_json()["code"]
    assert sam.appeler(f"groupes/{code}/rejoindre").status_code == 200
    return lea, sam, code


def test_classement_automatique(client, equipe):
    lea, sam, code = equipe
    assert client.get(f"/api/groupes/{code}").get_json() == {"nom": "Les potes", "joueurs": 2}
    assert sam.jouer(80).status_code == 200
    [g] = lea.groupes()
    assert [(j["rang"], j["nom"], j["jour"], j["moi"]) for j in g["joueurs"]] == [(1, "Sam", 1600, False), ("–", "Léa", None, True)]
    lea.jouer(90)
    assert [j["nom"] for j in lea.groupes()[0]["joueurs"]] == ["Léa", "Sam"]


def test_le_premier_score_du_jour_reste(equipe):
    lea, _, _ = equipe
    lea.jouer(50)
    lea.jouer(100)
    assert next(j for j in lea.groupes()[0]["joueurs"] if j["moi"])["jour"] == 1000


def test_scores_refuses(equipe):
    lea, _, _ = equipe
    jour = groupes.numero_du_jour()
    assert lea.jouer(50, jour=jour + 5).status_code == 400
    for points in ([101] * 20, [-1] * 20, [50] * 19, [True] * 20, ["50"] * 20, "50", None):
        assert lea.appeler("score", jour=jour, points=points).status_code == 400, points


def test_pseudo_deja_pris_et_groupe_inconnu(client, equipe):
    _, _, code = equipe
    assert Joueur(client, "léa").appeler(f"groupes/{code}/rejoindre").status_code == 409
    assert client.get("/api/groupes/XXXXXXXX").status_code == 404
    assert Joueur(client, "Inconnu").jouer(50).status_code == 404  # sans groupe, rien n'est enregistré
    assert client.post("/api/groupes", json={"cle": "abc", "pseudo": "A", "nom": "B"}).status_code == 400
    assert client.post("/api/score", data="pas du json").status_code == 400


def test_quitter_et_effacer(client, equipe):
    lea, sam, code = equipe
    lea.jouer(60)
    assert lea.appeler("effacer").status_code == 200
    assert [j["nom"] for j in sam.groupes()[0]["joueurs"]] == ["Sam"]
    assert lea.jouer(60).status_code == 404
    sam.appeler(f"groupes/{code}/quitter")
    assert sam.groupes() == [] and client.get(f"/api/groupes/{code}").status_code == 404  # groupe vide : supprimé


def test_semaine_du_lundi_au_dimanche(client, equipe, monkeypatch):
    lea, _, _ = equipe
    for jour, points in ((11, 10), (12, 20), (13, 30)):  # dimanche 3, lundi 4 et mardi 5 janvier 2027
        monkeypatch.setattr(groupes, "numero_du_jour", lambda j=jour: j)
        lea.jouer(points)
    moi = next(j for j in lea.groupes()[0]["joueurs"] if j["moi"])
    assert moi["jour"] == 600 and moi["semaine"] == 1000
