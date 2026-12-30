"""Groupes d'amis du défi du jour : un lien à partager et un classement automatique.

Pas de compte ni de mot de passe : le navigateur de chaque joueur tire une clé secrète et la garde.
La base n'en garde que l'empreinte, avec le pseudo et les scores. Un joueur sans groupe n'est jamais enregistré.
Les épreuves sont notées dans le navigateur : le serveur vérifie la forme du score, pas la partie elle-même.
Un tricheur motivé peut donc envoyer un faux score, ce qui est acceptable entre amis mais pas pour un classement mondial.
"""
import hashlib
import re
import secrets
from datetime import date, datetime, timedelta, timezone

from flask import Blueprint, jsonify, request
from sqlalchemy.exc import IntegrityError

PREMIER_JOUR = date(2026, 12, 24)  # le défi n° 1, comme dans static/jour.html
EPREUVES_PAR_JOUR = 10
MEMBRES_MAX = 50
GROUPES_MAX = 10
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # sans les caractères qui se confondent


class Refus(Exception):
    def __init__(self, message, code=400):
        self.message, self.code = message, code


def numero_du_jour():
    return (datetime.now(timezone.utc).date() - PREMIER_JOUR).days + 1


def lire_texte(donnees, champ, maxi, message):
    v = donnees.get(champ)
    v = " ".join(v.split()) if isinstance(v, str) else ""
    if not 1 <= len(v) <= maxi:
        raise Refus(message)
    return v


def lire_jour(donnees):
    # Un jour de marge de chaque côté : minuit à Paris ne tombe pas à minuit UTC, et on peut finir après minuit
    jour = donnees.get("jour")
    if type(jour) is not int or abs(jour - numero_du_jour()) > 1:
        raise Refus("Ce défi n'est plus ouvert.")
    return jour


