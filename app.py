import hashlib
import os
import random
import re
import sys
import uuid
from datetime import timedelta
from functools import wraps
from urllib.parse import urlparse

from flask import (Flask, render_template, request, jsonify, redirect,
                   url_for, flash, session, abort, Response)
from flask_limiter import Limiter
from flask_login import (LoginManager, login_user, logout_user,
                         login_required, current_user)
from flask_wtf.csrf import CSRFProtect, CSRFError
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from sqlalchemy import func, cast, Float
from sqlalchemy.engine import URL
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import generate_password_hash, check_password_hash

from data import QUIZ_QUESTIONS, MYTH_FACTS, STORIES, STORY_POINTS
from emailer import send_email
from images import process_avatar
from models import db, User, Score, utcnow

app = Flask(__name__)

# ---------- Config (every secret comes from the environment, never from code) ----------
IS_HTTPS = os.environ.get("HTTPS") == "1"
PRODUCTION = IS_HTTPS or os.environ.get("APP_ENV") == "production"

WEAK_KEYS = {"", "change-me", "dev-only-insecure-key", "change-this-secret-key-in-production"}
SECRET_KEY = os.environ.get("SECRET_KEY", "")
if SECRET_KEY in WEAK_KEYS or len(SECRET_KEY) < 32:
    if PRODUCTION:
        sys.exit("FATAL: set SECRET_KEY to a random value of at least 32 characters "
                 "(python -c \"import secrets; print(secrets.token_hex(32))\").")
    print("WARNING: using an insecure development SECRET_KEY. Never deploy like this.")
    SECRET_KEY = SECRET_KEY if len(SECRET_KEY) >= 8 and SECRET_KEY not in WEAK_KEYS else "dev-only-insecure-key"
app.config["SECRET_KEY"] = SECRET_KEY


def database_config():
    """Turso (libSQL) when TURSO_* are set, otherwise a local SQLite file for development."""
    turso_url = os.environ.get("TURSO_DATABASE_URL", "").strip()
    if turso_url:
        token = os.environ.get("TURSO_AUTH_TOKEN", "").strip()
        if not token:
            sys.exit("FATAL: TURSO_AUTH_TOKEN is required when TURSO_DATABASE_URL is set.")
        host = re.sub(r"^(libsql|https|wss)://", "", turso_url).strip("/")
        # The URL object keeps the token out of any string we might log.
        url = URL.create("sqlite+libsql", host=host, query={"secure": "true", "authToken": token})
        return url, {"pool_pre_ping": True, "pool_recycle": 240}
    return os.environ.get("DATABASE_URL", "sqlite:///users.db"), {}


_db_uri, _db_opts = database_config()
app.config["SQLALCHEMY_DATABASE_URI"] = _db_uri
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = _db_opts
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

IS_HTTPS = os.environ.get("HTTPS") == "1"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = IS_HTTPS
if IS_HTTPS:  # __Host- cookies can only be set by this exact host over HTTPS
    app.config["SESSION_COOKIE_NAME"] = "__Host-session"
    app.config["REMEMBER_COOKIE_NAME"] = "__Host-remember"
app.config["REMEMBER_COOKIE_HTTPONLY"] = True
app.config["REMEMBER_COOKIE_SAMESITE"] = "Lax"
app.config["REMEMBER_COOKIE_SECURE"] = IS_HTTPS
app.config["REMEMBER_COOKIE_DURATION"] = timedelta(days=14)
app.config["WTF_CSRF_TIME_LIMIT"] = None  # token lasts as long as the session

# Behind Cloudflare Tunnel / a reverse proxy, trust X-Forwarded-* headers.
TRUST_PROXY = os.environ.get("TRUST_PROXY") == "1"
if TRUST_PROXY:
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

SITE_URL = os.environ.get("SITE_URL", "").rstrip("/")  # e.g. https://equaledu.example.com

