# Quiz de l'Axoulou

Un quiz de culture générale en Flask qui essaie de deviner ton score à partir de ton profil.

## Le parcours d'un joueur

1. **Accueil** (`templates/accueil.html`), centré sur le défi du jour. « Plus de quiz » mène au **formulaire** : âge, lectures, actualité, diplôme, centres d'intérêt, auto-évaluation… Le profil est enregistré dans `users`.
2. **Prédiction** : dès l'envoi du formulaire, l'app prédit le score et l'enregistre dans `predictions`. Le joueur ne la voit qu'à la fin, pour ne pas être influencé.
3. **Choix de la série** (`/choix/<id>`) : la série 1 (QCM, ci-dessous), les séries 2, 3 et 4 (interactives, voir plus bas).
4. **Quiz** : le navigateur n'envoie que le numéro de l'option choisie et le temps passé par question. C'est le serveur qui corrige, et il enregistre une ligne par question dans `reponses_questions`.
5. **Résultat** : le score, la prédiction face à l'auto-évaluation, puis la correction de chaque question avec le pourcentage de joueurs qui l'ont trouvée.

## Structure

| Fichier | Rôle |
|---|---|
| `app.py` | Le serveur Flask : configuration, tables, pages |
| `prediction.py` | L'encodage du profil et le calcul de la prédiction (bibliothèque standard uniquement) |
| `train_model.py` | L'entraînement du modèle à partir de la base ; écrit `modele.json` |
| `questions.json` | La banque de questions |
| `templates/` | Les pages : `form.html`, `quizz.html`, `result.html` |
| `groupes.py` | Les groupes d'amis du défi du jour (`/api/...`) |
| `static/` | Le défi du jour, les mini-jeux et les images des questions (libres de droits seulement) |
| `tests/` | Les tests automatiques (pytest) |
| `requirements.txt` | Les dépendances du site en ligne |
| `requirements-dev.txt` | En plus : les tests et l'entraînement |
| `render.yaml`, `Procfile`, `.python-version` | Le déploiement (gunicorn, Python 3.13) |
| `.env.example` | Le modèle du fichier `.env` (jamais commité) |

## La base de données

En ligne, c'est Supabase (Postgres) via `DATABASE_URL`. En local, sans `DATABASE_URL`, c'est SQLite (`instance/local.db`).

| Table | Contenu |
|---|---|
| `users` | Le profil saisi dans le formulaire (tout en texte) |
| `reponses_questions` | Une ligne par joueur et par question : option choisie, juste ou faux, temps en ms, date |
| `predictions` | Le score prédit pour chaque joueur, avec sa source (`modele` ou `moyenne`) |
| `defi_joueurs`, `defi_groupes`, `defi_membres`, `defi_scores` | Les groupes d'amis : pseudo, empreinte de la clé secrète, score par jour |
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

Sur Render : **New > Blueprint**, puis choisir ce dépôt et la bonne branche. `render.yaml` règle tout, et Render demande deux valeurs :
- `DATABASE_URL` : l'URL de la base Supabase, avec un mot de passe qui n'a jamais été publié ;
- `CONTACT_EMAIL` : l'adresse affichée sur la page « Tes données ».

`SECRET_KEY` est générée par Render. Le plan est gratuit par défaut : le site s'endort après 15 minutes sans visite et met environ une minute à revenir.
Chez un autre hébergeur, définis ces variables à la main ; il démarre le site avec la commande du `Procfile`.

Un joueur n'ouvre que ses propres parties : leurs numéros sont gardés dans son cookie de session signé (`reserve_au_joueur` dans `app.py`).
La page `/donnees` explique ce qui est enregistré et permet de tout effacer : mets-la à jour si tu enregistres autre chose.

## Les séries interactives (2, 3 et 4)

20 défis sans QCM, définis dans `questions_serie2.json` (ids à partir de 101) et corrigés par `serie2.py` :
cartes de France et du monde à cliquer (`carte`), curseurs d'estimation (`curseur`), classements par glisser-déposer (`classement`),
drapeau à colorier (`drapeau`), cases à cocher piégées (`multi`), paires à relier (`association`), chrono à l'aveugle (`chrono`),
mélodie à rejouer (`melodie`), lettres à remettre dans l'ordre (`anagramme`) et réponse à écrire (`saisie`).

