import os
import secrets
import string
from datetime import datetime, timezone
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, flash, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_wtf import FlaskForm
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from wtforms import StringField, PasswordField, SelectField, TextAreaField, BooleanField
from wtforms.validators import DataRequired, Length, Optional, Email, Regexp

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()

ROLES = {
    "hq_admin": "Headquarters Administrator",
    "personnel": "Personnel Manager",
    "public_affairs": "Public Affairs",
    "discipline": "Discipline Manager",
    "staff": "General Staff",
}
RANKS = [
    "Recruit", "Private", "Private First Class", "Specialist", "Corporal",
    "Sergeant", "Staff Sergeant", "Sergeant First Class", "Master Sergeant",
    "First Sergeant", "Sergeant Major", "Command Sergeant Major",
    "Second Lieutenant", "First Lieutenant", "Captain", "Major",
    "Lieutenant Colonel", "Colonel", "Brigadier General", "Major General",
    "Lieutenant General", "General"
]

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    display_name = db.Column(db.String(120), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(32), nullable=False, default="staff")
    active = db.Column(db.Boolean, default=True, nullable=False)
    must_change_password = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    def set_password(self, value):
        self.password_hash = generate_password_hash(value)
    def check_password(self, value):
        return check_password_hash(self.password_hash, value)