UPLOAD_FOLDER = os.path.join(app.root_path, "static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
MAX_AVATAR_SIZE = 2 * 1024 * 1024  # 2 MB
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = MAX_AVATAR_SIZE
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

VERIFY_MAX_AGE = 60 * 60 * 24   # verification links last 24 hours
RESET_MAX_AGE = 60 * 60         # password reset links last 1 hour
RESEND_COOLDOWN = 60            # seconds between verification emails

# ---------- Extensions ----------
db.init_app(app)
csrf = CSRFProtect(app)


def client_ip():
    """Real visitor IP. Only trust Cloudflare's header when explicitly enabled."""
    if os.environ.get("TRUST_CLOUDFLARE") == "1":
        ip = request.headers.get("CF-Connecting-IP")
        if ip:
            return ip
    return request.remote_addr or "unknown"


limiter = Limiter(key_func=client_ip, app=app, default_limits=[], storage_uri="memory://")

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.session_protection = "strong"
login_manager.login_view = "login"
login_manager.login_message = "Please log in to access this page."
login_manager.login_message_category = "warning"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


@login_manager.unauthorized_handler
def unauthorized():
    if request.path.startswith("/api/"):
        return jsonify(error="login_required"), 401
    flash(login_manager.login_message, "warning")
    return redirect(url_for("login", next=request.path))


serializer = URLSafeTimedSerializer(app.config["SECRET_KEY"])
DUMMY_HASH = generate_password_hash(uuid.uuid4().hex)


# ============================================================
# HELPERS
# ============================================================
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,30}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def is_valid_email(email):
    return bool(EMAIL_RE.match(email)) and len(email) <= 120


def password_problem(pw):
    if len(pw) < 8:
        return "Password must be at least 8 characters."
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        return "Password must contain at least one letter and one number."
    return None


def safe_next(target):
    """Only allow same-site relative paths (prevents open redirects)."""
    if not target or not target.startswith("/") or target.startswith("//") or "\\" in target:
        return None
    parts = urlparse(target)
    if parts.scheme or parts.netloc:
        return None
    return target


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def store_avatar(user, file):
    """Validate + re-encode the upload and keep it in the database. Returns True on success."""
    data = process_avatar(file.stream)
    if not data:
        return False
    user.avatar_data = data
    user.avatar = hashlib.sha256(data).hexdigest()[:12]  # doubles as a cache-busting version
    return True


def site_link(endpoint, **values):
    path = url_for(endpoint, **values)
    return (SITE_URL + path) if SITE_URL else request.url_root.rstrip("/") + path


def send_verification_email(user):
    token = serializer.dumps({"uid": user.id, "email": user.email}, salt="email-verify")
    link = site_link("verify_email", token=token)
    body = (f"Hi {user.username},\n\n"
            f"Welcome to EqualEdu! Please confirm your email address by opening this link "
            f"(valid for 24 hours):\n\n{link}\n\n"
            f"If you didn't create this account, you can ignore this email.\n")
    ok = send_email(user.email, "Verify your EqualEdu email", body)
    user.verification_sent_at = utcnow()
    db.session.commit()
    return ok


def send_reset_email(user):
    token = serializer.dumps({"uid": user.id, "h": user.password_hash[-12:]}, salt="password-reset")
    link = site_link("reset_password", token=token)
    body = (f"Hi {user.username},\n\n"
            f"We received a request to reset your EqualEdu password. Open this link to "
            f"choose a new one (valid for 1 hour, works once):\n\n{link}\n\n"
            f"If you didn't request this, you can safely ignore this email — "
            f"your password will not change.\n")
    return send_email(user.email, "Reset your EqualEdu password", body)


def verified_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            return login_manager.unauthorized()
        if not current_user.email_verified:
            if request.path.startswith("/api/"):
                return jsonify(error="email_not_verified"), 403
            flash("Please verify your email address to use this activity.", "warning")
            return redirect(url_for("verify_notice", next=request.path))
        return f(*args, **kwargs)
    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            return login_manager.unauthorized()
        if not current_user.is_admin:
            return render_template("error.html", code=403,
                                   message="You don't have access to this page."), 403
        return f(*args, **kwargs)
    return wrapper


ACTIVITIES = ("quiz", "myth_fact", "stories")
ACTIVITY_LABELS = {"quiz": "📝 Quiz", "myth_fact": "💡 Myth vs Fact", "stories": "🎭 Stories"}


def best_percent_by_activity(user_id):
    rows = (db.session.query(Score.activity, func.max(cast(Score.score, Float) * 100.0 / Score.total))
            .filter(Score.user_id == user_id, Score.total > 0)
            .group_by(Score.activity).all())
    return {a: round(p) for a, p in rows}


