from flask.helpers import url_for
import os
from dotenv import load_dotenv
from flask import Flask,render_template,request,session,abort,send_from_directory
from sqlalchemy.exc import IntegrityError
from werkzeug.utils import redirect
import csv,json
from flask_sqlalchemy import SQLAlchemy
from werkzeug.wrappers import ResponseStream
from prediction import charger_modele, profil_depuis_user
from cartes import charger_cartes
import geoguessr
import serie2
import serie3
import serie4
import serie_cash
import serie9
load_dotenv()  # Lit le fichier .env en local ; en production, les variables viennent de l'hébergeur
app=Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY')  # Définit la clé secrète (jamais en dur dans le code)
if not app.secret_key:
    raise RuntimeError("SECRET_KEY manquante : ajoute-la dans le fichier .env en local et dans les variables d'environnement de ton hébergeur.")
app.config['SQLALCHEMY_DATABASE_URI']=os.environ.get('DATABASE_URL', 'sqlite:///local.db')  # SQLite en local si DATABASE_URL n'est pas définie
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db=SQLAlchemy(app)
class User(db.Model):
    __tablename__ = 'users'  # Nom de la table dans la base de données
    
    id = db.Column(db.Integer, primary_key=True)  # Clé primaire
    age = db.Column(db.String(50), nullable=False)  # Âge de l'utilisateur
    nationalite = db.Column(db.String(100), nullable=False)  # Nationalité de l'utilisateur
    name=db.Column(db.String(100),nullable=False)
    livres_lus = db.Column(db.String(50), nullable=True)  # Nombre de livres lus
    actualite = db.Column(db.String(50), nullable=True)  # Fréquence d'actualités
    type_etudes=db.Column(db.String(50),nullable=False)
    interests = db.Column(db.String(200), nullable=True)  # Centres d'intérêt
    pays = db.Column(db.String(50), nullable=True)  # Nombre de pays visités
    telerealite = db.Column(db.String(50), nullable=True)  # Regarde-t-il de la télé-réalité ?
    diplome = db.Column(db.String(100), nullable=True)  # Dernier diplôme obtenu
    etude = db.Column(db.String(100), nullable=True)  # Études hors de la France ?
    reseaux = db.Column(db.String(50), nullable=True)  # Temps passé sur les réseaux sociaux
    cinema = db.Column(db.String(50), nullable=True)  # Fréquence des sorties au cinéma
    auto_evaluation = db.Column(db.String(100), nullable=True)  # Auto-évaluation de l'utilisateur
    reponses = db.relationship('Reponse', backref='user', lazy=True)
class Reponse(db.Model):
    # Ancien format (une colonne par question) : plus alimenté depuis le passage à
    # reponses_questions, mais gardé pour relire les parties déjà enregistrées.
    __tablename__="reponses"

    id=db.Column(db.Integer,db.ForeignKey('users.id' ),primary_key=True) 
    question1 = db.Column(db.String(255))
    question2 = db.Column(db.String(255))
    question3 = db.Column(db.String(255))
    question4 = db.Column(db.String(255))
    question5 = db.Column(db.String(255))
    question6 = db.Column(db.String(255))
    question7 = db.Column(db.String(255))
    question8 = db.Column(db.String(255))
    question9 = db.Column(db.String(255))
    question10 = db.Column(db.String(255))
    question11 = db.Column(db.String(255))
    question12 = db.Column(db.String(255))
    question13 = db.Column(db.String(255))
    question14 = db.Column(db.String(255))
    question15 = db.Column(db.String(255))
    question16 = db.Column(db.String(255))
    question17 = db.Column(db.String(255))
    question18 = db.Column(db.String(255))
    question19 = db.Column(db.String(255))
    question20 = db.Column(db.String(255))
    score=db.Column(db.String(255))
class ReponseQuestion(db.Model):
    # Une ligne par joueur et par question : c'est le format qui servira à la prédiction
    __tablename__ = "reponses_questions"
    __table_args__ = (db.UniqueConstraint("user_id", "question_id"),)  # une seule réponse par question et par joueur

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    question_id = db.Column(db.Integer, nullable=False)  # id de la question dans questions.json
    choix = db.Column(db.String(255))  # texte de l'option choisie, vide si pas de réponse
    correct = db.Column(db.Boolean, nullable=False)
    temps_ms = db.Column(db.Integer)  # temps passé sur la question, mesuré par le navigateur
    created_at = db.Column(db.DateTime, server_default=db.func.now())
