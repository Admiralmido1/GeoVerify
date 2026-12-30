\
import os, io, uuid
from datetime import datetime
import qrcode
from flask import Flask, render_template, request, redirect, url_for, flash, send_file, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_wtf import FlaskForm, CSRFProtect
from wtforms import StringField, PasswordField, SubmitField, TextAreaField, DateField, DecimalField
from wtforms.validators import DataRequired, Length, Optional, NumberRange
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("GEOVERIFY_SECRET", "CHANGE_THIS_SECRET_BEFORE_PUBLICATION")
db_path = os.environ.get("GEOVERIFY_DB_PATH", os.path.join(BASE_DIR, "geoverify_v2.db"))
database_url = os.environ.get("DATABASE_URL")
if database_url and database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = database_url or ("sqlite:///" + db_path)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("GEOVERIFY_HTTPS", "0") == "1"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
db = SQLAlchemy(app)
csrf = CSRFProtect(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"

class Admin(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    def set_password(self, password): self.password_hash = generate_password_hash(password)
    def check_password(self, password): return check_password_hash(self.password_hash, password)

class Contract(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    token = db.Column(db.String(36), unique=True, nullable=False, index=True)
    contract_number = db.Column(db.String(120), nullable=False)
    contract_date = db.Column(db.Date, nullable=False)
    city = db.Column(db.String(100), nullable=False, default="Agadir")
    client_name = db.Column(db.Text, nullable=False)
    engineer_name = db.Column(db.String(180), nullable=False)
    land_reference = db.Column(db.String(240), nullable=False)
    prestation = db.Column(db.String(300), nullable=False)
    surface_m2 = db.Column(db.Numeric(14, 2), nullable=True)
    status = db.Column(db.String(30), nullable=False, default="VALIDE (EN EXÉCUTION)")
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

class Complaint(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    contract_id = db.Column(db.Integer, db.ForeignKey("contract.id"), nullable=False)
    sender = db.Column(db.String(160), nullable=False)
    email = db.Column(db.String(160), nullable=True)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    contract = db.relationship("Contract", backref="complaints")

@login_manager.user_loader
def load_user(user_id): return db.session.get(Admin, int(user_id))

class LoginForm(FlaskForm):
    username = StringField("Identifiant", validators=[DataRequired(), Length(max=80)])
    password = PasswordField("Mot de passe", validators=[DataRequired()])
    submit = SubmitField("Se connecter")

class ContractForm(FlaskForm):
    contract_number = StringField("Numéro du contrat", validators=[DataRequired(), Length(max=120)])
    contract_date = DateField("Date du contrat", validators=[DataRequired()], format="%Y-%m-%d")
    city = StringField("Lieu d'établissement", validators=[DataRequired(), Length(max=100)])
    client_name = TextAreaField("Maître(s) d'ouvrage (Client(s)) – un client par ligne", validators=[DataRequired(), Length(max=3000)])
    engineer_name = StringField("Maître d'œuvre (Ingénieur Géomètre Topographe)", validators=[DataRequired(), Length(max=180)])
    land_reference = StringField("Référence foncière", validators=[DataRequired(), Length(max=240)])
    prestation = StringField("Prestation", validators=[DataRequired(), Length(max=300)])
    surface_m2 = DecimalField("Superficie (m²)", validators=[Optional(), NumberRange(min=0)], places=2)
    status = StringField("Statut affiché", validators=[DataRequired(), Length(max=30)])
    notes = TextAreaField("Observations complémentaires", validators=[Optional(), Length(max=3000)])
    submit = SubmitField("Enregistrer le contrat et générer le QR")

class ComplaintForm(FlaskForm):
    sender = StringField("Votre nom", validators=[DataRequired(), Length(max=160)])
    email = StringField("E-mail (facultatif)", validators=[Optional(), Length(max=160)])
    message = TextAreaField("Votre question ou réclamation", validators=[DataRequired(), Length(min=5, max=3000)])
    submit = SubmitField("Envoyer la réclamation")

def base_url():
    return os.environ.get("GEOVERIFY_PUBLIC_URL", request.url_root.rstrip("/")).rstrip("/")

@app.template_filter("date_fr_long")
def date_fr_long(value):
    if not value:
        return ""
    jours = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
    mois = ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre"]
    return f"{jours[value.weekday()]} {value.day} {mois[value.month - 1]} {value.year}"

@app.context_processor
def globals_for_templates():
    return {
        "brand_name": os.environ.get("GEOVERIFY_BRAND", "GeoVerify"),
        "status_display": {
            "VALIDE (EN EXÉCUTION)": "Validé (En Exécution)",
            "TERMINÉ": "Terminé",
            "SUSPENDU": "Suspendu",
            "ANNULÉ": "Annulé",
        }
    }

@app.route("/")
def home():
    return redirect(url_for("dashboard")) if current_user.is_authenticated else render_template("home.html")

@app.route("/login", methods=["GET","POST"])
def login():
    form=LoginForm()
    if form.validate_on_submit():
        admin=Admin.query.filter_by(username=form.username.data.strip()).first()
        if admin and admin.check_password(form.password.data):
            login_user(admin); return redirect(url_for("dashboard"))
        flash("Identifiant ou mot de passe incorrect.", "danger")
    return render_template("login.html", form=form)

@app.route("/logout")
@login_required
def logout():
    logout_user(); return redirect(url_for("home"))

@app.route("/admin")
@login_required
def dashboard():
    return render_template("dashboard.html", contracts=Contract.query.order_by(Contract.created_at.desc()).all())

@app.route("/admin/contract/new", methods=["GET","POST"])
@login_required
def new_contract():
    form=ContractForm()
    if request.method=="GET":
        form.city.data="Agadir"
        form.status.data="VALIDE (EN EXÉCUTION)"
    if form.validate_on_submit():
        c=Contract(token=str(uuid.uuid4()), contract_number=form.contract_number.data.strip(),
            contract_date=form.contract_date.data, city=form.city.data.strip(),
            client_name="\n".join(line.strip() for line in form.client_name.data.splitlines() if line.strip()), engineer_name=form.engineer_name.data.strip(),
            land_reference=form.land_reference.data.strip(), prestation=form.prestation.data.strip(),
            surface_m2=form.surface_m2.data, status=form.status.data.strip(),
            notes=(form.notes.data or "").strip())
        db.session.add(c); db.session.commit()
        flash("Contrat enregistré et QR créé.", "success")
        return redirect(url_for("contract_detail", contract_id=c.id))
    return render_template("contract_form.html", form=form)

@app.route("/admin/contract/<int:contract_id>")
@login_required
def contract_detail(contract_id):
    c=db.get_or_404(Contract, contract_id)
    return render_template("contract_detail.html", c=c, verify_url=base_url()+url_for("verify", token=c.token))

@app.route("/admin/contract/<int:contract_id>/status", methods=["POST"])
@login_required
def set_status(contract_id):
    c=db.get_or_404(Contract, contract_id)
    value=request.form.get("status","")
    if value not in ("VALIDE (EN EXÉCUTION)", "TERMINÉ", "SUSPENDU", "ANNULÉ"): abort(400)
    c.status=value; db.session.commit()
    flash("Statut mis à jour.", "success")
    return redirect(url_for("contract_detail", contract_id=c.id))

@app.route("/admin/contract/<int:contract_id>/qr.png")
@login_required
def qr_png(contract_id):
    c=db.get_or_404(Contract, contract_id)
    qr=qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=3)
    qr.add_data(base_url()+url_for("verify", token=c.token)); qr.make(fit=True)
    image=qr.make_image(fill_color="black", back_color="white")
    out=io.BytesIO(); image.save(out, format="PNG"); out.seek(0)
    return send_file(out, mimetype="image/png", as_attachment=True, download_name="QR_LAHOUCINE EL HADIM.png")

@app.route("/verify/<token>")
def verify(token):
    c=Contract.query.filter_by(token=token).first()
    if not c: return render_template("verify.html", c=None), 404
    return render_template("verify.html", c=c)

@app.route("/verify/<token>/complaint", methods=["GET","POST"])
def complaint(token):
    c=Contract.query.filter_by(token=token).first_or_404()
    form=ComplaintForm()
    if form.validate_on_submit():
        item=Complaint(contract_id=c.id, sender=form.sender.data.strip(),
            email=(form.email.data or "").strip(), message=form.message.data.strip())
        db.session.add(item); db.session.commit()
        return render_template("complaint_sent.html", c=c)
    return render_template("complaint.html", c=c, form=form)

@app.route("/admin/complaints")
@login_required
def complaints():
    items=Complaint.query.order_by(Complaint.created_at.desc()).all()
    return render_template("complaints.html", items=items)

@app.cli.command("init-db")
def init_db():
    db.create_all()
    username=os.environ.get("GEOVERIFY_ADMIN_USER")
    password=os.environ.get("GEOVERIFY_ADMIN_PASSWORD")
    if username and password and not Admin.query.filter_by(username=username).first():
        a=Admin(username=username); a.set_password(password); db.session.add(a); db.session.commit()
        print("Administrateur initial créé.")
    else: print("Base initialisée. Vérifiez les variables GEOVERIFY_ADMIN_USER/PASSWORD.")

# Initialisation automatique au démarrage (utile sur Render Free, sans commande Shell).
# À utiliser sur une base neuve. create_all ne remplace pas une migration de schéma existant.
with app.app_context():
    db.create_all()
    initial_user = os.environ.get("GEOVERIFY_ADMIN_USER")
    initial_password = os.environ.get("GEOVERIFY_ADMIN_PASSWORD")
    if initial_user and initial_password and not Admin.query.filter_by(username=initial_user).first():
        initial_admin = Admin(username=initial_user)
        initial_admin.set_password(initial_password)
        db.session.add(initial_admin)
        db.session.commit()

if __name__=="__main__":
    from waitress import serve
    serve(app, host="127.0.0.1", port=5000)