def compute_badges(best):
    badges = []
    if best:
        badges.append(("🌱", "First Steps", "Completed your first activity"))
    if best.get("quiz", 0) >= 80:
        badges.append(("🏅", "Quiz Master", "Scored 80%+ on the Quiz"))
    if best.get("myth_fact", 0) >= 80:
        badges.append(("🔍", "Myth Buster", "Scored 80%+ on Myth vs Fact"))
    if best.get("stories", 0) >= 80:
        badges.append(("🤝", "Ally", "Scored 80%+ on Stories"))
    if all(a in best for a in ACTIVITIES):
        badges.append(("🎓", "Completionist", "Finished all three activities"))
    return badges


@app.context_processor
def inject_globals():
    return {"site_url": SITE_URL or request.url_root.rstrip("/")}


def save_score(activity, score, total):
    entry = Score(user_id=current_user.id, activity=activity, score=score, total=total)
    db.session.add(entry)
    db.session.commit()
    return entry


def json_body():
    return request.get_json(silent=True) or {}


def as_int(value):
    """Strict int (rejects bool/str/None)."""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


# ============================================================
# PUBLIC ROUTES
# ============================================================
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/learn")
def learn():
    return render_template("learn.html")


@app.route("/roles")
def roles():
    return render_template("roles.html")


@app.route("/issues")
def issues():
    return render_template("issues.html")


@app.route("/resources")
def resources():
    return render_template("resources.html")


@app.route("/help")
def help_page():
    return render_template("help.html")


@app.route("/healthz")
def healthz():
    return "ok"


