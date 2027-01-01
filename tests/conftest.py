"""Configuration commune des tests : une base SQLite jetable, jamais la base Supabase."""
import os
import sys
import tempfile

import pytest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)

# À régler AVANT d'importer l'app ; le fichier .env local ne remplace pas ces valeurs.
# Par défaut, une base SQLite jetable ; QUIZZ_TEST_DATABASE_URL permet de tester sur une base Postgres vide.
os.environ["SECRET_KEY"] = "cle-de-test"
os.environ["DATABASE_URL"] = (os.environ.get("QUIZZ_TEST_DATABASE_URL")
                              or "sqlite:///" + os.path.join(tempfile.mkdtemp(prefix="quizz_tests_"), "test.db"))

import app as appli  # noqa: E402

PROFIL = {"age": "27", "nationalite": "oui", "name": "Testeur", "livres": "10-30", "actualite": "hebdo",
          "type_etudes": "Scientifique", "pays": "1-3", "telerealite": "non", "diplome": "bac+5",
          "etude": "oui", "reseaux": "1-3h", "cinema": "souvent", "auto_evaluation": "12"}


@pytest.fixture
def client():
    appli.app.config["TESTING"] = True
    return appli.app.test_client()


@pytest.fixture
def nouveau_joueur(client):
    """Remplit le formulaire et renvoie l'id du joueur créé."""
    def creer(**changements):
        reponse = client.post("/form", data={**PROFIL, **changements, "interests[]": ["Histoire", "voyage"]})
        assert reponse.status_code == 302
        return int(reponse.headers["Location"].rsplit("/", 1)[1])
    return creer


@pytest.fixture
def bonnes_reponses():
    """Réponses parfaites : le numéro de la bonne option pour chaque question."""
    return {f"choix_{q['id']}": str(q["options"].index(q["reponse"])) for q in appli.QUESTIONS}
