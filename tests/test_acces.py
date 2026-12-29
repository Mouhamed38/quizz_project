"""Tests de l'accueil, de l'accès aux parties et de l'effacement des données."""
import app as appli


def test_accueil_mene_d_abord_au_defi(client):
    page = client.get("/").get_data(as_text=True)
    assert page.index('href="/jour"') < page.index('href="/quiz"') and 'href="/form"' not in page
    assert 'content="http://localhost/partage.png"' in page
    assert 'content="http://localhost/partage.png"' in client.get("/jour").get_data(as_text=True)
    assert client.get("/partage.png").status_code == client.get("/favicon.svg").status_code == client.get("/sante").status_code == 200


def test_la_partie_d_un_autre_est_fermee(client, nouveau_joueur):
    joueur, intrus = nouveau_joueur(), appli.app.test_client()
    for url in (f"/choix/{joueur}", f"/quizz/{joueur}", f"/serie2/{joueur}"):
        assert client.get(url).status_code == 200, url
        assert intrus.get(url).headers["Location"] == "/form", url
    assert intrus.post(f"/quizz/{joueur}", data={}).headers["Location"] == "/form"
    with appli.app.app_context():
        assert appli.score_enregistre(joueur) is None


def test_plus_de_quiz_retrouve_le_joueur(client, nouveau_joueur):
    assert client.get("/quiz").headers["Location"] == "/form"
    joueur = nouveau_joueur()
    assert client.get("/quiz").headers["Location"] == f"/choix/{joueur}"


def test_effacer_mes_donnees(client, nouveau_joueur, bonnes_reponses):
    joueur, autre = nouveau_joueur(), appli.app.test_client()
    client.post(f"/quizz/{joueur}", data=bonnes_reponses)
    assert autre.post("/donnees/effacer").get_json() == {"effaces": 0}
    assert client.post("/donnees/effacer").get_json() == {"effaces": 1}
    with appli.app.app_context():
        assert appli.db.session.get(appli.User, joueur) is None and appli.score_enregistre(joueur) is None
    assert client.get("/quiz").headers["Location"] == "/form"
