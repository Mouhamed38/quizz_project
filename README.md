# Quiz de l'Axoulou

Un quiz de culture générale en Flask qui essaie de deviner ton score à partir de ton profil.

## Le parcours d'un joueur

1. **Accueil**, puis **formulaire** : âge, lectures, actualité, diplôme, centres d'intérêt, auto-évaluation… Le profil est enregistré dans `users`.
2. **Prédiction** : dès l'envoi du formulaire, l'app prédit le score et l'enregistre dans `predictions`. Le joueur ne la voit qu'à la fin, pour ne pas être influencé.
3. **Quiz** : le navigateur n'envoie que le numéro de l'option choisie et le temps passé par question. C'est le serveur qui corrige, et il enregistre une ligne par question dans `reponses_questions`.
4. **Résultat** : le score, la prédiction face à l'auto-évaluation, puis la correction de chaque question avec le pourcentage de joueurs qui l'ont trouvée.

## Structure

| Fichier | Rôle |
|---|---|
| `app.py` | Le serveur Flask : configuration, tables, pages |
| `prediction.py` | L'encodage du profil et le calcul de la prédiction (bibliothèque standard uniquement) |
| `train_model.py` | L'entraînement du modèle à partir de la base ; écrit `modele.json` |
| `questions.json` | La banque de questions |
| `templates/` | Les pages : `form.html`, `quizz.html`, `result.html` |
| `static/` | Les images et les sons des questions |
| `tests/` | Les tests automatiques (pytest) |
| `requirements.txt` | Les dépendances du site en ligne |
| `requirements-dev.txt` | En plus : les tests et l'entraînement |
| `Procfile`, `.python-version` | Le déploiement (gunicorn, Python 3.13) |
| `.env.example` | Le modèle du fichier `.env` (jamais commité) |

## La base de données

En ligne, c'est Supabase (Postgres) via `DATABASE_URL`. En local, sans `DATABASE_URL`, c'est SQLite (`instance/local.db`).

| Table | Contenu |
|---|---|
| `users` | Le profil saisi dans le formulaire (tout en texte) |
| `reponses_questions` | Une ligne par joueur et par question : option choisie, juste ou faux, temps en ms, date |
| `predictions` | Le score prédit pour chaque joueur, avec sa source (`modele` ou `moyenne`) |
| `reponses` | L'ancien format (une colonne par question), plus alimenté, gardé pour l'historique |

Les tables manquantes sont créées au démarrage (`db.create_all()`), mais une table existante n'est jamais modifiée : pour changer une colonne, il faut une migration.

## Lancer le site en local

```
python -m venv env
env\Scripts\activate
pip install -r requirements-dev.txt
copy .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
```

Colle la clé obtenue après `SECRET_KEY=` dans `.env`, puis lance `python app.py` et ouvre http://127.0.0.1:5000.

## Ajouter une question

Ajoute un bloc dans `questions.json` :

```json
{
  "id": 21,
  "type": "image",
  "media": "image/mon_image.jpg",
  "texte": "Quel est ce monument ?",
  "options": ["Tour Eiffel", "Big Ben", "Colisée", "Taj Mahal"],
  "reponse": "Colisée"
}
```

- `id` : un nouveau numéro. Ne change jamais l'id d'une question existante et n'en réutilise jamais un, sinon les réponses enregistrées pointeraient vers une autre question.
- `type` : `image`, `audio` ou `texte`. `media` est le chemin dans `static/` (absent pour `texte`).
- `reponse` : exactement le texte d'une des options.

Si une question est mal remplie, l'app refuse de démarrer et le message indique laquelle.

## La prédiction

Le modèle est une régression logistique : la probabilité de réussir une question dépend du profil du joueur et de la difficulté de la question. C'est en gros un modèle de Rasch dont le niveau dépend du profil. Le score prédit est la somme des probabilités sur les questions du quiz. Chaque joueur fournit ainsi une observation par question au lieu d'un seul score, ce qui permet d'apprendre avec peu de joueurs.

Tant que `modele.json` n'existe pas, l'app prédit le score moyen des joueurs.

Pour entraîner le modèle sur les vraies données, mets l'URL de la base Supabase dans `.env`, puis :

```
pip install -r requirements-dev.txt
python train_model.py
```

Le script lit toutes les réponses, y compris l'ancienne table `reponses`, corrigée pour Q18 et Q19. Il compare le modèle, en validation croisée par joueur, à la moyenne des joueurs, à la difficulté des questions seule et à l'auto-évaluation. Il écrit ensuite `modele.json` : commite ce fichier et redéploie pour que le site l'utilise. Par défaut, il faut au moins 20 joueurs (option `--min-joueurs`).

Limites à garder en tête :
- Si des questions ont changé pendant la collecte (une image remplacée, par exemple), leurs anciennes réponses mélangent deux versions.
- Les joueurs viennent surtout de ton entourage : le modèle apprend sur ce public-là.

## Les tests

```
python -m pytest
```

Les tests utilisent une base SQLite jetable, jamais Supabase. Pour les lancer sur une base Postgres vide, définis `QUIZZ_TEST_DATABASE_URL`. Le test d'entraînement crée 350 joueurs synthétiques dont on connaît le vrai niveau, et vérifie que le modèle bat les références.

## Le déploiement

L'hébergeur doit définir deux variables d'environnement :
- `SECRET_KEY` : une clé différente de celle de ton `.env` ;
- `DATABASE_URL` : l'URL de la base Supabase.

Il démarre le site avec `web: gunicorn app:app` (`Procfile`) en Python 3.13 (`.python-version`).
