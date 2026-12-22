"""Tests de la grande série (série 10) : toutes les questions des séries 5 à 8 mélangées, sans les thèmes trop pointus."""
import app as appli


def test_contenu_de_la_grande_serie():
    questions = appli.SERIES[10]["questions"]
    themes = {q["theme"] for q in questions}
    assert "L'Attaque des Titans" not in themes and "UFC" not in themes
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
    assert 'class="gros">100 pts' in client.get("/resultat_serie10").get_data(as_text=True)
