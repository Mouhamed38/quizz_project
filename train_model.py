"""Entraîne le modèle qui prédit le score d'un joueur à partir de son profil.

    python train_model.py                     # lit DATABASE_URL (fichier .env), écrit modele.json
    python train_model.py --min-joueurs 50    # exige plus de joueurs avant d'écrire un modèle

Le modèle apprend sur toutes les réponses déjà enregistrées :
- la table reponses_questions (une ligne par joueur et par question) ;
- l'ancienne table reponses (une colonne par question), corrigée : dans l'ancien quiz,
  la bonne réponse de Q18 (McCartney) était enregistrée « incorrect » et Lennon « correct »,
  et Q19 ne proposait aucune bonne réponse, donc on l'écarte.

Le script compare le modèle, en validation croisée par joueur, à trois références :
la moyenne des joueurs, la difficulté des questions seule, et l'auto-évaluation.
Il faut les dépendances d'entraînement : pip install -r requirements-dev.txt
"""
import argparse
import json
import os
import sys
from datetime import date

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sqlalchemy import create_engine, inspect, text

from prediction import CHAMPS_PROFIL, NOMS_VARIABLES, encoder_profil

# Valeurs de régularisation testées (petit C = coefficients plus prudents)
GRILLE_C = [0.03, 0.1, 0.3, 1.0, 3.0]


def lire_sql(engine, requete):
    """Résultat d'une requête SQL sous forme de DataFrame (sans dépendre de pd.read_sql)."""
    with engine.connect() as connexion:
        resultat = connexion.execute(text(requete))
        return pd.DataFrame(resultat.fetchall(), columns=list(resultat.keys()))


def lire_reponses(engine):
    """Toutes les réponses connues au format long : user_id, question_id, correct (0 ou 1)."""
    tables = set(inspect(engine).get_table_names())
    morceaux = []
    if "reponses_questions" in tables:
        nouveau = lire_sql(engine, "select user_id, question_id, correct from reponses_questions")
        nouveau["correct"] = nouveau["correct"].astype(int)
        morceaux.append(nouveau)
    if "reponses" in tables:
        ancien = lire_sql(engine, "select * from reponses")
        colonnes = [f"question{i}" for i in range(1, 21) if f"question{i}" in ancien.columns]
        long = ancien.melt(id_vars="id", value_vars=colonnes, var_name="question", value_name="valeur")
        long = long.dropna(subset=["valeur"])
        long["valeur"] = long["valeur"].astype(str).str.strip()
        long = long[long["valeur"] != ""]
        long["question_id"] = long["question"].str.replace("question", "", regex=False).astype(int)
        long = long[long["question_id"] != 19]  # aucune bonne réponse n'était proposée
        bonne_valeur = np.where(long["question_id"] == 18, "incorrect", "correct")
        long["correct"] = (long["valeur"] == bonne_valeur).astype(int)
        long = long.rename(columns={"id": "user_id"})[["user_id", "question_id", "correct"]]
        if morceaux:  # un joueur présent dans les deux formats : on garde le nouveau
            long = long[~long["user_id"].isin(morceaux[0]["user_id"])]
        morceaux.append(long)
    if not morceaux:
        return pd.DataFrame(columns=["user_id", "question_id", "correct"])
    reponses = pd.concat(morceaux, ignore_index=True)
    return reponses.astype({"user_id": int, "question_id": int, "correct": int})


def lire_profils(engine, user_ids):
    """Profils encodés (une ligne par joueur, une colonne par variable ; NaN si inconnu)."""
    users = lire_sql(engine, "select * from users")
    users = users[users["id"].isin(set(user_ids))]
    lignes = {}
    for _, u in users.iterrows():
        brut = {c: (None if c not in u or pd.isna(u[c]) else u[c]) for c in CHAMPS_PROFIL}
        lignes[int(u["id"])] = encoder_profil(brut)
    profils = pd.DataFrame.from_dict(lignes, orient="index", columns=NOMS_VARIABLES)
    return profils.astype(float)


class Standardiseur:
    """Centre-réduit les variables ; une valeur inconnue devient 0, c'est-à-dire la moyenne."""

    def __init__(self, profils):
        self.moyennes = profils.mean().fillna(0.0)
        ecarts = profils.std(ddof=0).fillna(0.0)
        self.ecarts = ecarts.where(ecarts > 1e-9, 1.0)

    def transformer(self, profils):
        return ((profils - self.moyennes) / self.ecarts).fillna(0.0)


def matrice(reponses, profils_std, question_ids):
    """Une ligne par réponse : profil du joueur, puis une colonne 0/1 par question."""
    x_profil = profils_std.loc[reponses["user_id"]].to_numpy()
    position = {qid: i for i, qid in enumerate(question_ids)}
    x_question = np.zeros((len(reponses), len(question_ids)))
    x_question[np.arange(len(reponses)), reponses["question_id"].map(position).to_numpy()] = 1.0
    return np.hstack([x_profil, x_question])


def ajuster(reponses, profils, question_ids, c):
    std = Standardiseur(profils.loc[reponses["user_id"].unique()])
    modele = LogisticRegression(C=c, max_iter=5000)
    modele.fit(matrice(reponses, std.transformer(profils), question_ids), reponses["correct"].to_numpy())
    return modele, std


def _erreur_score(reponses, probas):
    """Erreur moyenne (en points) entre score prédit et score réel, joueur par joueur."""
    par_joueur = pd.DataFrame({"user_id": reponses["user_id"].to_numpy(), "p": probas,
                               "y": reponses["correct"].to_numpy()}).groupby("user_id").sum()
    return float((par_joueur["p"] - par_joueur["y"]).abs().mean())