- Chaque défi vaut de 0 à 100 points selon la précision (distance en km pour les cartes, écart pour les curseurs…).
- Le navigateur envoie la réponse brute en JSON (`rep_<id>`), le serveur la note et l'enregistre dans la table `reponses_interactives` (colonne `serie`),
  séparée de `reponses_questions` pour ne pas perturber l'entraînement du modèle de prédiction.
- Les contours des cartes sont dans `donnees/` (`cartes.py` les dessine en SVG et convertit un clic en latitude/longitude).
- Pour une nouvelle ville : `{"type": "carte", "carte": "france", "cible": {"nom": "Lyon", "lat": 45.76, "lon": 4.83}, "echelle_km": 120}` ;
  pour un pays : `"carte": "monde", "cible": {"nom": "le Pérou", "pays": "PER"}` (code ISO à 3 lettres).

La série 3 (`questions_serie3.json`, ids à partir de 201, corrigée par `serie3.py`) ajoute d'autres mécaniques :
Motus (`motus`), juste prix « plus ou moins » (`justeprix`), silhouette de pays (`silhouette`), horloge à régler (`horloge`),
rafale vrai/faux chronométrée (`vraifaux`), « qui suis-je » à indices progressifs (`indices`), pourcentages à répartir (`repartition`),
réflexes (`reflexe`), jeu de Kim (`kim`), noms à placer sur une carte (`etiquettes`), oreille absolue (`oreille`),
cercle à dessiner (`cercle`), calcul mental chronométré (`calcul`) et date exacte à trouver en trois étapes, année puis mois puis jour (`date`).
Le Motus n'accepte que de vrais mots (dictionnaire `donnees/mots_motus.txt`, tiré de la liste « an-array-of-french-words », licence MIT)
et affiche un clavier AZERTY coloré. Un juste prix peut être contre la montre avec `"duree_s"`.
Pendant Motus et le juste prix, le navigateur demande les indices à `/serie3/essai/<id>` ; la note finale est recalculée
par le serveur à partir de tous les essais.

La série 4 (`questions_serie4.json`, ids à partir de 301, corrigée par `serie4.py`) propose des énigmes :
scènes où il faut glisser le bon objet (`scene`), suites de nombres ou de couleurs (`suite`, `couleurs`), cadenas à indices (`cadenas`),
mini escape game (`escape`), sons à ranger du grave à l'aigu (`sons`), bips à compter (`bips`), message en morse (`morse`),
allumette à déplacer (`allumettes`), matrice logique (`matrice`), pesées de billes (`billes`), et des casse-têtes à coups :
rivière (`riviere`), lampes (`lumieres`), tour de Hanoï (`hanoi`), bidons (`transvasement`), labyrinthe (`labyrinthe`) et taquin (`taquin`).
Le joueur peut réessayer : 100 points au premier essai, puis 80, 60, 40. Pour les casse-têtes à coups, le serveur rejoue la partie
et retire 5 points par coup en trop par rapport à la solution la plus courte (calculée au démarrage).

## Les séries « Cash, Carré ou Duo » (5 à 8)

Quatre séries tirées des quiz de Momo : `questions_serie5.json` (culture G, ids 401+), `questions_serie6.json` (mots et personnalités, 501+),
`questions_serie7.json` (sport, 601+) et `questions_serie8.json` (écrans et mangas, 701+), toutes gérées par `serie_cash.py`.

- **Cash** : le joueur écrit la réponse sans propositions → 100 pts. **Carré** : il demande 4 propositions → 50 pts. **Duo** : 2 propositions → 25 pts.
- L'orthographe est tolérante : accents, majuscules, articles (« la », « les »…), lettres doublées, « an »/« en », « ph »/« f »,
  lettres muettes en fin de mot et petites fautes de frappe passent (le joueur voit alors la bonne orthographe).
  Si c'est « presque » ça (une faute de trop), il a droit à un deuxième essai.
- Tout se joue avec le serveur (`/serie<n>/essai/<id>`) et l'état de chaque question est gardé dans la session Flask :
  recharger la page ne permet ni de retenter une question ratée, ni de répondre « cash » après avoir vu les propositions.
