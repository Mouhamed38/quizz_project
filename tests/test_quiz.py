"""Tests du parcours de jeu : correction côté serveur, anti-triche, robustesse, page de résultat."""
import json
import re

import pytest

import app as appli
from app import QUESTIONS, Prediction, ReponseQuestion, db
from prediction import ModeleScore, sigmoide


def lignes(user_id):
    with appli.app.app_context():
        return db.session.execute(db.select(ReponseQuestion).filter_by(user_id=user_id)
                                  .order_by(ReponseQuestion.question_id)).scalars().all()


def prediction_de(user_id):
    with appli.app.app_context():
        return db.session.execute(db.select(Prediction).filter_by(user_id=user_id)).scalar_one_or_none()


def score_affiche(client):
    page = client.get("/submit_quizz").get_data(as_text=True)
    return int(re.search(r"obtenu <strong>(\d+)</strong>", page).group(1))


def test_la_page_du_quiz_ne_donne_ni_les_reponses_ni_les_fichiers(client, nouveau_joueur):
    page = client.get(f"/quizz/{nouveau_joueur()}").get_data(as_text=True)
    assert page.count('class="question"') == len(QUESTIONS)
    assert "data-value" not in page and "static/image" not in page and "static/audio" not in page
    for q in QUESTIONS:
        if "media" in q:
            assert q["media"].split("/")[-1] not in page


def test_l_ancienne_triche_donne_zero(client, nouveau_joueur):
    joueur = nouveau_joueur()
    client.post(f"/quizz/{joueur}", data={f"question{i}": "correct" for i in range(1, 21)})
    assert score_affiche(client) == 0


def test_partie_parfaite_avec_les_temps_de_reponse(client, nouveau_joueur, bonnes_reponses):
    joueur = nouveau_joueur()
    temps = {f"temps_{q['id']}": str(1000 + q["id"]) for q in QUESTIONS}
    client.post(f"/quizz/{joueur}", data={**bonnes_reponses, **temps})
    assert score_affiche(client) == len(QUESTIONS)
    enregistrees = lignes(joueur)
    assert len(enregistrees) == len(QUESTIONS)
    assert all(l.correct and l.choix == appli.QUESTIONS_PAR_ID[l.question_id]["reponse"] for l in enregistrees)
    assert [l.temps_ms for l in enregistrees] == [1000 + l.question_id for l in enregistrees]


def test_les_valeurs_trafiquees_comptent_comme_sans_reponse(client, nouveau_joueur):
    joueur = nouveau_joueur()
    a, b, c, d = [q["id"] for q in QUESTIONS[:4]]
    client.post(f"/quizz/{joueur}", data={f"choix_{a}": "99", f"choix_{b}": "-1", f"choix_{c}": "abc", f"temps_{a}": "abc",
                                          f"temps_{b}": "-5", f"temps_{c}": "99999999", f"temps_{d}": "1234"})
    par_question = {l.question_id: l for l in lignes(joueur)}
    assert all(par_question[q].choix is None and not par_question[q].correct for q in (a, b, c))
    assert [par_question[q].temps_ms for q in (a, b, c, d)] == [None, None, None, 1234]


def test_une_double_soumission_garde_le_premier_envoi(client, nouveau_joueur, bonnes_reponses):
    joueur = nouveau_joueur()
    client.post(f"/quizz/{joueur}", data=dict(list(bonnes_reponses.items())[:7]))
    reponse = client.post(f"/quizz/{joueur}", data=bonnes_reponses)
    assert reponse.status_code == 302
    assert score_affiche(client) == 7
    assert len(lignes(joueur)) == len(QUESTIONS)
    assert client.get(f"/quizz/{joueur}").status_code == 302  # quiz déjà joué : renvoi vers le résultat


def test_deux_envois_simultanes(client, nouveau_joueur, bonnes_reponses, monkeypatch):
    joueur = nouveau_joueur()
    client.post(f"/quizz/{joueur}", data=dict(list(bonnes_reponses.items())[:5]))
    vrai_score_enregistre = appli.score_enregistre
    appels = []

    def pas_encore_vu(user_id):  # le 2e envoi passe la vérification avant que le 1er soit visible
        appels.append(user_id)
        return None if len(appels) == 1 else vrai_score_enregistre(user_id)

    monkeypatch.setattr(appli, "score_enregistre", pas_encore_vu)
    reponse = client.post(f"/quizz/{joueur}", data=bonnes_reponses)
    assert reponse.status_code == 302
    assert score_affiche(client) == 5
    assert len(lignes(joueur)) == len(QUESTIONS)


