from flask import (Flask, render_template, request, jsonify,
                   redirect, url_for, flash)
from flask_login import (LoginManager, login_user, logout_user,
                         login_required, current_user)
from werkzeug.security import generate_password_hash, check_password_hash
from models import db, User, Score
from PIL import Image  # optional — see save_avatar()
import random
import re
import os
import uuid

app = Flask(__name__)
app.config["SECRET_KEY"] = "change-this-secret-key-in-production"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///users.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

# ---------- Upload config ----------
UPLOAD_FOLDER = os.path.join(app.root_path, "static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
MAX_AVATAR_SIZE = 2 * 1024 * 1024  # 2 MB

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = MAX_AVATAR_SIZE

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ---------- Extensions ----------
db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"
login_manager.login_message = "Please log in to access this page."
login_manager.login_message_category = "warning"


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# ============================================================
# DATA
# ============================================================
QUIZ_QUESTIONS = [
    {"q": "What is the difference between sex and gender?",
     "options": ["They mean the same thing",
                 "Sex is biological; gender is socially constructed",
                 "Gender is biological; sex is social",
                 "Neither has any meaning"],
     "answer": 1,
     "explain": "Sex refers to biological characteristics, while gender refers to social and cultural roles, behaviors, and identities."},
    {"q": "Which of these is an example of a gender stereotype?",
     "options": ["Anyone can learn math", "Boys are naturally better at sports than girls",
                 "People have different hobbies", "Everyone deserves respect"],
     "answer": 1,
     "explain": "Stereotypes assume all members of a gender share the same traits — this is an overgeneralization and not accurate."},
    {"q": "Gender identity refers to:",
     "options": ["Who you are attracted to", "How you dress",
                 "A person's internal sense of their own gender", "Biological chromosomes"],
     "answer": 2,
     "explain": "Gender identity is an internal, personal sense of being male, female, both, neither, or another gender."},
    {"q": "Gender expression is:",
     "options": ["The same as sexual orientation", "How a person outwardly presents their gender",
                 "Always binary", "Determined by biology"],
     "answer": 1,
     "explain": "Gender expression includes clothing, hairstyle, voice, and behavior — how someone presents gender outwardly."},
    {"q": "Which is TRUE about gender roles?",
     "options": ["They are fixed by biology", "They are the same in every culture",
                 "They change over time and across cultures", "They never affect anyone"],
     "answer": 2,
     "explain": "Gender roles vary across cultures and history. What was 'normal' decades ago may not be today."},
    {"q": "Sexual orientation describes:",
     "options": ["A person's gender identity", "A pattern of emotional, romantic, or sexual attraction",
                 "How someone dresses", "Biological sex only"],
     "answer": 1,
     "explain": "Sexual orientation is about attraction — separate from gender identity and gender expression."},
    {"q": "Gender discrimination means:",
     "options": ["Treating someone differently based on their gender", "Celebrating diversity",
                 "Equal pay for equal work", "Respecting pronouns"],
     "answer": 0,
     "explain": "Gender discrimination is unfair treatment based on gender, often affecting jobs, pay, and opportunities."},
    {"q": "Media often reinforces gender stereotypes by:",
     "options": ["Showing diverse characters", "Portraying women as emotional and men as strong",
                 "Ignoring gender entirely", "Promoting equality"],
     "answer": 1,
     "explain": "Media frequently repeats limited portrayals, which shapes how people view gender."},
    {"q": "What does gender equality mean?",
     "options": ["Men and women are identical",
                 "Equal rights, responsibilities, and opportunities regardless of gender",
                 "One gender is better", "Only about workplace rules"],
     "answer": 1,
     "explain": "Equality is about equal rights and opportunities — not making everyone the same."},
    {"q": "Which is a gender-based harassment example?",
     "options": ["Giving feedback at work", "Making unwanted sexual comments",
                 "Assigning group work", "Asking for help"],
     "answer": 1,
     "explain": "Unwanted sexual comments, advances, or hostile behavior based on gender qualifies as harassment."}
]

MYTH_FACTS = [
    {"statement": "Girls are naturally worse at math than boys.", "answer": "myth",
     "explain": "Research shows no inherent gender difference in math ability. Performance gaps come from social expectations and access."},
    {"statement": "Men can be nurturing and caring parents.", "answer": "fact",
     "explain": "Parenting ability is not tied to gender. Many fathers and male caregivers are deeply nurturing."},
    {"statement": "Boys shouldn't cry or show emotion.", "answer": "myth",
     "explain": "All humans experience emotions. Discouraging boys from expressing feelings harms their mental health."},
    {"statement": "Gender roles vary across cultures.", "answer": "fact",
     "explain": "What is considered 'masculine' or 'feminine' differs between cultures and time periods."},
    {"statement": "Women can be scientists and engineers.", "answer": "fact",
     "explain": "Many women excel in STEM. Historically, women were excluded — not naturally incapable."},
    {"statement": "Only girls should do household chores.", "answer": "myth",
     "explain": "Chores are life skills for everyone. Assigning them by gender reinforces stereotypes."},
    {"statement": "Sexual orientation is a choice.", "answer": "myth",
     "explain": "Scientific consensus holds that sexual orientation is not a choice and is not something to be 'fixed'."},
    {"statement": "People of all genders can be leaders.", "answer": "fact",
     "explain": "Leadership depends on skills, values, and experience — not gender."}
]

STORIES = [
    # 1
    {"id": 1, "category": "School",
     "situation": "A female student wants to join the robotics club, but her classmates say robotics is for boys.",
     "options": [
        {"text": "Ignore her and move on.", "type": "bad",
         "feedback": "Ignoring the situation allows the stereotype to continue unchallenged."},
        {"text": "Agree with the classmates.", "type": "bad",
         "feedback": "Agreeing reinforces harmful gender stereotypes that limit opportunities."},
        {"text": "Tell the group hobbies and skills aren't determined by gender, and encourage her to join.", "type": "good",
         "feedback": "Great! You're challenging stereotypes and supporting inclusion."},
        {"text": "Ask her how you can support her joining.", "type": "good",
         "feedback": "Excellent! Supporting her choice respects her autonomy and challenges bias."}
     ]},
    # 2
    {"id": 2, "category": "School",
     "situation": "A male student is teased because he enjoys dancing.",
     "options": [
        {"text": "Ignore him.", "type": "bad",
         "feedback": "Ignoring the teasing lets the harassment continue and can harm the student."},
        {"text": "Join the teasing.", "type": "bad",
         "feedback": "Joining is bullying and reinforces harmful stereotypes about gender and hobbies."},
        {"text": "Tell the group that hobbies aren't determined by gender.", "type": "good",
         "feedback": "Great! You're standing up against stereotypes."},
        {"text": "Ask the student how you can support him.", "type": "good",
         "feedback": "Excellent! Listening to the person affected is a strong act of allyship."}
     ]},
    # 3
    {"id": 3, "category": "School",
     "situation": "In a group project, a teacher assigns the design work to the girls and coding to the boys.",
     "options": [
        {"text": "Just do the work you're assigned.", "type": "bad",
         "feedback": "Following along lets outdated stereotypes persist."},
        {"text": "Swap with someone so you can learn new skills.", "type": "ok",
         "feedback": "Good — seeking variety challenges the assumption that certain skills 'belong' to a gender."},
        {"text": "Politely point out that skills aren't gender-specific and ask for fairer roles.", "type": "good",
         "feedback": "Excellent! Constructive feedback educates and improves the classroom."},
        {"text": "Complain to friends only.", "type": "bad",
         "feedback": "Venting may feel good, but it doesn't create change in the classroom."}
     ]},
    # 4
    {"id": 4, "category": "Workplace",
     "situation": "In a meeting, a woman's idea is ignored. A male colleague repeats it moments later and gets credit.",
     "options": [
        {"text": "Let it go — it's not your problem.", "type": "bad",
         "feedback": "Silence lets the pattern continue. Speaking up supports your colleague."},
        {"text": "Speak up: 'That was actually [her] idea just now.'", "type": "good",
         "feedback": "Excellent! Publicly crediting the original speaker corrects the record."},
        {"text": "Talk to her privately afterward and offer support.", "type": "ok",
         "feedback": "Good, but only fixes it after the fact. Speaking up in the moment is stronger."},
        {"text": "Laugh about it later with coworkers.", "type": "bad",
         "feedback": "Normalizing it as a joke reinforces the behavior instead of challenging it."}
     ]},
    # 5
    {"id": 5, "category": "Workplace",
     "situation": "A father asks for parental leave and his manager says, 'Real men don't take paternity leave.'",
     "options": [
        {"text": "Say nothing — it's not your leave.", "type": "bad",
         "feedback": "Staying silent lets the manager's bias stand."},
        {"text": "Support him publicly and say parenting isn't gendered.", "type": "good",
         "feedback": "Excellent! Normalizing paternity leave helps everyone."},
        {"text": "Privately tell him the manager was wrong.", "type": "ok",
         "feedback": "Supporting him privately helps him, but the workplace culture stays unchanged."},
        {"text": "Agree with the manager.", "type": "bad",
         "feedback": "Agreeing reinforces a harmful myth and may discourage future parents."}
     ]},
    # 6
    {"id": 6, "category": "Online",
     "situation": "Someone in a gaming chat tells a female player to 'get back to the kitchen.'",
     "options": [
        {"text": "Laugh along with the chat.", "type": "bad",
         "feedback": "Joining the harassment is complicity. It harms the target and normalizes abuse."},
        {"text": "Report the message to moderators.", "type": "good",
         "feedback": "Great! Reporting is the right move — platforms enforce their own rules."},
        {"text": "Tell them it's not funny and that they should stop.", "type": "good",
         "feedback": "Excellent! Directly calling out harassment helps shift the culture."},
        {"text": "Leave the chat silently.", "type": "ok",
         "feedback": "You're not part of the harm, but the target is still alone."}
     ]},
    # 7
    {"id": 7, "category": "Online",
     "situation": "A classmate posts a gender-based 'joke' meme on a group chat. Several people 'like' it.",
     "options": [
        {"text": "Ignore it — memes are harmless.", "type": "bad",
         "feedback": "'Harmless' jokes still reinforce stereotypes and make some members feel unwelcome."},
        {"text": "React with a laughing emoji.", "type": "bad",
         "feedback": "Reacting positively signals agreement and encourages more of the same."},
        {"text": "DM the classmate privately and explain why it's hurtful.", "type": "good",
         "feedback": "Great! A private, respectful message can change minds without public shaming."},
        {"text": "Reply in the group politely pointing out the stereotype.", "type": "ok",
         "feedback": "Good, but public call-outs can backfire in group chats. Tone matters."}
     ]},
    # 8
    {"id": 8, "category": "Public",
     "situation": "On a bus, an older man tells a young woman with short hair that she 'looks like a man.'",
     "options": [
        {"text": "Laugh — it's just a comment.", "type": "bad",
         "feedback": "Laughing endorses the harassment and can humiliate the woman."},
        {"text": "Sit nearby and offer her a supportive nod.", "type": "ok",
         "feedback": "Small support helps, but doesn't stop the behavior."},
        {"text": "Say to the man: 'Her haircut isn't your concern.'", "type": "good",
         "feedback": "Excellent! Calmly intervening takes courage and protects the target."},
        {"text": "Take out your phone and record.", "type": "ok",
         "feedback": "Recording can help, but only if the target wants it. Otherwise it can add stress."}
     ]},
    # 9
    {"id": 9, "category": "Family",
     "situation": "At a family dinner, a relative says boys shouldn't play with dolls.",
     "options": [
        {"text": "Change the subject.", "type": "ok",
         "feedback": "Avoiding the topic keeps the peace, but the stereotype is left standing."},
        {"text": "Agree to avoid an argument.", "type": "bad",
         "feedback": "Agreeing strengthens the bias, especially if children are listening."},
        {"text": "Calmly say that play isn't gendered and children benefit from all toys.", "type": "good",
         "feedback": "Excellent! You've shared a fact without attacking anyone."},
        {"text": "Say: 'You're wrong and outdated.'", "type": "ok",
         "feedback": "Correct in substance, but the tone may cause defensiveness and end the conversation."}
     ]},
    # 10
    {"id": 10, "category": "Family",
     "situation": "A young person in your family comes out as non-binary and asks everyone to use 'they/them' pronouns.",
     "options": [
        {"text": "Say you'll 'never get used to it.'", "type": "bad",
         "feedback": "Refusing to try signals rejection. Most people adjust within weeks of practice."},
        {"text": "Use the right pronouns and correct yourself when you slip.", "type": "good",
         "feedback": "Excellent! Effort matters more than perfection. You're showing respect."},
        {"text": "Avoid using any pronouns at all.", "type": "ok",
         "feedback": "Avoiding pronouns may feel safe, but it can feel distant. Practice is better."},
        {"text": "Tell them it's 'just a phase.'", "type": "bad",
         "feedback": "Dismissing their identity is hurtful and can damage your relationship."}
     ]}
]


# ============================================================
# HELPERS
# ============================================================
def is_valid_email(email):
    return re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email)


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def save_avatar(file):
    """Save uploaded avatar with UUID name; optionally resize."""
    ext = file.filename.rsplit(".", 1)[1].lower()
    unique_name = f"{uuid.uuid4().hex}.{ext}"
    path = os.path.join(app.config["UPLOAD_FOLDER"], unique_name)
    file.save(path)

    try:
        img = Image.open(path)
        img.thumbnail((300, 300))
        img.save(path)
    except Exception:
        pass

    return unique_name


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