- Types : `cash` (texte), `nombre` (avec une `tolerance`) et `liste` (plusieurs éléments à citer, points au prorata).
- Ajouter une question :
  `{"id": 421, "type": "cash", "theme": "Géographie", "texte": "Capitale du Portugal ?", "reponse": "Lisbonne", "pieges": ["Porto", "Madrid", "Séville"]}`.
  Le premier piège est celui qui reste dans le Duo. `variantes` liste d'autres réponses acceptées (« Torres » pour « Fernando Torres »),
  `refus` des réponses proches mais fausses (« Louis XIV » quand on attend « Louis XVI »), `info` un complément affiché dans la correction.
  Au démarrage, le site refuse une question dont un piège serait accepté comme bonne réponse.

## « Qui peut faire mieux ? » (`/defi`)

Vingt mini-jeux, sans formulaire et sans rien enregistrer en base, dans une page autonome, `static/defi.html`, avec les jeux dans `static/jeux.js`.

- **Les classiques** reprennent les cinq épreuves de Perceptle : compter des points, deviner le point de chute, ouvrir un angle, garder le tempo, couper une ligne.
- **Les inédits** : retrouver une couleur, couper une forme en deux, trouver son équilibre, regonfler un cercle, estimer une mosaïque.
- **Mémoire et réflexes** : suite de couleurs, nombre à retenir, cachette, grille, cercle à main levée, réflexe, chrono, calcul, intrus, ordre.
- Chaque jeu se joue seul ou en duel sur le même écran, en normal ou en corsé.
- Ajouter un jeu : un bloc dans l’objet `JEUX` de `static/jeux.js`, avec une fonction `jouer(m, corse, fin)` qui appelle `fin(erreur, tolerance, phrase, resultat)`.
  La note vaut `100 × exp(-0,5 × (erreur / tolérance)²)`. `enPoints(p)` donne l'erreur qui vaut `p` points.
  Les tirages au hasard se font au début de `jouer`, pas dans un minuteur, pour que le défi du jour soit le même pour tous. `pret: true` ajoute un bouton « C'est parti ».

## Le défi du jour (`/jour`)

10 épreuves, les mêmes pour tout le monde, renouvelées à minuit (heure de Paris) : 5 mini-jeux, 4 questions et un Motus. Score sur 1000.
Les 20 mini-jeux passent tous en 4 jours, et un jeu joué en normal revient en corsé au tour suivant. Chaque jour de la semaine a son thème (`THEMES` dans `jour.html`).
Les questions doivent rester générales : pas de vocabulaire, rien de trop propre à la France.

- `static/jour.html` est une page autonome : elle calcule le tirage à partir du numéro du jour et note les réponses dans le navigateur.
  Les réponses sont donc lisibles dans les fichiers de la page par un joueur curieux.
- Le score, la partie en cours, la série de jours et les statistiques sont gardés dans le navigateur (`localStorage`).
- **Groupes d'amis** (`groupes.py`) : un lien `/jour?groupe=CODE` et un classement du jour et de la semaine (du lundi au dimanche).
  Pas de compte : le navigateur garde une clé secrète par pseudo. Un joueur sans groupe n'envoie rien au serveur.
- `static/jour-questions.json` contient les questions par rubrique (ids 2001 et plus, au même format que les séries Cash ; `curseur`, `carte` et `motus` en plus).
  Elles sont posées dans l'ordre du fichier, et aucune ne revient avant que toute sa rubrique soit passée, soit 120 jours au minimum aujourd'hui.
  **Ajoute les nouvelles questions à la fin de leur rubrique** : les défis déjà prévus ne changent pas.
- Une question peut avoir une `image` (dans `static/images-jour/`, nommée par son id) et son `credit` : seulement des images du domaine public ou Creative Commons, car le site est public.
- Pour changer une question déjà posée, ajoute-lui `ensuite` avec `des_le_jour` : les défis déjà joués restent les mêmes. `EN_PAUSE` dans `jour.html` retire un mini-jeu à partir d'un jour donné.
- `static/jour-cartes.json` est produit par `python cartes.py`. Les mini-jeux sont dans `static/jeux.js`, partagé avec `/defi`.
