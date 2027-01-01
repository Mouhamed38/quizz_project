"""Tests de la page « Qui peut faire mieux ? » (les jeux de perception)."""


def test_page_accessible_sans_formulaire(client):
    assert 'href="/defi"' in client.get("/").get_data(as_text=True)
    page = client.get("/defi")
    assert page.status_code == 200 and "Qui peut faire mieux ?" in page.get_data(as_text=True)
