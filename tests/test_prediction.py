"""Tests de la prédiction : encodage du profil, calcul du modèle, entraînement sur des joueurs synthétiques."""
import json
import os
import subprocess
import sys

import pytest

from prediction import CHAMPS_PROFIL, ModeleScore, charger_modele, encoder_profil, sigmoide


def test_encodage_du_profil():
    x = encoder_profil({"age": "27", "auto_evaluation": "25", "livres_lus": "+60", "actualite": "quotidien",
                        "diplome": "valeur inconnue", "nationalite": "non", "interests": "Histoire,mangas"})
    assert x["age"] == 27 and x["auto_evaluation"] is None  # 25 sort de l'échelle 0-20
    assert x["livres_lus"] == 3 and x["actualite"] == 3 and x["diplome"] is None
    assert x["nationalite"] == 0 and x["telerealite"] is None
    assert x["interet_Histoire"] == 1 and x["interet_mangas"] == 1 and x["interet_cuisine"] == 0


def test_calcul_d_un_modele_a_la_main():
    modele = ModeleScore({"version": "test", "constante": -0.5,
                          "variables": {"livres_lus": {"moyenne": 1.5, "ecart": 1.0, "coef": 0.4}},
                          "effets_questions": {"1": 1.0, "2": -1.0}})
    probas = modele.probabilites({"livres_lus": "+60"}, [1, 2, 3])  # niveau = -0.5 + 0.4 × (3 - 1.5) = 0.1
    assert probas[1] == pytest.approx(sigmoide(1.1))
    assert probas[2] == pytest.approx(sigmoide(-0.9))
    assert probas[3] == pytest.approx(sigmoide(0.1))  # question inconnue du modèle : difficulté moyenne
    assert modele.predire_score({}, [1, 2]) == pytest.approx(sigmoide(0.5) + sigmoide(-1.5))  # profil vide = moyenne


@pytest.fixture
def base_synthetique(tmp_path):
    pytest.importorskip("sklearn")
    from donnees_synthetiques import creer_base
    url = "sqlite:///" + str(tmp_path / "synthetique.db")
    _, taux_q18 = creer_base(url, n_nouveaux=250, n_anciens=100)
    return url, taux_q18


def test_l_ancien_format_est_corrige(base_synthetique):
    import sqlalchemy as sa
    import train_model
    url, taux_q18 = base_synthetique
    reponses = train_model.lire_reponses(sa.create_engine(url))
    anciens = reponses[reponses["user_id"] > 250]
    assert not (anciens["question_id"] == 19).any()  # Q19 n'avait aucune bonne réponse : écartée
    assert anciens[anciens["question_id"] == 18]["correct"].mean() == pytest.approx(taux_q18)  # Q18 remise à l'endroit


def test_le_modele_bat_les_references_et_s_exporte_a_l_identique(base_synthetique):
    import numpy as np
    import sqlalchemy as sa
    import train_model
    url, _ = base_synthetique
    engine = sa.create_engine(url)
    modele, rapport = train_model.entrainer(engine)
    assert rapport["erreur_modele"] < 0.8 * rapport["erreur_difficulte"]
    assert rapport["erreur_modele"] < rapport["erreur_auto_evaluation"]

    # La version exportée (pur Python) donne les mêmes probabilités que scikit-learn
    reponses = train_model.lire_reponses(engine)
    question_ids = sorted(reponses["question_id"].unique())
    profils = train_model.lire_profils(engine, reponses["user_id"].unique())
    clf, std = train_model.ajuster(reponses, profils, question_ids, rapport["C"])
    exporte = ModeleScore(train_model.exporter(clf, std, question_ids, {"joueurs": 0}))
    echantillon = reponses.sample(100, random_state=0)
    attendu = clf.predict_proba(train_model.matrice(echantillon, std.transformer(profils), question_ids))[:, 1]
    users = train_model.lire_sql(engine, "select * from users").set_index("id")
    obtenu = [exporte.probabilites({c: users.loc[u, c] for c in CHAMPS_PROFIL}, [q])[q]
              for u, q in zip(echantillon["user_id"], echantillon["question_id"])]
    assert np.max(np.abs(attendu - np.array(obtenu))) < 1e-9


def test_la_commande_d_entrainement_ecrit_un_modele_lisible(base_synthetique, tmp_path):
    url, _ = base_synthetique
    sortie = tmp_path / "modele.json"
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    resultat = subprocess.run([sys.executable, "train_model.py", "--sortie", str(sortie)],
                              env={**os.environ, "DATABASE_URL": url, "PYTHONIOENCODING": "utf-8"},
                              cwd=racine, capture_output=True, text=True, encoding="utf-8")
    assert resultat.returncode == 0, resultat.stderr
    assert "erreur moyenne sur le score" in resultat.stdout
    modele = charger_modele(str(sortie))
    assert modele.infos["joueurs"] == 350
    assert 0 < modele.predire_score({"auto_evaluation": "18"}, list(range(1, 21))) < 20
    assert json.loads(sortie.read_text(encoding="utf-8"))["version"].endswith("(350 joueurs)")


def test_l_entrainement_refuse_trop_peu_de_joueurs(tmp_path):
    pytest.importorskip("sklearn")
    import sqlalchemy as sa
    import train_model
    from donnees_synthetiques import creer_base
    url = "sqlite:///" + str(tmp_path / "petite.db")
    creer_base(url, n_nouveaux=10, n_anciens=0)
    with pytest.raises(ValueError, match="pas assez de joueurs"):
        train_model.entrainer(sa.create_engine(url), min_joueurs=20)