def installer(app, db):
    class JoueurDefi(db.Model):
        __tablename__ = "defi_joueurs"
        id = db.Column(db.Integer, primary_key=True)
        empreinte = db.Column(db.String(64), nullable=False, unique=True)  # SHA-256 de la clé secrète
        pseudo = db.Column(db.String(20), nullable=False)
        created_at = db.Column(db.DateTime, server_default=db.func.now())

    class Groupe(db.Model):
        __tablename__ = "defi_groupes"
        id = db.Column(db.Integer, primary_key=True)
        code = db.Column(db.String(10), nullable=False, unique=True)
        nom = db.Column(db.String(30), nullable=False)
        created_at = db.Column(db.DateTime, server_default=db.func.now())

    class Membre(db.Model):
        __tablename__ = "defi_membres"
        groupe_id = db.Column(db.Integer, db.ForeignKey("defi_groupes.id"), primary_key=True)
        joueur_id = db.Column(db.Integer, db.ForeignKey("defi_joueurs.id"), primary_key=True, index=True)

    class ScoreDefi(db.Model):
        __tablename__ = "defi_scores"
        joueur_id = db.Column(db.Integer, db.ForeignKey("defi_joueurs.id"), primary_key=True)
        jour = db.Column(db.Integer, primary_key=True)
        points = db.Column(db.Integer, nullable=False)  # sur 2000
        duree_s = db.Column(db.Integer)

    api = Blueprint("groupes", __name__, url_prefix="/api")

    @api.errorhandler(Refus)
    def refuser(e):
        return jsonify(erreur=e.message), e.code

    def corps():
        d = request.get_json(silent=True)
        if not isinstance(d, dict):
            raise Refus("Demande illisible.")
        return d

    def empreinte(donnees):
        cle = donnees.get("cle")
        if not isinstance(cle, str) or not re.fullmatch(r"[0-9a-f]{32}", cle):
            raise Refus("Clé du joueur invalide.")
        return hashlib.sha256(cle.encode()).hexdigest()

    def joueur_connu(donnees):
        j = db.session.execute(db.select(JoueurDefi).filter_by(empreinte=empreinte(donnees))).scalar_one_or_none()
        if j is None:
            raise Refus("Ce joueur n'est dans aucun groupe.", 404)
        return j

    def joueur_ou_nouveau(donnees):
        e, pseudo = empreinte(donnees), lire_texte(donnees, "pseudo", 20, "Choisis un pseudo de 1 à 20 caractères.")
        j = db.session.execute(db.select(JoueurDefi).filter_by(empreinte=e)).scalar_one_or_none()
        if j is None:
            j = JoueurDefi(empreinte=e, pseudo=pseudo)
            db.session.add(j)
            db.session.flush()
        return j

    def groupe_ou_404(code):
        g = db.session.execute(db.select(Groupe).filter_by(code=code.upper())).scalar_one_or_none()
        if g is None:
            raise Refus("Ce groupe n'existe pas.", 404)
        return g

    def membres(groupe):
        return db.session.execute(db.select(JoueurDefi).join(Membre, Membre.joueur_id == JoueurDefi.id)
                                  .where(Membre.groupe_id == groupe.id)).scalars().all()

    def ajouter(groupe, joueur):
        deja = membres(groupe)
        if any(m.id == joueur.id for m in deja):
            return
        if len(deja) >= MEMBRES_MAX:
            raise Refus(f"Ce groupe est complet ({MEMBRES_MAX} joueurs).", 409)
        if any(m.pseudo.lower() == joueur.pseudo.lower() for m in deja):
            raise Refus("Ce pseudo est déjà pris dans ce groupe. Choisis-en un autre.", 409)
        nb = db.session.execute(db.select(db.func.count()).select_from(Membre).filter_by(joueur_id=joueur.id)).scalar()
        if nb >= GROUPES_MAX:
            raise Refus(f"Tu es déjà dans {GROUPES_MAX} groupes.", 409)
        db.session.add(Membre(groupe_id=groupe.id, joueur_id=joueur.id))

    def valider():
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()  # deux envois simultanés : le premier est gardé

    def supprimer_groupes_vides():
        db.session.flush()
        db.session.execute(db.delete(Groupe).where(~db.exists().where(Membre.groupe_id == Groupe.id))
                           .execution_options(synchronize_session=False))

    @api.post("/groupes")
    def creer():
        d = corps()
        nom = lire_texte(d, "nom", 30, "Donne un nom de 1 à 30 caractères au groupe.")
        joueur = joueur_ou_nouveau(d)
        groupe = Groupe(code="".join(secrets.choice(ALPHABET) for _ in range(8)), nom=nom)
        db.session.add(groupe)
        db.session.flush()
        ajouter(groupe, joueur)
        db.session.commit()
        return {"code": groupe.code}, 201

    @api.get("/groupes/<code>")
    def voir(code):
        g = groupe_ou_404(code)
        return {"nom": g.nom, "joueurs": len(membres(g))}

    @api.post("/groupes/<code>/rejoindre")
    def rejoindre(code):
        d = corps()
        g = groupe_ou_404(code)
        ajouter(g, joueur_ou_nouveau(d))
        valider()
        return {"nom": g.nom}

    @api.post("/groupes/<code>/quitter")
    def quitter(code):
        g, j = groupe_ou_404(code), joueur_connu(corps())
        db.session.execute(db.delete(Membre).filter_by(groupe_id=g.id, joueur_id=j.id))
        supprimer_groupes_vides()
        db.session.commit()
        return {}

    @api.post("/score")
    def score():
        d = corps()
        j, jour, points = joueur_connu(d), lire_jour(d), d.get("points")
        if (not isinstance(points, list) or len(points) != EPREUVES_PAR_JOUR
                or any(type(p) is not int or not 0 <= p <= 100 for p in points)):
            raise Refus("Score invalide.")
        duree = d.get("duree")
        if db.session.get(ScoreDefi, (j.id, jour)) is None:  # une seule tentative par jour : le premier score reste
            db.session.add(ScoreDefi(joueur_id=j.id, jour=jour, points=sum(points),
                                     duree_s=duree if type(duree) is int and 0 <= duree <= 7200 else None))
            valider()
        return {}

    @api.post("/mes-groupes")
    def mes_groupes():
        d = corps()
        j, jour = joueur_connu(d), lire_jour(d)
        lundi = jour - (PREMIER_JOUR + timedelta(days=jour - 1)).weekday()
        resultat = []
        for g in db.session.execute(db.select(Groupe).join(Membre, Membre.groupe_id == Groupe.id)
                                    .where(Membre.joueur_id == j.id).order_by(Groupe.id)).scalars():
            joueurs = membres(g)
            scores = {}
            for s in db.session.execute(db.select(ScoreDefi).where(ScoreDefi.joueur_id.in_([m.id for m in joueurs]),
                                                                   ScoreDefi.jour.between(lundi, jour))).scalars():
                scores.setdefault(s.joueur_id, {})[s.jour] = s.points
            lignes = [{"nom": m.pseudo, "moi": m.id == j.id, "jour": scores.get(m.id, {}).get(jour),
                       "semaine": sum(scores.get(m.id, {}).values())} for m in joueurs]
            # Le classement du jour d'abord, puis la semaine pour ceux qui n'ont pas encore joué
            def place(x):
                return (-1 if x["jour"] is None else x["jour"], x["semaine"] if x["jour"] is None else 0)
            lignes.sort(key=lambda x: (place(x), x["semaine"]), reverse=True)
            for x in lignes:
                x["rang"] = "–" if x["jour"] is None else 1 + sum(place(y) > place(x) for y in lignes)
            resultat.append({"code": g.code, "nom": g.nom, "joueurs": lignes})
        return {"groupes": resultat}

    @api.post("/effacer")
    def effacer():
        # Efface le joueur, ses scores et sa place dans les groupes
        j = joueur_connu(corps())
        db.session.execute(db.delete(ScoreDefi).filter_by(joueur_id=j.id))
        db.session.execute(db.delete(Membre).filter_by(joueur_id=j.id))
        supprimer_groupes_vides()
        db.session.delete(j)
        db.session.commit()
        return {}

    app.register_blueprint(api)
