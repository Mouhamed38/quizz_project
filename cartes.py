"""Les cartes de la série 2 : dessin SVG, conversion clic -> latitude/longitude, distances.

Le navigateur envoie seulement la position du clic dans le dessin (x, y) ; c'est le serveur
qui la reconvertit en coordonnées GPS et qui calcule la distance avec la bonne réponse.
Les contours viennent de donnees/ :
  - france.geojson : France métropolitaine simplifiée (github.com/gregoiredavid/france-geojson)
  - monde.geojson  : pays du monde basse résolution (github.com/johan/world.geo.json, Natural Earth)
"""
import json
import math
import os

RAYON_TERRE_KM = 6371.0


def distance_km(lat1, lon1, lat2, lon2):
    """Distance à vol d'oiseau entre deux points (formule de haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * RAYON_TERRE_KM * math.asin(min(1.0, math.sqrt(a)))


def _polygones(geometrie):
    """Liste de polygones (chacun = liste d'anneaux [[lon, lat], ...]) d'une géométrie GeoJSON."""
    if geometrie["type"] == "Polygon":
        return [geometrie["coordinates"]]
    return geometrie["coordinates"]


def _dans_anneau(lon, lat, anneau):
    # Algorithme du rayon : on compte combien de bords une demi-droite horizontale traverse
    dedans = False
    j = len(anneau) - 1
    for i in range(len(anneau)):
        xi, yi = anneau[i]
        xj, yj = anneau[j]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            dedans = not dedans
        j = i
    return dedans


def point_dans_polygones(lon, lat, polygones):
    # Dans le contour extérieur et hors des trous éventuels
    return any(_dans_anneau(lon, lat, p[0]) and not any(_dans_anneau(lon, lat, trou) for trou in p[1:])
               for p in polygones)


class Carte:
    """Une carte dessinée en SVG avec sa projection (aller : GPS -> dessin, retour : dessin -> GPS)."""

    def __init__(self, nom, projection, lon_min, lon_max, lat_min, lat_max, largeur, marge=10):
        self.nom = nom
        self.projection = projection  # "plate" (France) ou "mercator" (monde)
        self.lon_min, self.lon_max = lon_min, lon_max
        self.lat_min, self.lat_max = lat_min, lat_max
        self.marge = marge
        self.lat0 = math.radians((lat_min + lat_max) / 2)
        x0, y_haut = self._brut(lon_min, lat_max)
        x1, y_bas = self._brut(lon_max, lat_min)
        self.echelle = largeur / (x1 - x0)
        self.x0, self.y_haut = x0, y_haut
        self.largeur = largeur + 2 * marge
        self.hauteur = (y_bas - y_haut) * self.echelle + 2 * marge
        self.chemins = []  # tracés SVG, sans nom de pays : la page ne révèle rien

    def _brut(self, lon, lat):
        if self.projection == "mercator":
            lat = max(-85.0, min(85.0, lat))
            return math.radians(lon), -math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
        return math.radians(lon) * math.cos(self.lat0), -math.radians(lat)

    def projeter(self, lon, lat):
        """GPS -> position dans le dessin."""
        x, y = self._brut(lon, lat)
        return (x - self.x0) * self.echelle + self.marge, (y - self.y_haut) * self.echelle + self.marge

    def inverser(self, x, y):
        """Position dans le dessin -> (lon, lat)."""
        bx = (x - self.marge) / self.echelle + self.x0
        by = (y - self.marge) / self.echelle + self.y_haut
        if self.projection == "mercator":
            return math.degrees(bx), math.degrees(2 * math.atan(math.exp(-by)) - math.pi / 2)
        return math.degrees(bx / math.cos(self.lat0)), math.degrees(-by)

    def chemin(self, polygones):
        """Tracé SVG d'un ensemble de polygones (sert aussi à surligner un pays sur la correction)."""
        morceaux = []
        for polygone in polygones:
            for anneau in polygone:
                # Un contour qui dépasse à gauche de la carte (Russie orientale, Fidji) est décalé d'un tour entier
                decalage = 360 if min(lon for lon, _ in anneau) < self.lon_min else 0
                points = [self.projeter(lon + decalage, lat) for lon, lat in anneau]
                morceaux.append("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in points) + "Z")
        return "".join(morceaux)

    def cadrage(self, points, part_min=0.35):
        """viewBox qui englobe ces points (avec une marge), au moins part_min de la carte, aux proportions de la carte."""
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        ratio = self.hauteur / self.largeur
        l = max(self.largeur * part_min, (max(xs) - min(xs)) * 1.4, (max(ys) - min(ys)) * 1.4 / ratio)
        l = min(l, self.largeur)
        h = l * ratio
        x = min(max(0, cx - l / 2), self.largeur - l)
        y = min(max(0, cy - h / 2), self.hauteur - h)
        return f"{x:.0f} {y:.0f} {l:.0f} {h:.0f}", l

    def ajouter_contours(self, polygones):
        for polygone in polygones:
            self.chemins.append(self.chemin([polygone]))

    def viewbox(self):
        return f"0 0 {self.largeur:.0f} {self.hauteur:.0f}"


def charger_cartes(dossier):
    """Renvoie (cartes, pays) : les cartes dessinables et les contours des pays par code ISO (MNG, LAO…)."""
    with open(os.path.join(dossier, "france.geojson"), encoding="utf-8") as f:
        france_geo = json.load(f)
    with open(os.path.join(dossier, "monde.geojson"), encoding="utf-8") as f:
        monde_geo = json.load(f)

    france = Carte("france", "plate", -5.4, 9.8, 41.2, 51.25, largeur=600)
    france.ajouter_contours(_polygones(france_geo["geometry"]))

    monde = Carte("monde", "mercator", -170, 190, -56, 80, largeur=1000)
    pays = {}
    for feature in monde_geo["features"]:
        polygones = _polygones(feature["geometry"])
        pays[feature["id"]] = polygones
        if feature["id"] == "ATA":
            continue  # l'Antarctique est coupé par la carte
        # Les terres à l'ouest de -170° (Fidji, Russie orientale) sont décalées à droite par chemin()
        monde.ajouter_contours(polygones)
    return {"france": france, "monde": monde}, pays


def distance_au_pays(lon, lat, polygones):
    """0 si le point est dans le pays, sinon la distance (km) jusqu'au point de frontière le plus proche."""
    if point_dans_polygones(lon, lat, polygones):
        return 0.0
    return min(distance_km(lat, lon, plat, plon) for p in polygones for anneau in p for plon, plat in anneau)


def exporter_pour_le_navigateur(cartes, pays):
    """Les cartes telles que le défi du jour les charge (static/jour-cartes.json) : tracés et projection.

    Le défi du jour est une page autonome qui se corrige toute seule : elle a donc besoin des contours par pays.
    """
    export = {}
    for nom, c in cartes.items():
        export[nom] = {"projection": c.projection, "largeur": round(c.largeur), "hauteur": round(c.hauteur), "marge": c.marge,
                       "echelle": c.echelle, "x0": c.x0, "y_haut": c.y_haut, "lat0": c.lat0}
    export["france"]["traces"] = {"FRA": "".join(cartes["france"].chemins)}
    export["monde"]["traces"] = {code: cartes["monde"].chemin(polygones) for code, polygones in pays.items() if code != "ATA"}
    return json.dumps(export, ensure_ascii=False, indent=0) + "\n"


if __name__ == "__main__":  # python cartes.py : à relancer si les contours de donnees/ changent
    ICI = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(ICI, "static", "jour-cartes.json"), "w", encoding="utf-8", newline="\n") as sortie:
        sortie.write(exporter_pour_le_navigateur(*charger_cartes(os.path.join(ICI, "donnees"))))