class Enlistment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(20), unique=True, nullable=False)
    full_name = db.Column(db.String(140), nullable=False)
    email = db.Column(db.String(180), nullable=False)
    contact = db.Column(db.String(60))
    desired_career = db.Column(db.String(100))
    statement = db.Column(db.Text)
    status = db.Column(db.String(30), default="Received", nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

class Personnel(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    service_number = db.Column(db.String(24), unique=True, nullable=False)
    full_name = db.Column(db.String(140), nullable=False)
    rank = db.Column(db.String(60), nullable=False, default="Recruit")
    unit = db.Column(db.String(120))
    position = db.Column(db.String(120))
    status = db.Column(db.String(30), default="Active")
    public_profile = db.Column(db.Boolean, default=True)
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

class DisciplineCase(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    case_number = db.Column(db.String(24), unique=True, nullable=False)
    personnel_id = db.Column(db.Integer, db.ForeignKey("personnel.id"), nullable=False)
    category = db.Column(db.String(100), nullable=False)
    summary = db.Column(db.Text, nullable=False)
    action_taken = db.Column(db.Text)
    status = db.Column(db.String(30), default="Open")
    created_by = db.Column(db.String(80), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    person = db.relationship("Personnel")

class CareerPosting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    unit = db.Column(db.String(120))
    description = db.Column(db.Text, nullable=False)
    requirements = db.Column(db.Text)
    active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

class PressRelease(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    summary = db.Column(db.String(300))
    body = db.Column(db.Text, nullable=False)
    published = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

class Leadership(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    office = db.Column(db.String(120), nullable=False)
    name = db.Column(db.String(140), nullable=False)
    rank_title = db.Column(db.String(120))
    sort_order = db.Column(db.Integer, default=0)

class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    actor = db.Column(db.String(80), nullable=False)
    action = db.Column(db.String(180), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

class BasicForm(FlaskForm):
    pass

def create_app(test_config=None):
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY") or secrets.token_hex(32)
    database_url = os.getenv("DATABASE_URL", "sqlite:///dcng.db")
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql+pg8000://", 1)
    elif database_url.startswith("postgresql://"):
        database_url = database_url.replace("postgresql://", "postgresql+pg8000://", 1)
    app.config["SQLALCHEMY_DATABASE_URI"] = database_url
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = os.getenv("COOKIE_SECURE", "true").lower() == "true"
    app.config["PERMANENT_SESSION_LIFETIME"] = 3600
    if test_config:
        app.config.update(test_config)
    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "login"
    login_manager.login_message = "Please sign in to access the staff workspace."
    csrf.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    def roles_required(*allowed):
        def decorator(fn):
            @wraps(fn)
            @login_required
            def wrapped(*args, **kwargs):
                if not current_user.active or current_user.role not in allowed:
                    abort(403)
                return fn(*args, **kwargs)
            return wrapped
        return decorator

    def log_action(action):
        db.session.add(AuditLog(actor=current_user.username, action=action))
        db.session.commit()

    @app.context_processor
    def inject_globals():
        return {"site_name": "D.C. National Guard", "roles": ROLES}

    @app.cli.command("init-db")
    def init_db():
        db.create_all()
        admin_name = os.getenv("BOOTSTRAP_ADMIN_USER", "").strip()
        admin_password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "")
        if admin_name and admin_password and not User.query.filter_by(username=admin_name).first():
            admin = User(username=admin_name, display_name="Headquarters Administrator", role="hq_admin", must_change_password=True)
            admin.set_password(admin_password)
            db.session.add(admin)
            db.session.commit()
            print("Initial HQ administrator created.")
        print("Database initialized.")

    @app.get("/")
    def home():
        releases = PressRelease.query.filter_by(published=True).order_by(PressRelease.created_at.desc()).limit(3).all()
        careers = CareerPosting.query.filter_by(active=True).order_by(CareerPosting.created_at.desc()).limit(3).all()
        return render_template("home.html", releases=releases, careers=careers)

    @app.route("/enlist", methods=["GET", "POST"])
    def enlist():
        if request.method == "POST":
            name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip()
            if not name or not email:
                flash("Name and email are required.", "error")
            else:
                ref = "DC-" + secrets.token_hex(4).upper()
                item = Enlistment(reference=ref, full_name=name[:140], email=email[:180],
                    contact=request.form.get("contact", "")[:60],
                    desired_career=request.form.get("desired_career", "")[:100],
                    statement=request.form.get("statement", "")[:2000])
                db.session.add(item)
                db.session.commit()
                flash("Your interest form was received. Reference: " + ref, "success")
                return redirect(url_for("enlist"))
        return render_template("enlist.html")

    @app.get("/careers")
    def careers():
        items = CareerPosting.query.filter_by(active=True).order_by(CareerPosting.created_at.desc()).all()
        return render_template("careers.html", items=items)

    @app.get("/press")
    def press():
        items = PressRelease.query.filter_by(published=True).order_by(PressRelease.created_at.desc()).all()
        return render_template("press.html", items=items)

    @app.get("/press/<int:item_id>")
    def press_detail(item_id):
        item = PressRelease.query.filter_by(id=item_id, published=True).first_or_404()
        return render_template("press_detail.html", item=item)

    @app.get("/leadership")
    def leadership():
        leaders = Leadership.query.order_by(Leadership.sort_order, Leadership.office).all()
        return render_template("leadership.html", leaders=leaders)

    @app.get("/personnel")
    def personnel():
        term = request.args.get("q", "").strip()
        query = Personnel.query.filter_by(public_profile=True, status="Active")
        if term:
            query = query.filter(db.or_(Personnel.full_name.ilike(f"%{term}%"),
                Personnel.service_number.ilike(f"%{term}%"), Personnel.unit.ilike(f"%{term}%")))
        people = query.order_by(Personnel.rank, Personnel.full_name).limit(100).all()
        return render_template("personnel.html", people=people, term=term)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            user = User.query.filter_by(username=request.form.get("username", "").strip()).first()
            if user and user.active and user.check_password(request.form.get("password", "")):
                login_user(user)
                if user.must_change_password:
                    return redirect(url_for("change_password"))
                return redirect(url_for("dashboard"))
            flash("Invalid credentials or inactive account.", "error")
        return render_template("login.html")

    @app.post("/logout")
    @login_required
    def logout():
        logout_user()
        flash("You have signed out.", "success")
        return redirect(url_for("home"))

    @app.route("/change-password", methods=["GET", "POST"])
    @login_required
    def change_password():
        if request.method == "POST":
            password = request.form.get("password", "")
            confirm = request.form.get("confirm", "")
            if len(password) < 12:
                flash("Use at least 12 characters.", "error")
            elif password != confirm:
                flash("Passwords do not match.", "error")
            else:
                current_user.set_password(password)
                current_user.must_change_password = False
                db.session.commit()
                flash("Password updated.", "success")
                return redirect(url_for("dashboard"))
        return render_template("change_password.html")

    @app.get("/dashboard")
    @roles_required(*ROLES.keys())
    def dashboard():
        return render_template("dashboard.html",
            applications=Enlistment.query.count(), people=Personnel.query.count(),
            open_cases=DisciplineCase.query.filter_by(status="Open").count(),
            staff_count=User.query.count())

    @app.route("/staff/applications", methods=["GET", "POST"])
    @roles_required("hq_admin", "personnel")
    def staff_applications():
        if request.method == "POST":
            if request.form.get("action") == "add":
                name = request.form.get("full_name", "").strip()
                email = request.form.get("email", "").strip()
                if not name or not email:
                    flash("Name and email are required to add an enlistment record.", "error")
                else:
                    ref = "DC-" + secrets.token_hex(4).upper()
                    item = Enlistment(reference=ref, full_name=name[:140], email=email[:180],
                        contact=request.form.get("contact", "")[:60],
                        desired_career=request.form.get("desired_career", "")[:100],
                        statement=request.form.get("statement", "")[:2000],
                        status=request.form.get("status", "Received"))
                    db.session.add(item)
                    db.session.commit()
                    log_action("Manually added enlistment record " + item.reference)
                    flash("Enlistment record added: " + ref, "success")
                return redirect(url_for("staff_applications"))
            item = Enlistment.query.get_or_404(request.form.get("id", type=int))
            item.status = request.form.get("status", "Received")
            db.session.commit()
            log_action("Updated enlistment " + item.reference)
            flash("Application status updated.", "success")
            return redirect(url_for("staff_applications"))
        items = Enlistment.query.order_by(Enlistment.created_at.desc()).all()
        return render_template("applications.html", items=items)

    @app.route("/staff/personnel", methods=["GET", "POST"])
    @roles_required("hq_admin", "personnel")
    def staff_personnel():
        if request.method == "POST":
            person_id = request.form.get("id", type=int)
            person = db.session.get(Personnel, person_id) if person_id else None
            if not person:
                person = Personnel(service_number=request.form.get("service_number", "").strip())
                db.session.add(person)
            person.full_name = request.form.get("full_name", "").strip()
            person.rank = request.form.get("rank", "Recruit")
            person.unit = request.form.get("unit", "").strip()
            person.position = request.form.get("position", "").strip()
            person.status = request.form.get("status", "Active")
            person.public_profile = bool(request.form.get("public_profile"))
            try:
                db.session.commit()
                log_action("Saved personnel record " + person.service_number)
                flash("Personnel record saved.", "success")
            except Exception:
                db.session.rollback()
                flash("Could not save record. Check that the service number is unique.", "error")
            return redirect(url_for("staff_personnel"))
        people = Personnel.query.order_by(Personnel.full_name).all()
        return render_template("staff_personnel.html", people=people, ranks=RANKS)

    @app.post("/staff/personnel/<int:person_id>/rank")
    @roles_required("hq_admin", "personnel")
    def update_rank(person_id):
        person = Personnel.query.get_or_404(person_id)
        rank = request.form.get("rank", "")
        if rank not in RANKS:
            abort(400)
        person.rank = rank
        db.session.commit()
        log_action("Changed rank for " + person.service_number)
        flash("Rank updated.", "success")
        return redirect(url_for("staff_personnel"))

    @app.route("/staff/discipline", methods=["GET", "POST"])
    @roles_required("hq_admin", "discipline")
    def discipline():
        if request.method == "POST":
            person = Personnel.query.get_or_404(request.form.get("personnel_id", type=int))
            case = DisciplineCase(case_number="DCG-" + secrets.token_hex(3).upper(),
                personnel_id=person.id, category=request.form.get("category", "")[:100],
                summary=request.form.get("summary", "")[:4000],
                action_taken=request.form.get("action_taken", "")[:2000],
                created_by=current_user.username)
            db.session.add(case)
            db.session.commit()
            log_action("Opened discipline case " + case.case_number)
            flash("Disciplinary case created.", "success")
            return redirect(url_for("discipline"))
        cases = DisciplineCase.query.order_by(DisciplineCase.created_at.desc()).all()
        people = Personnel.query.order_by(Personnel.full_name).all()
        return render_template("discipline.html", cases=cases, people=people)

    @app.post("/staff/discipline/<int:case_id>")
    @roles_required("hq_admin", "discipline")
    def update_case(case_id):
        case = DisciplineCase.query.get_or_404(case_id)
        case.status = request.form.get("status", "Open")
        case.action_taken = request.form.get("action_taken", "")[:2000]
        db.session.commit()
        log_action("Updated discipline case " + case.case_number)
        return redirect(url_for("discipline"))

    @app.route("/staff/careers", methods=["GET", "POST"])
    @roles_required("hq_admin", "public_affairs")
    def staff_careers():
        if request.method == "POST":
            db.session.add(CareerPosting(title=request.form.get("title", "")[:160],
                unit=request.form.get("unit", "")[:120], description=request.form.get("description", "")[:4000],
                requirements=request.form.get("requirements", "")[:2000],
                active=bool(request.form.get("active"))))
            db.session.commit()
            log_action("Created career posting")
            flash("Career posting saved.", "success")
            return redirect(url_for("staff_careers"))
        items = CareerPosting.query.order_by(CareerPosting.created_at.desc()).all()
        return render_template("staff_careers.html", items=items)

    @app.post("/staff/careers/<int:item_id>/toggle")
    @roles_required("hq_admin", "public_affairs")
    def toggle_career(item_id):
        item = CareerPosting.query.get_or_404(item_id)
        item.active = not item.active
        db.session.commit()
        log_action("Changed career posting visibility")
        return redirect(url_for("staff_careers"))

    @app.route("/staff/press", methods=["GET", "POST"])
    @roles_required("hq_admin", "public_affairs")
    def staff_press():
        if request.method == "POST":
            db.session.add(PressRelease(title=request.form.get("title", "")[:180],
                summary=request.form.get("summary", "")[:300],
                body=request.form.get("body", "")[:8000], published=bool(request.form.get("published"))))
            db.session.commit()
            log_action("Created press release")
            flash("Press release saved.", "success")
            return redirect(url_for("staff_press"))
        items = PressRelease.query.order_by(PressRelease.created_at.desc()).all()
        return render_template("staff_press.html", items=items)

    @app.post("/staff/press/<int:item_id>/toggle")
    @roles_required("hq_admin", "public_affairs")
    def toggle_press(item_id):
        item = PressRelease.query.get_or_404(item_id)
        item.published = not item.published
        db.session.commit()
        log_action("Changed press release publication status")
        return redirect(url_for("staff_press"))

    @app.route("/hq/staff", methods=["GET", "POST"])
    @roles_required("hq_admin")
    def manage_staff():
        generated_password = None
        if request.method == "POST":
            username = request.form.get("username", "").strip().lower()
            display_name = request.form.get("display_name", "").strip()
            role = request.form.get("role", "staff")
            if not username or not display_name or role not in ROLES:
                flash("Complete all fields and select a valid role.", "error")
            elif User.query.filter_by(username=username).first():
                flash("That username already exists.", "error")
            else:
                alphabet = string.ascii_letters + string.digits + "!@#$%_-"
                generated_password = "".join(secrets.choice(alphabet) for _ in range(18))
                user = User(username=username, display_name=display_name, role=role, must_change_password=True)
                user.set_password(generated_password)
                db.session.add(user)
                db.session.commit()
                log_action("Created staff login " + username + " (" + role + ")")
                flash("Staff account created. Copy the temporary password now; it will not be shown again.", "success")
        users = User.query.order_by(User.username).all()
        return render_template("users.html", users=users, generated_password=generated_password)

    @app.post("/hq/staff/<int:user_id>/status")
    @roles_required("hq_admin")
    def staff_status(user_id):
        user = User.query.get_or_404(user_id)
        if user.id == current_user.id:
            flash("You cannot deactivate your own account.", "error")
        else:
            user.active = not user.active
            db.session.commit()
            log_action("Changed staff account status for " + user.username)
        return redirect(url_for("manage_staff"))

    @app.post("/hq/staff/<int:user_id>/role")
    @roles_required("hq_admin")
    def staff_role(user_id):
        user = User.query.get_or_404(user_id)
        role = request.form.get("role", "")
        if role not in ROLES:
            abort(400)
        if user.id == current_user.id and role != "hq_admin":
            flash("You cannot remove your own HQ administrator role.", "error")
        else:
            user.role = role
            db.session.commit()
            log_action("Changed staff role for " + user.username)
        return redirect(url_for("manage_staff"))

    @app.get("/hq/audit")
    @roles_required("hq_admin")
    def audit():
        entries = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(200).all()
        return render_template("audit.html", entries=entries)

    @app.route("/hq/leadership", methods=["GET", "POST"])
    @roles_required("hq_admin")
    def manage_leadership():
        if request.method == "POST":
            db.session.add(Leadership(office=request.form.get("office", "")[:120],
                name=request.form.get("name", "")[:140], rank_title=request.form.get("rank_title", "")[:120],
                sort_order=request.form.get("sort_order", 0, type=int)))
            db.session.commit()
            log_action("Updated leadership directory")
            return redirect(url_for("manage_leadership"))
        leaders = Leadership.query.order_by(Leadership.sort_order).all()
        return render_template("manage_leadership.html", leaders=leaders)

    @app.post("/hq/leadership/<int:item_id>/delete")
    @roles_required("hq_admin")
    def delete_leader(item_id):
        item = Leadership.query.get_or_404(item_id)
        db.session.delete(item)
        db.session.commit()
        log_action("Removed leadership directory entry")
        return redirect(url_for("manage_leadership"))

    @app.errorhandler(403)
    def forbidden(_):
        return render_template("error.html", code=403, message="Your staff role does not have permission to view this area."), 403

    @app.errorhandler(404)
    def not_found(_):
        return render_template("error.html", code=404, message="The page you requested could not be found."), 404

    return app

app = create_app()
