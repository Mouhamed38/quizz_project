"""Tests du petit GeoGuessr (/geo)."""
import os

import pytest

import app as appli
import geoguessr

MONDE = appli.CARTES["monde"]


def clic(q, dlon=0.0):
    x, y = MONDE.projeter(q["lon"] + dlon, q["lat"])
    return {"x": x, "y": y}


def test_chaque_lieu_a_sa_photo_son_credit_et_son_pays():
    for q in appli.QUESTIONS_GEO:
        assert os.path.isfile(os.path.join(appli.app.root_path, "donnees", "geo", f"{q['id']}.jpg"))
        assert q["code"] in appli.PAYS
        assert q["credit"]["auteur"] and q["credit"]["licence"].startswith("CC BY")
        assert geoguessr.corriger(q, clic(q), MONDE, appli.PAYS)["points"] == 100


def test_plus_loin_moins_de_points_et_bon_pays_recompense():
    paris, new_york = appli.GEO_PAR_ID[901], appli.GEO_PAR_ID[934]
    points = [geoguessr.corriger(paris, clic(paris, d), MONDE, appli.PAYS)["points"] for d in (0, 8, 20, 60)]
    assert points == sorted(points, reverse=True) and len(set(points)) == 4
    assert geoguessr.corriger(new_york, clic(new_york, -45), MONDE, appli.PAYS)["points"] == 50


@pytest.mark.parametrize("corps", [None, [], {}, {"clic": "x"}, {"clic": {"x": 5, "y": -1e9}}, {"clic": {"x": None, "y": 1}}])
def test_clic_absent_ou_trafique(client, corps):
    r = client.post("/geo/corriger/901", json=corps)
    assert r.status_code == 200 and r.json["points"] == 0


def test_partie_sans_reponse_ni_repetition(client):
    lieux = client.get("/geo/partie?n=5").json["lieux"]
    assert len({l["id"] for l in lieux}) == 5 and all(set(l) == {"id", "photo"} for l in lieux)
    assert client.get(lieux[0]["photo"]).status_code == 200
    vus = [q["id"] for q in appli.QUESTIONS_GEO[:30]]
    suite = client.get("/geo/partie?n=5&vus=" + ",".join(map(str, vus))).json["lieux"]
    assert not {l["id"] for l in suite} & set(vus)


def test_page_accessible_depuis_l_accueil(client):
    assert 'href="/geo"' in client.get("/").get_data(as_text=True)
    assert client.get("/geo").status_code == 200
    assert client.get("/geo/photo/1").status_code == 404
