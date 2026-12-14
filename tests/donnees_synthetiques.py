"""Fausse base de joueurs pour tester la prédiction sans données réelles.

Le niveau de chaque joueur dépend de son profil selon des coefficients connus, et chaque
question a une difficulté connue : on peut donc vérifier que train_model.py retrouve
quelque chose de sensé. Une partie des joueurs est écrite dans l'ancien format (table
reponses), avec les mêmes défauts que l'ancien quiz sur Q18 et Q19.
"""
import random

import sqlalchemy as sa

from prediction import INTERETS, ORDINAUX, encoder_profil, sigmoide

# Influence « vraie » de chaque variable sur le niveau (échelle logit)
VRAIS_COEFS = {"auto_evaluation": 0.12, "livres_lus": 0.35, "actualite": 0.25,
               "diplome": 0.2, "reseaux": -0.25, "pays": 0.15}
CHAMPS_TEXTE = ["age", "nationalite", "name", "livres_lus", "actualite", "type_etudes", "interests",
                "pays", "telerealite", "diplome", "etude", "reseaux", "cinema", "auto_evaluation"]


def profil_aleatoire(rng):
    profil = {champ: rng.choice(niveaux) for champ, niveaux in ORDINAUX.items()}
    profil.update({champ: rng.choice(["oui", "non"]) for champ in ("nationalite", "telerealite", "etude")})
    profil["type_etudes"] = rng.choice(["Scientifique", "Littéraire"])
    profil["interests"] = ",".join(rng.sample(INTERETS, rng.randint(0, 2)))
    profil["age"] = str(rng.randint(15, 70))
    profil["auto_evaluation"] = str(rng.randint(0, 20))
    profil["name"] = "Synthétique"
    return profil


def niveau(profil, rng):
    x = encoder_profil(profil)
    return sum(coef * x[nom] for nom, coef in VRAIS_COEFS.items()) - 2.4 + rng.gauss(0, 0.4)


def creer_base(url, n_nouveaux=250, n_anciens=100, graine=0):
    """Crée les tables users, reponses_questions et reponses, remplies de joueurs simulés.

    Renvoie les vraies difficultés des questions et la proportion de bonnes réponses à Q18
    chez les joueurs de l'ancien format (pour vérifier la correction).
    """
    rng = random.Random(graine)
    difficultes = {qid: rng.uniform(-1.5, 1.5) for qid in range(1, 21)}
    engine = sa.create_engine(url)
    colonnes_users = ", ".join(f"{c} VARCHAR(200)" for c in CHAMPS_TEXTE)
    colonnes_anciennes = ", ".join(f"question{i} VARCHAR(255)" for i in range(1, 21))
    with engine.begin() as con:
        con.execute(sa.text(f"CREATE TABLE users (id INTEGER PRIMARY KEY, {colonnes_users})"))
        con.execute(sa.text("CREATE TABLE reponses_questions (id INTEGER PRIMARY KEY, user_id INTEGER, "
                            "question_id INTEGER, choix VARCHAR(255), correct BOOLEAN, temps_ms INTEGER)"))
        con.execute(sa.text(f"CREATE TABLE reponses (id INTEGER PRIMARY KEY, {colonnes_anciennes}, score VARCHAR(255))"))
        q18_anciens = []
        for user_id in range(1, n_nouveaux + n_anciens + 1):
            profil = profil_aleatoire(rng)
            con.execute(sa.text(f"INSERT INTO users (id, {', '.join(CHAMPS_TEXTE)}) "
                                f"VALUES (:id, {', '.join(':' + c for c in CHAMPS_TEXTE)})"),
                        {"id": user_id, **profil})
            theta = niveau(profil, rng)
            justes = {qid: rng.random() < sigmoide(theta - b) for qid, b in difficultes.items()}
            if user_id <= n_nouveaux:
                con.execute(sa.text("INSERT INTO reponses_questions (user_id, question_id, correct) "
                                    "VALUES (:u, :q, :c)"),
                            [{"u": user_id, "q": qid, "c": juste} for qid, juste in justes.items()])
            else:
                valeurs = {}
                for qid, juste in justes.items():
                    if qid == 18:  # ancien quiz : McCartney (la bonne réponse) était noté « incorrect »
                        valeurs[qid] = "incorrect" if juste else rng.choice(["correct", "incorect"])
                        q18_anciens.append(juste)
                    elif qid == 19:  # « 15 ans » était noté correct, alors que la bonne réponse (16) manquait
                        valeurs[qid] = rng.choice(["correct", "incorrect", "incorect"])
                    else:
                        valeurs[qid] = "correct" if juste else rng.choice(["incorrect", "incorect"])
                score = sum(v == "correct" for v in valeurs.values())
                con.execute(sa.text(f"INSERT INTO reponses VALUES (:id, {', '.join(f':q{i}' for i in range(1, 21))}, :s)"),
                            {"id": user_id, **{f"q{i}": valeurs[i] for i in range(1, 21)}, "s": str(score)})
    return difficultes, (sum(q18_anciens) / len(q18_anciens) if q18_anciens else None)