# ============================================================
# AUTH
# ============================================================
@app.route("/register", methods=["GET", "POST"])
@limiter.limit("10 per hour", methods=["POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    next_page = safe_next(request.args.get("next"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")

        if not username or not email or not password:
            flash("All fields are required.", "error")
        elif not USERNAME_RE.match(username):
            flash("Username must be 3-30 characters: letters, numbers, dots, dashes or underscores.", "error")
        elif not is_valid_email(email):
            flash("Please enter a valid email address.", "error")
        elif password_problem(password):
            flash(password_problem(password), "error")
        elif password != confirm:
            flash("Passwords do not match.", "error")
        elif User.query.filter_by(username=username).first():
            flash("Username already taken.", "error")
        elif User.query.filter_by(email=email).first():
            flash("Email already registered.", "error")
        else:
            user = User(username=username, email=email,
                        password_hash=generate_password_hash(password))
            db.session.add(user)
            db.session.commit()
            login_user(user)
            send_verification_email(user)
            flash(f"Welcome, {username}! We sent a verification link to {email}.", "success")
            return redirect(url_for("verify_notice", next=next_page) if next_page else url_for("verify_notice"))

    return render_template("register.html", next_page=next_page)


@app.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute;50 per hour", methods=["POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    next_page = safe_next(request.args.get("next"))

    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")
        remember = bool(request.form.get("remember"))

        user = User.query.filter(
            (User.username == identifier) | (User.email == identifier.lower())
        ).first()

        # Always run one hash check so response time doesn't reveal whether the account exists.
        stored_hash = user.password_hash if user else DUMMY_HASH
        if check_password_hash(stored_hash, password) and user:
            login_user(user, remember=remember)
            flash(f"Welcome back, {user.username}!", "success")
            return redirect(next_page or url_for("index"))
        flash("Invalid username/email or password.", "error")

    return render_template("login.html", next_page=next_page)


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


# ---------- Email verification ----------
@app.route("/verify-notice")
@login_required
def verify_notice():
    if current_user.email_verified:
        return redirect(safe_next(request.args.get("next")) or url_for("index"))
    return render_template("verify_notice.html", next_page=safe_next(request.args.get("next")))


@app.route("/verify/<token>")
def verify_email(token):
    try:
        data = serializer.loads(token, salt="email-verify", max_age=VERIFY_MAX_AGE)
    except SignatureExpired:
        flash("That verification link has expired. Log in and request a new one.", "error")
        return redirect(url_for("verify_notice") if current_user.is_authenticated else url_for("login"))
    except BadSignature:
        flash("That verification link is invalid.", "error")
        return redirect(url_for("index"))

    user = db.session.get(User, data.get("uid"))
    if not user or user.email != data.get("email"):
        flash("That verification link is no longer valid.", "error")
        return redirect(url_for("index"))

    if not user.email_verified:
        user.email_verified = True
        db.session.commit()
    flash("Email verified! You can now use all activities. ✅", "success")
    return redirect(url_for("index") if current_user.is_authenticated else url_for("login"))


@app.route("/resend-verification", methods=["POST"])
@login_required
@limiter.limit("5 per hour")
def resend_verification():
    if current_user.email_verified:
        flash("Your email is already verified.", "success")
        return redirect(url_for("index"))
    last = current_user.verification_sent_at
    if last is not None:
        elapsed = (utcnow().replace(tzinfo=None) - last.replace(tzinfo=None)).total_seconds()
        if elapsed < RESEND_COOLDOWN:
            flash(f"Please wait {int(RESEND_COOLDOWN - elapsed) + 1} seconds before requesting another email.", "warning")
            return redirect(request.referrer or url_for("verify_notice"))
    if send_verification_email(current_user):
        flash(f"Verification email sent to {current_user.email}.", "success")
    else:
        flash("We couldn't send the email right now. Please try again later.", "error")
    return redirect(url_for("verify_notice"))


# ---------- Forgot / reset password ----------
@app.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("5 per hour", methods=["POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first() if is_valid_email(email) else None
        if user:
            send_reset_email(user)
        # Same message either way so attackers can't discover which emails are registered.
        flash("If that email is registered, a password reset link is on its way.", "success")
        return redirect(url_for("login"))
    return render_template("forgot_password.html")


@app.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    try:
        data = serializer.loads(token, salt="password-reset", max_age=RESET_MAX_AGE)
    except SignatureExpired:
        flash("That reset link has expired. Please request a new one.", "error")
        return redirect(url_for("forgot_password"))
    except BadSignature:
        flash("That reset link is invalid.", "error")
        return redirect(url_for("forgot_password"))

    user = db.session.get(User, data.get("uid"))
    # The hash fragment changes once the password is changed, so each link works only once.
    if not user or user.password_hash[-12:] != data.get("h"):
        flash("That reset link has already been used or is no longer valid.", "error")
        return redirect(url_for("forgot_password"))

    if request.method == "POST":
        new_password = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")
        if password_problem(new_password):
            flash(password_problem(new_password), "error")
        elif new_password != confirm:
            flash("Passwords do not match.", "error")
        else:
            user.password_hash = generate_password_hash(new_password)
            user.email_verified = True  # they just proved they own this inbox
            db.session.commit()
            flash("Password updated! Please log in with your new password. 🔒", "success")
            return redirect(url_for("login"))

    return render_template("reset_password.html", token=token)


# ============================================================
# PROFILE
# ============================================================
@app.route("/profile")
@login_required
def profile():
    scores = (Score.query.filter_by(user_id=current_user.id)
              .order_by(Score.created_at.desc()).all())
    best = best_percent_by_activity(current_user.id)
    attempts = {a: 0 for a in ACTIVITIES}
    for s in scores:
        if s.activity in attempts:
            attempts[s.activity] += 1
    return render_template("profile.html", scores=scores, best=best, attempts=attempts,
                           badges=compute_badges(best), labels=ACTIVITY_LABELS,
                           activities=ACTIVITIES,
                           completed_all=all(a in best for a in ACTIVITIES))


@app.route("/profile/edit", methods=["GET", "POST"])
@login_required
def edit_profile():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        show_lb = bool(request.form.get("show_on_leaderboard"))

        if not username or not email:
            flash("Username and email are required.", "error")
        elif username != current_user.username and not USERNAME_RE.match(username):
            flash("Username must be 3-30 characters: letters, numbers, dots, dashes or underscores.", "error")
        elif not is_valid_email(email):
            flash("Please enter a valid email address.", "error")
        else:
            taken_user = User.query.filter(User.username == username, User.id != current_user.id).first()
            taken_email = User.query.filter(User.email == email, User.id != current_user.id).first()
            if taken_user:
                flash("Username already taken.", "error")
            elif taken_email:
                flash("Email already registered.", "error")
            else:
                email_changed = email != current_user.email
                current_user.username = username
                current_user.email = email
                current_user.show_on_leaderboard = show_lb
                if email_changed:
                    current_user.email_verified = False
                db.session.commit()
                if email_changed:
                    send_verification_email(current_user)
                    flash("Profile updated. We sent a verification link to your new email address.", "success")
                    return redirect(url_for("verify_notice"))
                flash("Profile updated successfully! ✨", "success")
                return redirect(url_for("profile"))

    return render_template("edit_profile.html")


@app.route("/profile/settings", methods=["GET", "POST"])
@login_required
def settings():
    if request.method == "POST":
        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not check_password_hash(current_user.password_hash, current_password):
            flash("Current password is incorrect.", "error")
        elif password_problem(new_password):
            flash(password_problem(new_password), "error")
        elif new_password != confirm_password:
            flash("New passwords do not match.", "error")
        else:
            current_user.password_hash = generate_password_hash(new_password)
            db.session.commit()
            flash("Password changed successfully! 🔒", "success")
            return redirect(url_for("profile"))

    return render_template("settings.html")


@app.route("/profile/update-avatar", methods=["POST"])
@login_required
def update_avatar():
    file = request.files.get("avatar")
    if not file or file.filename == "":
        flash("No file selected.", "error")
        return redirect(url_for("edit_profile"))
    if not allowed_file(file.filename):
        flash("Only PNG, JPG, JPEG, GIF, or WEBP images are allowed.", "error")
        return redirect(url_for("edit_profile"))
    if not store_avatar(current_user, file):
        flash("That file isn't a valid image. Please choose another one.", "error")
        return redirect(url_for("edit_profile"))
    db.session.commit()
    flash("Profile picture updated! ✨", "success")
    return redirect(url_for("edit_profile"))


@app.route("/profile/remove-avatar", methods=["POST"])
@login_required
def remove_avatar():
    current_user.avatar = "default.svg"
    current_user.avatar_data = None
    db.session.commit()
    flash("Profile picture removed.", "success")
    return redirect(url_for("edit_profile"))


@app.route("/avatar/<int:user_id>")
def avatar(user_id):
    user = db.session.get(User, user_id)
    if not user or not user.avatar_data:
        abort(404)
    resp = Response(user.avatar_data, mimetype="image/png")
    resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"  # URL changes with ?v=
    return resp


# ============================================================
# ACTIVITY PAGES (login + verified email required)
# ============================================================
@app.route("/quiz")
@verified_required
def quiz():
    return render_template("quiz.html", total=len(QUIZ_QUESTIONS))


@app.route("/myth-fact")
@verified_required
def myth_fact():
    session["mf"] = {"answers": {}}
    items = [{"id": i, "statement": m["statement"]} for i, m in enumerate(MYTH_FACTS)]
    return render_template("myth_fact.html", items=items)


@app.route("/stories")
@verified_required
def stories():
    """Options are shuffled; the correct/best choices are never sent to the browser."""
    session["stories"] = {"answers": {}}
    safe_stories = []
    for s in STORIES:
        opts = [{"oid": i, "text": o["text"]} for i, o in enumerate(s["options"])]
        random.shuffle(opts)
        safe_stories.append({"id": s["id"], "category": s["category"],
                             "situation": s["situation"], "options": opts})
    return render_template("stories.html", stories=safe_stories,
                           max_points=len(STORIES) * max(STORY_POINTS.values()))


# ============================================================
# ACTIVITY APIs (scores are computed on the server, never trusted from the browser)
# ============================================================
@app.route("/api/quiz")
@verified_required
def api_quiz():
    order = list(range(len(QUIZ_QUESTIONS)))
    random.shuffle(order)
    session["quiz"] = {"order": order, "answers": {}}
    return jsonify([{"id": i, "q": QUIZ_QUESTIONS[i]["q"],
                     "options": QUIZ_QUESTIONS[i]["options"]} for i in order])


@app.route("/api/quiz/check", methods=["POST"])
@verified_required
def check_answer():
    data = json_body()
    qid, selected = as_int(data.get("id")), as_int(data.get("selected"))
    state = session.get("quiz")
    if not state or qid not in state["order"]:
        return jsonify(error="No active quiz. Please reload the page."), 400
    q = QUIZ_QUESTIONS[qid]
    if selected is None or not 0 <= selected < len(q["options"]):
        return jsonify(error="Invalid option."), 400
    if str(qid) in state["answers"]:
        return jsonify(error="Already answered."), 409
    correct = selected == q["answer"]
    state["answers"][str(qid)] = correct
    session["quiz"] = state
    return jsonify(correct=correct, correctIndex=q["answer"], explain=q["explain"])


@app.route("/api/quiz/submit", methods=["POST"])
@verified_required
def submit_quiz():
    state = session.get("quiz")
    if not state or len(state["answers"]) != len(state["order"]):
        return jsonify(error="Finish all questions first."), 400
    score = sum(1 for ok in state["answers"].values() if ok)
    total = len(state["order"])
    entry = save_score("quiz", score, total)
    session.pop("quiz", None)
    return jsonify(ok=True, id=entry.id, score=score, total=total)


@app.route("/api/myth-fact/check", methods=["POST"])
@verified_required
def check_myth_fact():
    data = json_body()
    mid, guess = as_int(data.get("id")), data.get("guess")
    state = session.get("mf")
    if not state or mid is None or not 0 <= mid < len(MYTH_FACTS) or guess not in ("myth", "fact"):
        return jsonify(error="Invalid request."), 400
    if str(mid) in state["answers"]:
        return jsonify(error="Already answered."), 409
    item = MYTH_FACTS[mid]
    correct = guess == item["answer"]
    state["answers"][str(mid)] = correct
    session["mf"] = state
    return jsonify(correct=correct, explain=item["explain"])


@app.route("/api/myth-fact/submit", methods=["POST"])
@verified_required
def submit_myth_fact():
    state = session.get("mf")
    if not state or len(state["answers"]) != len(MYTH_FACTS):
        return jsonify(error="Finish all statements first."), 400
    score = sum(1 for ok in state["answers"].values() if ok)
    entry = save_score("myth_fact", score, len(MYTH_FACTS))
    session.pop("mf", None)
    return jsonify(ok=True, id=entry.id, score=score, total=len(MYTH_FACTS))


@app.route("/api/stories/check", methods=["POST"])
@verified_required
def check_story():
    data = json_body()
    sid, oid = as_int(data.get("story_id")), as_int(data.get("oid"))
    state = session.get("stories")
    story = next((s for s in STORIES if s["id"] == sid), None)
    if not state or not story or oid is None or not 0 <= oid < len(story["options"]):
        return jsonify(error="Invalid request."), 400
    if str(sid) in state["answers"]:
        return jsonify(error="Already answered."), 409
    option = story["options"][oid]
    points = STORY_POINTS[option["type"]]
    state["answers"][str(sid)] = points
    session["stories"] = state
    return jsonify(type=option["type"], feedback=option["feedback"], points=points)


@app.route("/api/stories/submit", methods=["POST"])
@verified_required
def submit_stories():
    state = session.get("stories")
    if not state or len(state["answers"]) != len(STORIES):
        return jsonify(error="Finish all scenarios first."), 400
    score = sum(state["answers"].values())
    total = len(STORIES) * max(STORY_POINTS.values())
    entry = save_score("stories", score, total)
    session.pop("stories", None)
    return jsonify(ok=True, id=entry.id, score=score, total=total)


# ============================================================
# LEADERBOARD, CERTIFICATE, ADMIN
# ============================================================
@app.route("/leaderboard")
@login_required
def leaderboard():
    rows = (db.session.query(Score.user_id, Score.activity,
                             func.max(cast(Score.score, Float) * 100.0 / Score.total))
            .filter(Score.total > 0).group_by(Score.user_id, Score.activity).all())
    totals = {}
    for uid, activity, pct in rows:
        entry = totals.setdefault(uid, {"points": 0, "done": 0})
        entry["points"] += round(pct)
        entry["done"] += 1

    visible = {u.id: u for u in User.query.filter(User.id.in_(list(totals) or [0])).all()
               if u.show_on_leaderboard and u.email_verified}
    ranked = sorted(((visible[uid], t) for uid, t in totals.items() if uid in visible),
                    key=lambda x: (-x[1]["points"], -x[1]["done"], x[0].username.lower()))
    top = [{"rank": i + 1, "user": u, **t} for i, (u, t) in enumerate(ranked[:10])]
    me = next(({"rank": i + 1, **t} for i, (u, t) in enumerate(ranked) if u.id == current_user.id), None)
    return render_template("leaderboard.html", top=top, me=me)


@app.route("/certificate")
@login_required
def certificate():
    best = best_percent_by_activity(current_user.id)
    if not all(a in best for a in ACTIVITIES):
        flash("Finish the Quiz, Myth vs Fact and Stories to unlock your certificate.", "warning")
        return redirect(url_for("profile"))
    return render_template("certificate.html", best=best, labels=ACTIVITY_LABELS,
                           activities=ACTIVITIES, today=utcnow())


@app.route("/admin")
@admin_required
def admin():
    week_ago = utcnow().replace(tzinfo=None) - timedelta(days=7)
    stats = {
        "users": User.query.count(),
        "verified": User.query.filter_by(email_verified=True).count(),
        "new_week": User.query.filter(User.created_at >= week_ago).count(),
        "attempts": Score.query.count(),
    }
    per_activity = []
    for a in ACTIVITIES:
        n = Score.query.filter_by(activity=a).count()
        avg = (db.session.query(func.avg(cast(Score.score, Float) * 100.0 / Score.total))
               .filter(Score.activity == a, Score.total > 0).scalar())
        per_activity.append({"label": ACTIVITY_LABELS[a], "attempts": n,
                             "avg": round(avg) if avg is not None else None})
    recent = User.query.order_by(User.created_at.desc()).limit(10).all()
    return render_template("admin.html", stats=stats, per_activity=per_activity, recent=recent)


# ============================================================
# SECURITY HEADERS
# ============================================================
CSP = ("default-src 'self'; "
       "script-src 'self'; "
       "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; "
       "img-src 'self' data:; "
       "connect-src 'self'; "
       "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")


@app.after_request
def set_security_headers(resp):
    h = resp.headers
    h["Content-Security-Policy"] = CSP
    h["X-Content-Type-Options"] = "nosniff"
    h["X-Frame-Options"] = "DENY"
    h["Referrer-Policy"] = "no-referrer"          # keeps reset/verify tokens out of Referer headers
    h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
    h["Cross-Origin-Opener-Policy"] = "same-origin"
    h["Cross-Origin-Resource-Policy"] = "same-origin"
    if IS_HTTPS:
        h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if request.endpoint not in ("static", "avatar"):
        h["Cache-Control"] = "no-store"             # never cache pages with personal data/tokens
    return resp


# ============================================================
# ERROR HANDLERS
# ============================================================
@app.errorhandler(413)
def too_large(e):
    flash("File is too large. Maximum size is 2 MB.", "error")
    return redirect(url_for("edit_profile") if current_user.is_authenticated else url_for("index"))


@app.errorhandler(CSRFError)
def csrf_error(e):
    if request.path.startswith("/api/"):
        return jsonify(error="Your session expired. Please reload the page."), 400
    flash("Your session expired. Please try again.", "error")
    return redirect(request.referrer or url_for("index"))


@app.errorhandler(429)
def rate_limited(e):
    if request.path.startswith("/api/"):
        return jsonify(error="Too many requests. Please slow down."), 429
    return render_template("error.html", code=429,
                           message="Too many attempts. Please wait a few minutes and try again."), 429


@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404, message="We couldn't find that page."), 404


@app.errorhandler(500)
def server_error(e):
    return render_template("error.html", code=500,
                           message="Something went wrong on our side. Please try again later."), 500


# ============================================================
# INIT DB
# ============================================================
with app.app_context():
    try:
        db.create_all()
    except Exception as exc:  # never dump a traceback: it could expose connection details
        sys.exit(f"FATAL: cannot reach the database ({type(exc).__name__}). "
                 "Check TURSO_DATABASE_URL / TURSO_AUTH_TOKEN, then run: python check_db.py")


if __name__ == "__main__":
    # Local development only. In production run with gunicorn / PythonAnywhere.
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", host="127.0.0.1", port=5000)
