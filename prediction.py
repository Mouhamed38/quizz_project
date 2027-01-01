"""Prédiction du score d'un joueur à partir de son profil (le formulaire).

Le modèle est une régression logistique entraînée par train_model.py :
    P(bonne réponse) = sigmoïde(constante + profil · coefficients + effet de la question)
C'est en gros un modèle de Rasch dont le niveau du joueur dépend de son profil.
Le score prédit est la somme de ces probabilités sur les questions du quiz.

Ce fichier n'utilise que la bibliothèque standard : l'app en ligne n'a pas besoin
de numpy ni de scikit-learn, seul l'entraînement en a besoin.
"""
import json
import math
import os

# Réponses du formulaire rangées de « peu » à « beaucoup » : elles deviennent 0, 1, 2…
ORDINAUX = {
    "livres_lus": ["0-10", "10-30", "30-60", "+60"],
    "actualite": ["rare", "mensuel", "hebdo", "quotidien"],
    "pays": ["0", "1-3", "4-7", "8+"],
    "diplome": ["aucun", "bac", "bac+2", "bac+3", "bac+5"],
    "reseaux": ["moins_1h", "1-3h", "4-6h", "plus_6h"],
    "cinema": ["rarement", "occasionnel", "souvent", "tres_souvent"],
}

# Questions à deux choix : 1 si la réponse est celle indiquée, 0 sinon
BINAIRES = {
    "nationalite": "oui",  # nationalité française
    "telerealite": "oui",
    "etude": "oui",  # études faites surtout en France
    "type_etudes": "Scientifique",
}

# Centres d'intérêt proposés dans le formulaire (deux au maximum)
INTERETS = ["Histoire", "musique", "lecture", "voyage", "film", "cuisine", "jeux_video", "mangas"]

# Nombres saisis librement, avec des bornes de plausibilité
NUMERIQUES = {"age": (5, 100), "auto_evaluation": (0, 20)}

# Colonnes de la table users utilisées par le modèle
CHAMPS_PROFIL = ["age", "auto_evaluation", "nationalite", "livres_lus", "actualite", "type_etudes",
                 "interests", "pays", "telerealite", "diplome", "etude", "reseaux", "cinema"]


def _nombre(valeur, mini, maxi):
    try:
        n = float(str(valeur).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None
    return n if mini <= n <= maxi else None


def encoder_profil(profil):
    """Transforme les réponses du formulaire (textes) en variables numériques.

    Une réponse absente ou inconnue donne None : au moment de prédire, elle compte
    comme la moyenne des joueurs.
    """
    x = {}
    for champ, (mini, maxi) in NUMERIQUES.items():
        x[champ] = _nombre(profil.get(champ), mini, maxi)
    for champ, niveaux in ORDINAUX.items():
        valeur = profil.get(champ)
        x[champ] = float(niveaux.index(valeur)) if valeur in niveaux else None
    for champ, positif in BINAIRES.items():
        valeur = profil.get(champ)
        x[champ] = None if valeur in (None, "") else float(valeur == positif)
    interets = {i.strip() for i in (profil.get("interests") or "").split(",") if i.strip()}
    for interet in INTERETS:
        x[f"interet_{interet}"] = float(interet in interets)
    return x


# Ordre fixe des variables, partagé par l'entraînement et la prédiction
NOMS_VARIABLES = list(encoder_profil({}))


def sigmoide(z):
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)


class ModeleScore:
    """Modèle exporté par train_model.py dans modele.json."""

    def __init__(self, donnees):
        self.version = donnees["version"]
        self.constante = float(donnees["constante"])
        # Pour chaque variable : moyenne et écart-type d'entraînement (centrage-réduction) et coefficient
        self.variables = donnees["variables"]
        # Effet de chaque question (négatif = plus dure que la moyenne) ; une question inconnue vaut 0
        self.effets_questions = {int(k): float(v) for k, v in donnees["effets_questions"].items()}
        self.infos = donnees.get("infos", {})

    def niveau(self, profil):
        """Niveau du joueur sur l'échelle logit, avant l'effet de la question."""
        x = encoder_profil(profil)
        z = self.constante
        for nom, v in self.variables.items():
            valeur = x.get(nom)
            if valeur is None:
                continue  # inconnue = moyenne, donc contribution nulle après centrage
            z += v["coef"] * (valeur - v["moyenne"]) / v["ecart"]
        return z

    def probabilites(self, profil, question_ids):
        z = self.niveau(profil)
        return {qid: sigmoide(z + self.effets_questions.get(qid, 0.0)) for qid in question_ids}

    def predire_score(self, profil, question_ids):
        return sum(self.probabilites(profil, question_ids).values())


def charger_modele(chemin):
    """Charge modele.json s'il existe, sinon renvoie None (pas encore de modèle entraîné)."""
    if not os.path.exists(chemin):
        return None
    with open(chemin, encoding="utf-8") as f:
        return ModeleScore(json.load(f))


def profil_depuis_user(user):
    """Profil d'un joueur de la table users, au format attendu par encoder_profil."""
    return {champ: getattr(user, champ, None) for champ in CHAMPS_PROFIL}
