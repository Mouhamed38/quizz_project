"""Tests de la grande série (série 10) : toutes les questions des séries 5 à 8 mélangées, sans les thèmes trop pointus."""
import app as appli


def test_contenu_de_la_grande_serie():
    questions = appli.SERIES[10]["questions"]
    themes = {q["theme"] for q in questions}
    assert not themes & {"L'Attaque des Titans", "UFC", "One Piece"}
    ids = [q["id"] - appli.GRANDE_SERIE_DECALAGE for q in questions]
    assert not set(ids) & appli.GRANDE_SERIE_RETIREES
    assert {401, 501, 602, 701, 720}.issubset(ids)
    # Les thèmes alternent : jamais trois questions de la même série d'origine à la suite
    origines = [i // 100 for i in ids]
    assert all(len(set(origines[k:k + 3])) > 1 for k in range(len(origines) - 2))


def test_jouable_apres_les_series_separees(client, nouveau_joueur):
    joueur = nouveau_joueur()
    assert f"/serie10/{joueur}" in client.get(f"/choix/{joueur}").get_data(as_text=True)
    client.get(f"/serie5/{joueur}")
    assert client.post("/serie5/essai/401", json={"essai": {"cash": "Varsovie"}}).get_json()["verdict"] == "juste"
    client.post(f"/serie5/{joueur}", data={})
    page = client.get(f"/serie10/{joueur}").get_data(as_text=True)
    assert "Varsovie" not in page
    assert client.post("/serie10/essai/1401", json={"essai": {"cash": "varsovi"}}).get_json()["verdict"] == "juste"
    client.post(f"/serie10/{joueur}", data={})
    resultat = client.get("/resultat_serie10").get_data(as_text=True)
    assert 'class="gros">100 pts' in resultat
    assert f"/choix/{joueur}" in resultat  # à la fin, on revient au choix des séries


def test_le_formulaire_mene_a_la_page_de_choix(client):
    # Aucune série ne démarre toute seule : le joueur choisit sur la page de choix
    from conftest import PROFIL
    reponse = client.post("/form", data={**PROFIL, "interests[]": ["Histoire"]})
    assert "/choix/" in reponse.headers["Location"]
    joueur = int(reponse.headers["Location"].rsplit("/", 1)[1])
    page = client.get(f"/choix/{joueur}").get_data(as_text=True)
    assert page.index(f"/serie10/{joueur}") < page.index(f"/serie5/{joueur}")  # la grande série est en tête


def test_vocabulaire_en_carre_d_office(client, nouveau_joueur):
    joueur = nouveau_joueur()
    q = appli.SERIES[10]["par_id"][1503]
    pub = appli.SERIES[10]["publique"](q)
    assert pub["carre_direct"] and len(pub["options"]) == 4 and "pléthore" in pub["texte"]
    assert pub["options"] == appli.SERIES[10]["publique"](q)["options"]  # toujours le même ordre
    client.get(f"/serie10/{joueur}")
    assert client.post("/serie10/essai/1503", json={"essai": {"cash": "surabondance"}}).status_code == 400
    assert client.post("/serie10/essai/1503", json={"essai": {"aide": 2}}).status_code == 400
    rep = client.post("/serie10/essai/1503", json={"essai": {"choix": q["reponse"]}}).get_json()
    assert rep["verdict"] == "juste" and rep["points"] == 50
    assert client.post("/serie10/essai/1602", json={"essai": {"choix": "n'importe quoi"}}).status_code == 400
    rep = client.post("/serie10/essai/1511", json={"essai": {"choix": appli.SERIES[10]["par_id"][1511]["pieges"][0]}}).get_json()
    assert rep["verdict"] == "faux" and rep["points"] == 0


def test_penalty_a_un_metre_pres():
    from serie_cash import juger
    q = appli.SERIES[10]["par_id"][1603]
    assert juger(q, "12") == "juste" and juger(q, "10") == "juste" and juger(q, "16") == "faux"


def test_les_emojis_ne_donnent_pas_la_reponse():
    par_id = appli.SERIES[10]["par_id"]
    assert "emoji" not in par_id[1502] and "emoji" not in par_id[1514] and par_id[1602]["emoji"] != "🎩"


def test_bouton_menu_dans_chaque_serie(client, nouveau_joueur):
    joueur = nouveau_joueur()
    for url in [f"/quizz/{joueur}"] + [f"/serie{n}/{joueur}" for n in appli.SERIES]:
        page = client.get(url).get_data(as_text=True)
        assert f'class="retour-menu" href="/choix/{joueur}"' in page, url