def test_les_medias_ne_revelent_pas_le_nom_du_fichier(client):
    avec_media = next(q for q in QUESTIONS if "media" in q)
    sans_media = next(q for q in QUESTIONS if "media" not in q)
    reponse = client.get(f"/media/{avec_media['id']}")
    assert reponse.status_code == 200
    nom = avec_media["media"].split("/")[-1].rsplit(".", 1)[0]
    assert nom not in reponse.headers.get("Content-Disposition", "")
    assert client.get(f"/media/{sans_media['id']}").status_code == 404
    assert client.get("/media/99999").status_code == 404


def test_pages_ouvertes_sans_contexte(client):
    assert client.get("/submit_quizz").status_code == 302  # pas de partie en cours : retour à l'accueil
    assert client.get("/quizz/99999").status_code == 404


def test_la_page_de_resultat_donne_la_correction(client, nouveau_joueur, bonnes_reponses):
    joueur = nouveau_joueur()
    client.post(f"/quizz/{joueur}", data=dict(list(bonnes_reponses.items())[:-1]))  # tout juste sauf la dernière
    page = client.get("/submit_quizz").get_data(as_text=True)
    assert "La correction" in page
    assert page.count("✅") == len(QUESTIONS) - 1 and page.count("❌") == 1
    assert QUESTIONS[-1]["reponse"] in page


def test_sans_modele_la_prediction_est_la_moyenne_des_joueurs(client, nouveau_joueur, bonnes_reponses, monkeypatch):
    monkeypatch.setattr(appli, "MODELE", None)
    client.post(f"/quizz/{nouveau_joueur()}", data=bonnes_reponses)  # au moins une partie en base
    joueur = nouveau_joueur()
    with appli.app.app_context():
        attendu = appli.taux_de_reussite() * len(QUESTIONS)
    prediction = prediction_de(joueur)
    assert prediction.source == "moyenne"
    assert abs(prediction.score_predit - attendu) < 1e-9


def test_avec_un_modele_la_prediction_est_enregistree_puis_revelee(client, nouveau_joueur, bonnes_reponses, monkeypatch):
    modele = ModeleScore({"version": "test", "constante": 0.0, "effets_questions": {},
                          "variables": {"auto_evaluation": {"moyenne": 10.0, "ecart": 5.0, "coef": 1.0}}})
    monkeypatch.setattr(appli, "MODELE", modele)
    joueur = nouveau_joueur(auto_evaluation="15")  # niveau = (15 - 10) / 5 = 1
    attendu = len(QUESTIONS) * sigmoide(1.0)
    prediction = prediction_de(joueur)
    assert prediction.source == "modele" and prediction.version_modele == "test"
    assert abs(prediction.score_predit - attendu) < 1e-9
    client.post(f"/quizz/{joueur}", data=bonnes_reponses)
    page = client.get("/submit_quizz").get_data(as_text=True)
    assert f"notre modèle avait prédit <strong>{round(attendu)}/{len(QUESTIONS)}</strong>" in page
    assert "Égalité parfaite avec le modèle" in page  # prédit 15, auto-évaluation 15, score 20


def test_questions_json_invalide(tmp_path):
    cas = [
        ([{"id": 1, "type": "texte", "texte": "A", "options": ["x", "y"], "reponse": "x"}] * 2, "déjà utilisé"),
        ([{"id": 1, "type": "video", "texte": "A", "options": ["x", "y"], "reponse": "x"}], "type inconnu"),
        ([{"id": 1, "type": "image", "media": "image/absente.jpg", "texte": "A", "options": ["x", "y"],
           "reponse": "x"}], "introuvable"),
        ([{"id": 1, "type": "texte", "texte": "A", "options": ["x", "y"], "reponse": "z"}], "l'une des options"),
    ]
    for questions, message in cas:
        chemin = tmp_path / "questions.json"
        chemin.write_text(json.dumps(questions), encoding="utf-8")
        with pytest.raises(ValueError, match=message):
            appli.charger_questions(str(chemin))