# >>> Stories now requires login <<<
@app.route("/stories")
@login_required
def stories():
    """Shuffle options per story so correct answers aren't predictable."""
    safe_stories = []
    for s in STORIES:
        opts = [dict(o) for o in s["options"]]
        random.shuffle(opts)
        safe_stories.append({
            "id": s["id"],
            "category": s["category"],
            "situation": s["situation"],
            "options": opts,
        })
    return render_template("stories.html", stories=safe_stories)


@app.route("/resources")
def resources():
    return render_template("resources.html")


# ============================================================
# AUTH
# ============================================================
@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")

        if not username or not email or not password:
            flash("All fields are required.", "error")
        elif len(username) < 3:
            flash("Username must be at least 3 characters.", "error")
        elif not is_valid_email(email):
            flash("Please enter a valid email address.", "error")
        elif len(password) < 6:
            flash("Password must be at least 6 characters.", "error")
        elif password != confirm:
            flash("Passwords do not match.", "error")
        elif User.query.filter_by(username=username).first():
            flash("Username already taken.", "error")
        elif User.query.filter_by(email=email).first():
            flash("Email already registered.", "error")
        else:
            user = User(
                username=username,
                email=email,
                password_hash=generate_password_hash(password)
            )
            db.session.add(user)
            db.session.commit()
            login_user(user)
            flash(f"Welcome, {username}! Your account has been created.", "success")
            next_page = request.args.get("next")
            return redirect(next_page or url_for("index"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")
        remember = bool(request.form.get("remember"))

        user = User.query.filter(
            (User.username == identifier) | (User.email == identifier.lower())
        ).first()

        if user and check_password_hash(user.password_hash, password):
            login_user(user, remember=remember)
            flash(f"Welcome back, {user.username}!", "success")
            next_page = request.args.get("next")
            return redirect(next_page or url_for("index"))
        else:
            flash("Invalid username/email or password.", "error")

    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


# ============================================================
# PROFILE
# ============================================================
@app.route("/profile")
@login_required
def profile():
    scores = Score.query.filter_by(user_id=current_user.id)\
                        .order_by(Score.created_at.desc()).all()
    return render_template("profile.html", scores=scores)


@app.route("/profile/edit", methods=["GET", "POST"])
@login_required
def edit_profile():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()

        if not username or not email:
            flash("Username and email are required.", "error")
        elif len(username) < 3:
            flash("Username must be at least 3 characters.", "error")
        elif not is_valid_email(email):
            flash("Please enter a valid email address.", "error")
        else:
            existing_user = User.query.filter(
                User.username == username, User.id != current_user.id
            ).first()
            existing_email = User.query.filter(
                User.email == email, User.id != current_user.id
            ).first()

            if existing_user:
                flash("Username already taken.", "error")
            elif existing_email:
                flash("Email already registered.", "error")
            else:
                current_user.username = username
                current_user.email = email
                db.session.commit()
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
        elif len(new_password) < 6:
            flash("New password must be at least 6 characters.", "error")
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
    if "avatar" not in request.files:
        flash("No file selected.", "error")
        return redirect(url_for("edit_profile"))

    file = request.files["avatar"]

    if file.filename == "":
        flash("No file selected.", "error")
        return redirect(url_for("edit_profile"))

    if not allowed_file(file.filename):
        flash("Only PNG, JPG, JPEG, GIF, or WEBP images are allowed.", "error")
        return redirect(url_for("edit_profile"))

    if current_user.avatar and current_user.avatar != "default.svg":
        old_path = os.path.join(app.config["UPLOAD_FOLDER"], current_user.avatar)
        if os.path.exists(old_path):
            try:
                os.remove(old_path)
            except OSError:
                pass

    new_name = save_avatar(file)
    current_user.avatar = new_name
    db.session.commit()

    flash("Profile picture updated! ✨", "success")
    return redirect(url_for("edit_profile"))


@app.route("/profile/remove-avatar", methods=["POST"])
@login_required
def remove_avatar():
    if current_user.avatar and current_user.avatar != "default.svg":
        old_path = os.path.join(app.config["UPLOAD_FOLDER"], current_user.avatar)
        if os.path.exists(old_path):
            try:
                os.remove(old_path)
            except OSError:
                pass
    current_user.avatar = "default.svg"
    db.session.commit()
    flash("Profile picture removed.", "success")
    return redirect(url_for("edit_profile"))


# ============================================================
# PROTECTED PAGES
# ============================================================
@app.route("/quiz")
@login_required
def quiz():
    return render_template("quiz.html")


@app.route("/myth-fact")
@login_required
def myth_fact():
    return render_template("myth_fact.html", items=MYTH_FACTS)


# ============================================================
# APIs
# ============================================================
@app.route("/api/quiz")
@login_required
def api_quiz():
    safe = [{"q": q["q"], "options": q["options"]} for q in QUIZ_QUESTIONS]
    random.shuffle(safe)
    return jsonify(safe)


@app.route("/api/quiz/check", methods=["POST"])
@login_required
def check_answer():
    data = request.get_json()
    question = data.get("question")
    selected = data.get("selected")
    for q in QUIZ_QUESTIONS:
        if q["q"] == question:
            correct = (selected == q["answer"])
            return jsonify({
                "correct": correct,
                "correctIndex": q["answer"],
                "explain": q["explain"]
            })
    return jsonify({"error": "Question not found"}), 404


@app.route("/api/quiz/submit", methods=["POST"])
@login_required
def submit_quiz():
    data = request.get_json()
    score = int(data.get("score", 0))
    total = int(data.get("total", len(QUIZ_QUESTIONS)))
    entry = Score(user_id=current_user.id, activity="quiz", score=score, total=total)
    db.session.add(entry)
    db.session.commit()
    return jsonify({"ok": True, "id": entry.id})


@app.route("/api/myth-fact/submit", methods=["POST"])
@login_required
def submit_myth_fact():
    data = request.get_json()
    score = int(data.get("score", 0))
    total = int(data.get("total", len(MYTH_FACTS)))
    entry = Score(user_id=current_user.id, activity="myth_fact", score=score, total=total)
    db.session.add(entry)
    db.session.commit()
    return jsonify({"ok": True, "id": entry.id})


@app.route("/api/stories/submit", methods=["POST"])
@login_required
def submit_stories():
    """Save the user's story choices as a score entry."""
    data = request.get_json()
    score = int(data.get("score", 0))
    total = int(data.get("total", len(STORIES)))
    entry = Score(user_id=current_user.id, activity="stories", score=score, total=total)
    db.session.add(entry)
    db.session.commit()
    return jsonify({"ok": True, "id": entry.id})


# ============================================================
# ERROR HANDLERS
# ============================================================
@app.errorhandler(413)
def too_large(e):
    flash("File is too large. Maximum size is 2 MB.", "error")
    return redirect(url_for("edit_profile"))


# ============================================================
# INIT DB
# ============================================================
with app.app_context():
    db.create_all()


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)