class Prediction(db.Model):
    # Score prédit au moment du formulaire, avant que le joueur réponde : sert à mesurer la qualité du modèle
    __tablename__ = "predictions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, unique=True)
    score_predit = db.Column(db.Float, nullable=False)  # sur nb_questions
    nb_questions = db.Column(db.Integer, nullable=False)
    source = db.Column(db.String(20), nullable=False)  # "modele" (modele.json) ou "moyenne" (repli)
    version_modele = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, server_default=db.func.now())
class ReponseInteractive(db.Model):
    # Séries interactives (2, 3 et 4) : une ligne par joueur et par question, notée de 0 à 100 points.
    # Table à part pour ne pas mélanger ces questions avec celles qui servent à entraîner la prédiction.
    __tablename__ = "reponses_interactives"
    __table_args__ = (db.UniqueConstraint("user_id", "question_id"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    serie = db.Column(db.Integer, nullable=False)  # 2, 3 ou 4
    question_id = db.Column(db.Integer, nullable=False)  # id dans questions_serie2.json ou questions_serie3.json
    reponse = db.Column(db.Text)  # réponse brute envoyée par le navigateur (JSON), vide si pas de réponse
    points = db.Column(db.Integer, nullable=False)  # de 0 à 100
    temps_ms = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, server_default=db.func.now())
with app.app_context():
    db.create_all()

# Banque de questions : elles vivent dans questions.json.
# Le navigateur ne reçoit jamais la bonne réponse ni le nom des fichiers : c'est le serveur qui corrige.
# Règle d'or : ne jamais changer ni réutiliser l'id d'une question existante,
# sinon les réponses déjà enregistrées pointeraient vers une autre question.
TYPES_QUESTION = {"image", "audio", "texte"}

def charger_questions(chemin):
    with open(chemin, encoding="utf-8") as f:
        questions = json.load(f)
    ids = set()
    for q in questions:
        erreur = None
        if not isinstance(q.get("id"), int) or q["id"] in ids:
            erreur = "id manquant ou déjà utilisé"
        elif q.get("type") not in TYPES_QUESTION:
            erreur = "type inconnu (image, audio ou texte)"
        elif q["type"] != "texte" and not os.path.isfile(os.path.join(app.static_folder, q.get("media") or "")):
            erreur = f"fichier introuvable dans static/ : {q.get('media')}"
        elif len(q.get("options", [])) < 2 or len(set(q["options"])) != len(q["options"]):
            erreur = "il faut au moins deux options, toutes différentes"
        elif q.get("reponse") not in q["options"]:
            erreur = "la réponse doit être exactement l'une des options"
        if erreur:
            raise ValueError(f"questions.json, question {q.get('id')} : {erreur}")
        ids.add(q["id"])
    return questions

QUESTIONS = charger_questions(os.path.join(app.root_path, "questions.json"))
QUESTIONS_PAR_ID = {q["id"]: q for q in QUESTIONS}

# Séries interactives : chaque défi vaut de 0 à 100 points (voir serie2.py, serie3.py et cartes.py)
CARTES, PAYS = charger_cartes(os.path.join(app.root_path, "donnees"))
SERIES = {
    2: {"questions": serie2.charger_questions_serie2(os.path.join(app.root_path, "questions_serie2.json"), CARTES, PAYS),
        "publique": lambda q: serie2.version_publique(q),
        "corriger": serie2.corriger,
        "nom": "l’interactive"},
    3: {"questions": serie3.charger_questions_serie3(os.path.join(app.root_path, "questions_serie3.json"), PAYS),
        "publique": lambda q: serie3.version_publique(q, CARTES, PAYS),
        "corriger": serie3.corriger,
        "essai": serie3.essai,
        "nom": "les défis fous"},
    4: {"questions": serie4.charger_questions_serie4(os.path.join(app.root_path, "questions_serie4.json")),
        "publique": lambda q: serie4.version_publique(q),
        "corriger": serie4.corriger,
        "essai": serie4.essai,
        "nom": "les énigmes"},
}
# Séries 5 à 8 : questions tirées des quiz de Momo, à taper sans propositions (Cash) ou avec aide (Carré, Duo).
# Elles se jouent avec le serveur : l'état de chaque question est gardé en session (« etat »), pas dans le navigateur.
for _n, _nom in ((5, "culture G sans filet"), (6, "les mots et les gens"), (7, "sport"), (8, "écrans et mangas")):
    SERIES[_n] = {"questions": serie_cash.charger_questions_cash(os.path.join(app.root_path, f"questions_serie{_n}.json")),
                  "publique": serie_cash.version_publique,
                  "corriger": serie_cash.corriger,
                  "essai": serie_cash.essai,
                  "etat": True,
                  "nom": _nom}
# Série 9 : série test des jeux de mémoire et de dessin, pour choisir lesquels garder
SERIES[9] = {"questions": serie9.charger_questions_serie9(os.path.join(app.root_path, "questions_serie9.json")),
             "publique": serie9.version_publique,
             "corriger": serie9.corriger,
             "nom": "test mémoire et dessin"}
# Série 10 : la grande série, toutes les questions des séries 5 à 8 mélangées, sans les thèmes trop pointus
# (L'Attaque des Titans, UFC) et en ne gardant que les questions de foot vraiment grand public.
GRANDE_SERIE_RETIREES = {605, 607, 608, 609, 610, 611, 613, 614, 615,  # foot trop pointu
                         704}  # les trois balles du Quidditch
GRANDE_SERIE_THEMES_RETIRES = {"L'Attaque des Titans", "UFC", "One Piece"}
# True : après le formulaire, le joueur arrive directement sur la grande série et les autres séries sont cachées
# (elles restent jouables par leur adresse, ex. /choix/<id>). Mettre False pour revenir à la page de choix.
GRANDE_SERIE_SEULE = False


def melanger_themes(listes):
    """Répartit les questions de plusieurs listes régulièrement, pour que les thèmes alternent (ordre fixe)."""
    positions = [((i + 0.5) / len(l), k, q) for k, l in enumerate(listes) for i, q in enumerate(l)]
    return [q for _, _, q in sorted(positions, key=lambda t: (t[0], t[1]))]


# Les questions sont copiées avec un id décalé de 1000 (1401, 1501…) : un joueur peut ainsi jouer la grande série
# même s'il a déjà fait les séries séparées (une seule réponse par question et par joueur dans la base).
GRANDE_SERIE_DECALAGE = 1000
SERIES[10] = {"questions": melanger_themes([[dict(q, id=q["id"] + GRANDE_SERIE_DECALAGE) for q in SERIES[n]["questions"]
                                             if q["id"] not in GRANDE_SERIE_RETIREES
                                             and q.get("theme") not in GRANDE_SERIE_THEMES_RETIRES]
                                            for n in (5, 6, 7, 8)]),
              "publique": serie_cash.version_publique,
              "corriger": serie_cash.corriger,
              "essai": serie_cash.essai,
              "etat": True,
              "nom": "la grande série"}
for _n, _serie in SERIES.items():
    _serie["par_id"] = {q["id"]: q for q in _serie["questions"]}
QUESTIONS_SERIE2 = SERIES[2]["questions"]
QUESTIONS_SERIE3 = SERIES[3]["questions"]
QUESTIONS_SERIE4 = SERIES[4]["questions"]
_ids = [q["id"] for q in QUESTIONS] + [q["id"] for s in SERIES.values() for q in s["questions"]]
if len(_ids) != len(set(_ids)):
    raise ValueError("Deux questions de séries différentes ont le même id : chaque id doit être unique")

# Modèle de prédiction entraîné par train_model.py ; None tant que modele.json n'existe pas
MODELE = charger_modele(os.path.join(app.root_path, "modele.json"))

def taux_de_reussite():
    # Proportion de bonnes réponses sur toutes les parties ; None s'il n'y a pas encore de données
    taux = db.session.execute(db.select(db.func.avg(db.case((ReponseQuestion.correct, 1.0), else_=0.0)))).scalar()
    return None if taux is None else float(taux)

def enregistrer_prediction(user):
    # Prédit le score avant que le joueur réponde ; il ne le découvre qu'à la fin, pour ne pas l'influencer
    try:
        question_ids = [q["id"] for q in QUESTIONS]
        if MODELE is not None:
            score = MODELE.predire_score(profil_depuis_user(user), question_ids)
            source, version = "modele", MODELE.version
        else:
            # Pas encore de modèle entraîné : on se rabat sur le taux de réussite moyen des joueurs
            taux = taux_de_reussite()
            if taux is None:
                return
            score, source, version = taux * len(question_ids), "moyenne", None
        db.session.add(Prediction(user_id=user.id, score_predit=score, nb_questions=len(question_ids),
                                  source=source, version_modele=version))
        db.session.commit()
    except Exception:
        # La prédiction est un bonus : si elle échoue, le joueur joue quand même
        db.session.rollback()
        app.logger.exception("Prédiction impossible pour le joueur %s", user.id)
@app.route('/')
#Fonction d'acceuil
def home():
    return """
    <html>
    <head>
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>🔥 Quiz de l’Axoulou 🔥</title>
        <style>
            body {
                font-family: 'Arial', sans-serif;
                text-align: center;
                background-color: #121212;
                color: white;
                margin: 0;
                padding: 0;
            }
            .container {
                max-width: 600px;
                margin: 100px auto;
                background: #1e1e1e;
                padding: 20px;
                border-radius: 15px;
                box-shadow: 0px 0px 15px rgba(255, 255, 255, 0.2);
            }
            h1 {
                font-size: 28px;
                color: #facc15;
            }
            p {
                font-size: 18px;
            }
            .start-btn {
                display: inline-block;
                padding: 12px 25px;
                font-size: 20px;
                font-weight: bold;
                color: black;
                background: #facc15;
                text-decoration: none;
                border-radius: 8px;
                transition: 0.3s;
            }
            .start-btn:hover {
                background: #f59e0b;
            }
            .gif {
                width: 70%;
                border-radius: 10px;
                margin-bottom: 15px;
            }
        </style>
    </head>
    <body>
        <div class="container">
            <img src="/static/image/bienvenue.gif" class="gif" alt="Axel en mode giga intello">
            <h1>Bienvenue dans le Quiz de l’Axoulou !</h1>
            <p>Prêt à montrer que t’as le cerveau bien affûté ? 🔥</p>
            <a class="start-btn" href="/form">💡 Commencer le Quiz 💡</a>
            <p>30 épreuves, les mêmes pour tout le monde, qui changent chaque jour :</p>
            <a class="start-btn" href="/jour">Défi du jour</a>
            <p>Ou teste ton œil, ton oreille et ta main, seul ou en duel :</p>
            <a class="start-btn" href="/defi">Qui peut faire mieux ?</a>
            <p>Ou devine où a été prise la photo, sur la carte du monde :</p>
            <a class="start-btn" href="/geo">🌍 Où est-ce ?</a>
        </div>
    </body>
    </html>
    """



@app.route('/defi')
def defi():
    # Les dix jeux de perception : une page autonome, sans formulaire ni enregistrement en base
    return send_from_directory(app.static_folder, 'defi.html')

@app.route('/jour')
def defi_du_jour():
    # 30 épreuves tirées à partir de la date : une page autonome, comme /defi
    return send_from_directory(app.static_folder, 'jour.html')

@app.route('/<any("jeux.js","jour-questions.json","jour-cartes.json"):fichier>')
def fichier_des_defis(fichier):
    # Chargés par /defi et /jour avec une adresse relative, pour que ces pages marchent aussi hors du site
    return send_from_directory(app.static_folder, fichier)

@app.route('/jour-mots.txt')
def mots_du_defi():
    return send_from_directory(os.path.join(app.root_path, 'donnees'), 'mots_motus.txt')

#Fonction formulaire 
@app.route('/form',methods=['GET','POST'])
def user_info():
    if request.method=='POST':
        #recupere les donne envoyer par le formulaire
        age=request.form['age']
        nationalite=request.form['nationalite']
        name=request.form['name']
        livres_lus=request.form['livres']
        actualite=request.form['actualite']
        type_etudes=request.form['type_etudes']
        interests=",".join(request.form.getlist('interests[]'))
        pays=request.form['pays']
        telerealite=request.form['telerealite']
        
        diplome=request.form['diplome']
        etude=request.form['etude']
        reseaux=request.form['reseaux']
        cinema=request.form['cinema']
      
        auto_evaluation=request.form['auto_evaluation']
        newuser=User(
            age= age,
            nationalite= nationalite,
            name=name,
            livres_lus= livres_lus,
            actualite= actualite,
            interests=interests,
            type_etudes=type_etudes,
            pays= pays,
            telerealite= telerealite,
            diplome= diplome,
            etude= etude,
            reseaux= reseaux,
            cinema= cinema,
            auto_evaluation= auto_evaluation
        )
        db.session.add(newuser)
        db.session.commit()
        enregistrer_prediction(newuser)
        print(newuser.id)
        session['joueur'] = newuser.id
        if GRANDE_SERIE_SEULE:
            return redirect(url_for('quizz_interactif', n=10, id=newuser.id))
        return redirect(url_for('choix_serie', id=newuser.id))
    return render_template('form.html')# Affiche le formulaire

@app.route('/choix/<int:id>')
def choix_serie(id):
    # Après le formulaire : le joueur choisit la série 1 (classique) ou la série 2 (interactive)
    db.get_or_404(User, id)
    faites = {n: points_serie(n, id) is not None for n in SERIES}
    faites[1] = score_enregistre(id) is not None
    return render_template('choix_serie.html', id=id, faites=faites, nb_grande_serie=len(SERIES[10]["questions"]),
                           serie1_faite=faites[1], serie2_faite=faites[2], serie3_faite=faites[3], serie4_faite=faites[4])

@app.route('/media/<int:question_id>')
def media(question_id):
    # Sert l'image ou le son d'une question sans révéler le nom du fichier (taj-mahal.jpg…)
    q = QUESTIONS_PAR_ID.get(question_id)
    if q is None or "media" not in q:
        abort(404)
    extension = os.path.splitext(q["media"])[1]
    return send_from_directory(app.static_folder, q["media"], download_name=f"question{question_id}{extension}")

def score_enregistre(user_id):
    # Score déjà enregistré pour ce joueur, ou None s'il n'a pas encore répondu
    corrections = db.session.execute(
        db.select(ReponseQuestion.correct).filter_by(user_id=user_id)
    ).scalars().all()
    return sum(corrections) if corrections else None

def lire_entier(valeur, mini, maxi):
    # Champ du formulaire converti en entier, ou None s'il est absent ou trafiqué
    try:
        n = int(valeur)
    except (TypeError, ValueError):
        return None
    return n if mini <= n <= maxi else None

@app.route('/quizz/<int:id>',methods=['GET','POST'])
def quizz(id):
    print('quiz ',id)
    db.get_or_404(User, id)  # 404 si ce joueur n'existe pas
    deja = score_enregistre(id)
    if deja is not None:
        # Double clic sur « Soumettre » ou retour arrière : on réaffiche le score déjà enregistré
        session['info'] = deja
        session['joueur'] = id
        return redirect(url_for('submit_quizz'))
    if request.method=="POST":
        # Le navigateur envoie seulement le numéro de l'option choisie : c'est le serveur qui corrige
        lignes = []
        for q in QUESTIONS:
            index = lire_entier(request.form.get(f"choix_{q['id']}"), 0, len(q["options"]) - 1)
            choix = q["options"][index] if index is not None else None
            lignes.append(ReponseQuestion(
                user_id=id,
                question_id=q["id"],
                choix=choix,
                correct=(choix == q["reponse"]),
                temps_ms=lire_entier(request.form.get(f"temps_{q['id']}"), 0, 3_600_000),
            ))
        score = sum(ligne.correct for ligne in lignes)
        db.session.add_all(lignes)
        try:
            db.session.commit()
        except IntegrityError:
            # Deux envois presque simultanés : le premier a déjà enregistré les réponses
            db.session.rollback()
            score = score_enregistre(id)
        session['info']=score
        session['joueur'] = id
        return redirect(url_for('submit_quizz'))
    # Version « publique » des questions : ni la bonne réponse ni le nom du fichier
    questions = [{"id": q["id"], "type": q["type"], "texte": q["texte"], "options": q["options"]} for q in QUESTIONS]
    return render_template('quizz.html', id=id, questions=questions)

@app.route('/submit_quizz',methods=['GET','POST'])
def submit_quizz():
    score=session.get('info')
    if score is None:
        # Page ouverte directement ou session expirée : retour à l'accueil
        return redirect(url_for('home'))
    nb_question=len(QUESTIONS)
    print(request.form)
    
    print(score)
    
    
    #print("le score est :",score )
    #user_info=session.get('user_info',{})
    #user_info.update(answers)
    #print(user_info)
    #save_to_csv(user_info,nb_question)
    joueur = session.get('joueur')
    details = resultats_detailles(joueur, score) if joueur is not None else {}
    return render_template("result.html", score=score, total=nb_question, joueur=joueur,
                           serie2_faite=joueur is not None and points_serie(2, joueur) is not None,
                           serie3_faite=joueur is not None and points_serie(3, joueur) is not None,
                           serie4_faite=joueur is not None and points_serie(4, joueur) is not None, **details)

def resultats_detailles(user_id, score):
    # Prédiction, auto-évaluation et correction question par question pour la page de résultat
    total = len(QUESTIONS)
    details = {}
    prediction = db.session.execute(db.select(Prediction).filter_by(user_id=user_id)).scalar_one_or_none()
    if prediction is not None:
        details["prediction"] = {"score": round(prediction.score_predit * total / prediction.nb_questions),
                                 "source": prediction.source}
    user = db.session.get(User, user_id)
    auto = lire_entier(user.auto_evaluation, 0, 20) if user is not None else None
    if auto is not None:
        details["auto_evaluation"] = round(auto * total / 20)  # l'auto-évaluation est sur 20
    if "prediction" in details and "auto_evaluation" in details:
        ecart_prediction = abs(details["prediction"]["score"] - score)
        ecart_joueur = abs(details["auto_evaluation"] - score)
        details["verdict"] = ("prediction" if ecart_prediction < ecart_joueur
                              else "joueur" if ecart_joueur < ecart_prediction else "egalite")

    reponses = {r.question_id: r for r in db.session.execute(
        db.select(ReponseQuestion).filter_by(user_id=user_id)).scalars()}
    stats = {qid: (taux, n) for qid, taux, n in db.session.execute(
        db.select(ReponseQuestion.question_id,
                  db.func.avg(db.case((ReponseQuestion.correct, 1.0), else_=0.0)),
                  db.func.count())
        .group_by(ReponseQuestion.question_id)).all()}
    corrections = []
    for num, q in enumerate(QUESTIONS, start=1):
        r = reponses.get(q["id"])
        taux, n = stats.get(q["id"], (None, 0))
        corrections.append({
            "num": num,
            "texte": q["texte"],
            "choix": r.choix if r is not None else None,
            "reponse": q["reponse"],
            "correct": bool(r is not None and r.correct),
            "taux": round(100 * float(taux)) if n >= 5 else None,  # affiché à partir de 5 joueurs
        })
    details["corrections"] = corrections
    return details

# ---------- Petit GeoGuessr : une photo, un clic sur la carte du monde, un score selon la distance ----------
QUESTIONS_GEO = geoguessr.charger_questions_geo(os.path.join(app.root_path, "questions_geo.json"))
GEO_PAR_ID = {q["id"]: q for q in QUESTIONS_GEO}

@app.route('/geo')
def geo():
    # Le petit GeoGuessr : une page autonome, comme /defi, sans formulaire ni enregistrement en base
    return render_template('geo.html', carte=cartes_pour_la_page()["monde"])

@app.route('/geo/partie')
def geo_partie():
    # Tire une manche : n lieux au hasard, sans jamais renvoyer leur nom ni leur pays
    n = lire_entier(request.args.get("n"), 1, 20) or 5
    exclus = {int(x) for x in (request.args.get("vus") or "").split(",") if x.isdigit()}
    choisies = geoguessr.choisir_partie(QUESTIONS_GEO, n, exclus)
    return {"lieux": [geoguessr.version_publique(q) for q in choisies]}

@app.route('/geo/photo/<int:lieu_id>')
def geo_photo(lieu_id):
    q = GEO_PAR_ID.get(lieu_id)
    if q is None:
        abort(404)
    return send_from_directory(os.path.join(app.root_path, "donnees", "geo"), f"{lieu_id}.jpg",
                               download_name=f"lieu{lieu_id}.jpg")

@app.route('/geo/corriger/<int:lieu_id>', methods=['POST'])
def geo_corriger(lieu_id):
    q = GEO_PAR_ID.get(lieu_id)
    if q is None:
        abort(404)
    donnees = request.get_json(silent=True)
    return geoguessr.corriger(q, donnees.get("clic") if isinstance(donnees, dict) else None, CARTES["monde"], PAYS)

# ---------- Séries interactives (2 et 3) ----------

def points_serie(n, user_id):
    # Total des points de la série n pour ce joueur, ou None s'il ne l'a pas encore jouée
    points = db.session.execute(db.select(ReponseInteractive.points)
                                .filter_by(user_id=user_id, serie=n)).scalars().all()
    return sum(points) if points else None

def serie_ou_404(n):
    if n not in SERIES:
        abort(404)
    return SERIES[n]

def etat_serie(n, user_id):
    # État des questions « Cash, Carré ou Duo » de ce joueur, gardé en session pendant la partie
    memoire = session.get(f'etat_serie{n}')
    if not memoire or memoire.get("joueur") != user_id:
        # Le cookie de session est limité (4 Ko) : une seule partie « Cash » en cours à la fois
        for cle in [k for k in session if k.startswith('etat_serie')]:
            session.pop(cle)
        memoire = {"joueur": user_id, "questions": {}}
        session[f'etat_serie{n}'] = memoire
    return memoire["questions"]

def cartes_pour_la_page():
    return {nom: {"viewbox": c.viewbox(), "chemins": c.chemins} for nom, c in CARTES.items()}

@app.route('/serie<int:n>/<int:id>', methods=['GET', 'POST'])
def quizz_interactif(n, id):
    serie = serie_ou_404(n)
    db.get_or_404(User, id)
    if points_serie(n, id) is not None:
        # Déjà jouée (double envoi, retour arrière) : on réaffiche le résultat enregistré
        session[f'joueur_serie{n}'] = id
        return redirect(url_for('resultat_interactif', n=n))
    etat = etat_serie(n, id) if serie.get("etat") else None
    if request.method == "POST":
        lignes = []
        for q in serie["questions"]:
            if etat is not None:
                # Séries jouées avec le serveur : on ignore ce qu'envoie le navigateur, seul l'état en session compte
                brut = etat.get(str(q["id"]))
                texte = json.dumps(brut, ensure_ascii=False) if brut else None
            else:
                texte = request.form.get(f"rep_{q['id']}")
                brut = serie2.decoder(texte)
            lignes.append(ReponseInteractive(
                user_id=id,
                serie=n,
                question_id=q["id"],
                reponse=texte if brut is not None else None,
                points=serie["corriger"](q, brut, CARTES, PAYS)["points"],
                temps_ms=lire_entier(request.form.get(f"temps_{q['id']}"), 0, 3_600_000),
            ))
        db.session.add_all(lignes)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()  # deux envois simultanés : le premier est gardé
        session.pop(f'etat_serie{n}', None)
        session[f'joueur_serie{n}'] = id
        return redirect(url_for('resultat_interactif', n=n))
    if etat is not None:
        questions = [serie["publique"](q, etat.get(str(q["id"]))) for q in serie["questions"]]
    else:
        questions = [serie["publique"](q) for q in serie["questions"]]
    return render_template('quizz_interactif.html', id=id, n=n, nom_serie=serie["nom"], questions=questions,
                           cartes=cartes_pour_la_page())

@app.route('/serie<int:n>/essai/<int:question_id>', methods=['POST'])
def essai_interactif(n, question_id):
    # Réponse du serveur pendant le jeu (Motus, juste prix, énigmes : « juste » ou « faux », pesées…)
    serie = serie_ou_404(n)
    q = serie["par_id"].get(question_id)
    donnees = request.get_json(silent=True)
    essayer = serie.get("essai")
    if not essayer or q is None or not isinstance(donnees, dict):
        abort(400)
    if serie.get("etat"):
        # Cash / Carré / Duo : l'état de la question est lu et mis à jour dans la session du joueur
        memoire = session.get(f'etat_serie{n}')
        if not memoire or points_serie(n, memoire["joueur"]) is not None:
            abort(400)
        etat_q = memoire["questions"].setdefault(str(question_id), {})
        reponse = essayer(q, donnees.get("essai"), etat_q)
        session.modified = True
    else:
        reponse = essayer(q, donnees.get("essai"))
    if reponse is None:
        abort(400)
    return reponse

@app.route('/resultat_serie<int:n>')
def resultat_interactif(n):
    serie = serie_ou_404(n)
    joueur = session.get(f'joueur_serie{n}')
    total = points_serie(n, joueur) if joueur is not None else None
    if total is None:
        return redirect(url_for('home'))
    reponses = {r.question_id: r for r in db.session.execute(
        db.select(ReponseInteractive).filter_by(user_id=joueur, serie=n)).scalars()}
    # Moyenne des joueurs, par question et au total (affichée à partir de 5 joueurs)
    moyennes = {qid: (moy, nb) for qid, moy, nb in db.session.execute(
        db.select(ReponseInteractive.question_id, db.func.avg(ReponseInteractive.points), db.func.count())
        .filter_by(serie=n).group_by(ReponseInteractive.question_id)).all()}
    corrections = []
    for num, q in enumerate(serie["questions"], start=1):
        r = reponses.get(q["id"])
        brut = serie2.decoder(r.reponse) if r is not None else None
        c = serie["corriger"](q, brut, CARTES, PAYS)
        moy, nb = moyennes.get(q["id"], (None, 0))
        c.update(num=num, texte=q["texte"], theme=q.get("theme", ""), type=q["type"],
                 moyenne=round(float(moy)) if nb >= 5 else None)
        corrections.append(c)
    nb_joueurs = db.session.execute(db.select(db.func.count(db.distinct(ReponseInteractive.user_id)))
                                    .filter_by(serie=n)).scalar()
    moyenne_totale = None
    if nb_joueurs >= 5:
        moyenne_totale = db.session.execute(db.select(db.func.sum(ReponseInteractive.points))
                                            .filter_by(serie=n)).scalar() / nb_joueurs
    user = db.session.get(User, joueur)
    maximum = serie2.POINTS_MAX * len(serie["questions"])
    autres = [] if GRANDE_SERIE_SEULE else [(k, SERIES[k]["nom"] if k in SERIES else "le classique") for k in [1] + sorted(SERIES) if k != n]
    return render_template("result_interactif.html", n=n, total=total, maximum=maximum,
                           sur20=round(total / maximum * 20, 1),
                           auto_evaluation=lire_entier(user.auto_evaluation, 0, 20) if user is not None else None,
                           moyenne_totale=round(moyenne_totale) if moyenne_totale is not None else None,
                           corrections=corrections, cartes=cartes_pour_la_page(), joueur=joueur, autres=autres)

def save_to_csv(user_info,nb_question):
    try:
        with open('all_data_quizz.csv','a',newline='') as csvfile: #'a' : Permet d'ajouter des données au fichier existant. et newline='' : Cela empêche Python d'ajouter des lignes vides supplémentaires entre les enregistrements dans le fichier CSV
            fieldnames=[v for v in list(user_info.keys())]# Ajouter toutes les questions comme colonnes
            writer=csv.DictWriter(csvfile,fieldnames=fieldnames) #C'est une classe fournie par le module csv pour écrire des données sous forme de dictionnaire dans un fichier CSV.

            # Si c'est la première ligne, ajouter les en-têtes
            print(user_info )
            csvfile.seek(0,2)  #seek(offset, whence)offset=0 : Pas de déplacement supplémentairewhence=2 : Déplace le curseur à la fin du fichier.
            if csvfile.tell()==0: # Retourne la position actuelle du curseur dans le fichier.
                writer.writeheader()
            writer.writerow(user_info)  # Ajouter la ligne avec toutes les informations
            print(f"Données sauvegardées dans {csvfile}")
    except Exception as e:
        print(f"Erreur lors de la sauvegarde dans le fichier CSV : {e}")
if __name__=='__main__':
    app.run(host='0.0.0.0', port=5000)