def _log_loss(y, p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def valider(reponses, profils, question_ids, n_plis=5):
    """Validation croisée par joueur : aucun joueur n'est à la fois appris et testé."""
    n_plis = min(n_plis, reponses["user_id"].nunique())
    y = reponses["correct"].to_numpy()
    probas = {nom: np.zeros(len(y)) for nom in ["moyenne", "difficulte", "auto_evaluation"]}
    probas.update({c: np.zeros(len(y)) for c in GRILLE_C})
    plis = GroupKFold(n_splits=n_plis).split(y, y, reponses["user_id"].to_numpy())
    for app_idx, test_idx in plis:
        app_rep, test_rep = reponses.iloc[app_idx], reponses.iloc[test_idx]
        taux_moyen = app_rep["correct"].mean()
        probas["moyenne"][test_idx] = taux_moyen
        stats = app_rep.groupby("question_id")["correct"].agg(["sum", "count"])
        taux_question = (stats["sum"] + taux_moyen) / (stats["count"] + 1)  # lissé vers la moyenne
        probas["difficulte"][test_idx] = test_rep["question_id"].map(taux_question).fillna(taux_moyen).to_numpy()
        auto = profils.loc[test_rep["user_id"], "auto_evaluation"].to_numpy() / 20
        probas["auto_evaluation"][test_idx] = np.where(np.isnan(auto), taux_moyen, np.clip(auto, 0.02, 0.98))
        for c in GRILLE_C:
            modele, std = ajuster(app_rep, profils, question_ids, c)
            probas[c][test_idx] = modele.predict_proba(matrice(test_rep, std.transformer(profils), question_ids))[:, 1]
    meilleur_c = min(GRILLE_C, key=lambda c: _log_loss(y, probas[c]))
    return {
        "plis": n_plis,
        "C": meilleur_c,
        "erreur_modele": _erreur_score(reponses, probas[meilleur_c]),
        "erreur_difficulte": _erreur_score(reponses, probas["difficulte"]),
        "erreur_moyenne": _erreur_score(reponses, probas["moyenne"]),
        "erreur_auto_evaluation": _erreur_score(reponses, probas["auto_evaluation"]),
        "log_loss_modele": _log_loss(y, probas[meilleur_c]),
        "log_loss_difficulte": _log_loss(y, probas["difficulte"]),
    }


def exporter(modele, std, question_ids, infos):
    """Modèle au format lu par prediction.ModeleScore (sans numpy ni scikit-learn)."""
    coefs = modele.coef_[0]
    n = len(NOMS_VARIABLES)
    return {
        "version": f"{date.today().isoformat()} ({infos['joueurs']} joueurs)",
        "constante": float(modele.intercept_[0]),
        "variables": {nom: {"moyenne": float(std.moyennes[nom]), "ecart": float(std.ecarts[nom]),
                            "coef": float(coefs[i])} for i, nom in enumerate(NOMS_VARIABLES)},
        "effets_questions": {str(qid): float(coefs[n + i]) for i, qid in enumerate(question_ids)},
        "infos": infos,
    }


def entrainer(engine, min_joueurs=20, n_plis=5):
    """Lit la base, valide, ajuste sur toutes les données et renvoie (modèle exporté, rapport)."""
    reponses = lire_reponses(engine)
    profils = lire_profils(engine, reponses["user_id"].unique())
    reponses = reponses[reponses["user_id"].isin(profils.index)].reset_index(drop=True)
    n_joueurs = reponses["user_id"].nunique()
    if n_joueurs < min_joueurs:
        raise ValueError(f"pas assez de joueurs pour un modèle fiable : {n_joueurs} (minimum {min_joueurs})")
    question_ids = sorted(reponses["question_id"].unique().tolist())
    rapport = valider(reponses, profils, question_ids, n_plis)
    modele, std = ajuster(reponses, profils, question_ids, rapport["C"])
    infos = {"joueurs": n_joueurs, "reponses": len(reponses), "validation": rapport}
    return exporter(modele, std, question_ids, infos), rapport


def main():
    parser = argparse.ArgumentParser(description="Entraîne le modèle de prédiction du score.")
    parser.add_argument("--sortie", default="modele.json", help="fichier du modèle (défaut : modele.json)")
    parser.add_argument("--min-joueurs", type=int, default=20, help="nombre minimum de joueurs (défaut : 20)")
    args = parser.parse_args()

    load_dotenv()
    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.exit("DATABASE_URL manquante : mets l'URL de ta base Supabase dans le fichier .env.")
    try:
        modele, rapport = entrainer(create_engine(url), args.min_joueurs)
    except ValueError as erreur:
        sys.exit(f"Modèle non entraîné : {erreur}.")

    infos = modele["infos"]
    print(f"{infos['reponses']} réponses de {infos['joueurs']} joueurs")
    print(f"Validation croisée par joueur ({rapport['plis']} plis), erreur moyenne sur le score :")
    print(f"  modèle (profil + questions)  {rapport['erreur_modele']:.2f} points")
    print(f"  difficulté des questions     {rapport['erreur_difficulte']:.2f} points")
    print(f"  moyenne des joueurs          {rapport['erreur_moyenne']:.2f} points")
    print(f"  auto-évaluation du joueur    {rapport['erreur_auto_evaluation']:.2f} points")
    if rapport["erreur_modele"] >= rapport["erreur_difficulte"]:
        print("Attention : le profil n'apporte rien de plus que la difficulté des questions pour l'instant.")

    with open(args.sortie, "w", encoding="utf-8") as f:
        json.dump(modele, f, ensure_ascii=False, indent=2)
    print(f"Modèle écrit dans {args.sortie}. Commite-le puis redéploie pour que le site l'utilise.")


if __name__ == "__main__":
    main()
