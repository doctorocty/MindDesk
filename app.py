from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, abort
)
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.security import generate_password_hash, check_password_hash
import re

from config import Config, IS_PRODUCTION

from database import (
    initialize_database, email_exists, create_user, get_user_by_email,
    create_task, get_tasks, toggle_task, delete_task, get_task_counts,
    create_goal, get_goals, get_active_goals, update_goal_progress,
    delete_goal, get_goal_counts, create_note, get_notes, get_recent_notes,
    update_note, delete_note
)

app = Flask(__name__)
app.config.from_object(Config)
csrf = CSRFProtect(app)
limiter = Limiter(
    key_func=get_remote_address,
    app=app,
    default_limits=["300 per day", "60 per hour"],
    storage_uri=app.config["RATELIMIT_STORAGE_URI"],
)

@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()"
    )
    if request.is_secure:
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains"
        )
    return response

initialize_database()

@app.route("/")
def home():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return render_template("index.html")

@app.route("/signup", methods=["GET", "POST"])
@limiter.limit("5 per hour", methods=["POST"])
def signup():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not full_name or not email or not password or not confirm_password:
            return render_template("auth/signup.html", error="Please fill in all fields.")

        if len(full_name) > 100 or len(email) > 254:
            return render_template("auth/signup.html", error="Please check the length of your details.")

        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            return render_template("auth/signup.html", error="Please enter a valid email address.")

        if password != confirm_password:
            return render_template("auth/signup.html", error="Passwords do not match.")

        password_policy = re.compile(r'^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[!@#$%^&*(),.?":{}|<>]).{8,128}$')
        if not password_policy.match(password):
            return render_template(
                "auth/signup.html",
                error="Use 8–128 characters with uppercase, lowercase, a number, and a special character."
            )

        if email_exists(email):
            return render_template("auth/signup.html", error="An account with this email already exists.")

        create_user(full_name, email, generate_password_hash(password))
        flash("Account created successfully. Please log in.", "success")
        return redirect(url_for("login"))

    return render_template("auth/signup.html")

@app.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Invalid email or password.", "error")
            return redirect(url_for("login"))

        user = get_user_by_email(email)
        if user is None or not check_password_hash(user["password"], password):
            # Avoid disclosing whether an account exists.
            flash("Invalid email or password.", "error")
            return redirect(url_for("login"))

        session.clear()
        session.permanent = True
        session["user_id"] = user["id"]
        session["user_name"] = user["full_name"]
        flash(f"Welcome back, {user['full_name']}!", "success")
        return redirect(url_for("dashboard"))

    return render_template("auth/login.html")

@app.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("5 per hour", methods=["POST"])
def forgot_password():
    if request.method == "POST":
        # No email/reset-token delivery service is configured yet.
        flash("Password reset is not available yet. Please contact the site administrator.", "error")
        return redirect(url_for("forgot_password"))
    return render_template("auth/forgot_password.html")

@app.route("/dashboard")
def dashboard():
    user_id = session.get("user_id")
    user_name = session.get("user_name", "there")

    if not user_id:
        counts = {"total_tasks": 0, "completed_tasks": 0}
        today_tasks = []
        goal_counts = {"active_goals": 0}
        active_goals = []
        recent_notes = []
    else:
        counts = get_task_counts(user_id)
        all_tasks = get_tasks(user_id)
        goal_counts = get_goal_counts(user_id)
        active_goals = get_active_goals(user_id)
        recent_notes = get_recent_notes(user_id, 5)
        today_tasks = [task for task in all_tasks if not task["completed"]]

    return render_template(
        "dashboard.html",
        greeting="Hello",
        user_name=user_name,
        logged_in=("user_id" in session),
        total_tasks=counts["total_tasks"],
        completed_tasks=counts["completed_tasks"],
        today_tasks=today_tasks,
        recent_notes=recent_notes,
        active_goals=active_goals,
        active_goals_count=goal_counts["active_goals"],
    )

def require_login():
    if "user_id" not in session:
        return redirect(url_for("login"))
    return None

@app.route("/focus")
def focus():
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    return render_template("focus.html")

@app.route("/notes")
def notes():
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    return render_template("notes.html", notes=get_notes(session["user_id"]))

@app.route("/notes/<int:note_id>/edit", methods=["POST"])
def edit_note_route(note_id):
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    title = request.form.get("title", "").strip()
    content = request.form.get("content", "").strip()
    if not title:
        flash("Please enter a note title.", "error")
        return redirect(url_for("notes"))
    if len(title) > 150:
        flash("Note titles must be 150 characters or fewer.", "error")
        return redirect(url_for("notes"))
    if not update_note(note_id, session["user_id"], title, content):
        abort(404)
    flash("Note updated successfully.", "success")
    return redirect(url_for("notes"))

@app.route("/notes/create", methods=["POST"])
def create_note_route():
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    title = request.form.get("title", "").strip()
    content = request.form.get("content", "").strip()
    if not title or len(title) > 150:
        flash("Please enter a note title (150 characters or fewer).", "error")
        return redirect(request.referrer if request.referrer and request.referrer.startswith(request.host_url) else url_for("notes"))
    create_note(session["user_id"], title, content)
    flash("Note created successfully.", "success")
    return redirect(request.referrer if request.referrer and request.referrer.startswith(request.host_url) else url_for("notes"))

@app.route("/notes/<int:note_id>/delete", methods=["POST"])
def delete_note_route(note_id):
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    if not delete_note(note_id, session["user_id"]):
        abort(404)
    flash("Note deleted.", "success")
    return redirect(url_for("notes"))

@app.route("/tasks")
def tasks():
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    return render_template("tasks.html", tasks=get_tasks(session["user_id"]))

@app.route("/goals")
def goals():
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    return render_template("goals.html", goals=get_goals(session["user_id"]))

@app.route("/goals/create", methods=["POST"])
def create_goal_route():
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    target_date = request.form.get("target_date") or None
    if not title or len(title) > 150:
        flash("Please enter a goal title (150 characters or fewer).", "error")
        return redirect(url_for("goals"))
    create_goal(session["user_id"], title, description, target_date)
    flash("Goal added successfully.", "success")
    return redirect(url_for("goals"))

@app.route("/goals/<int:goal_id>/delete", methods=["POST"])
def delete_goal_route(goal_id):
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    if not delete_goal(goal_id, session["user_id"]):
        abort(404)
    flash("Goal deleted.", "success")
    return redirect(url_for("goals"))

@app.route("/goals/<int:goal_id>/progress", methods=["POST"])
def update_goal_progress_route(goal_id):
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    try:
        progress = int(request.form.get("progress", 0))
    except (ValueError, TypeError):
        flash("Invalid progress value.", "error")
        return redirect(url_for("goals"))
    if progress < 0 or progress > 100:
        flash("Progress must be between 0 and 100.", "error")
        return redirect(url_for("goals"))
    if not update_goal_progress(goal_id, session["user_id"], progress):
        abort(404)
    return redirect(url_for("goals"))

@app.route("/tasks/create", methods=["POST"])
def create_task_route():
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    due_date = request.form.get("due_date") or None
    priority = request.form.get("priority", "medium").lower()
    if not title or len(title) > 150:
        flash("Please enter a task title (150 characters or fewer).", "error")
        return redirect(url_for("dashboard") if request.referrer and "/dashboard" in request.referrer else url_for("tasks"))
    if priority not in {"low", "medium", "high"}:
        flash("Invalid task priority.", "error")
        return redirect(url_for("tasks"))
    create_task(session["user_id"], title, description, due_date, priority)
    flash("Task added successfully.", "success")
    return redirect(url_for("dashboard") if request.referrer and "/dashboard" in request.referrer else url_for("tasks"))

@app.route("/tasks/<int:task_id>/toggle", methods=["POST"])
def toggle_task_route(task_id):
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    if not toggle_task(task_id, session["user_id"]):
        abort(404)
    return redirect(url_for("dashboard") if request.referrer and "/dashboard" in request.referrer else url_for("tasks"))

@app.route("/tasks/<int:task_id>/delete", methods=["POST"])
def delete_task_route(task_id):
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    if not delete_task(task_id, session["user_id"]):
        abort(404)
    flash("Task deleted.", "success")
    return redirect(url_for("dashboard") if request.referrer and "/dashboard" in request.referrer else url_for("tasks"))

@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=not IS_PRODUCTION)
)
        if not password_policy.match(password):
            return render_template(
                "auth/signup.html",
                error="Use 8–128 characters with uppercase, lowercase, a number, and a special character."
            )

        if email_exists(email):
            return render_template("auth/signup.html", error="An account with this email already exists.")

        create_user(full_name, email, generate_password_hash(password))
        flash("Account created successfully. Please log in.", "success")
        return redirect(url_for("login"))

    return render_template("auth/signup.html")

@app.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Invalid email or password.", "error")
            return redirect(url_for("login"))

        user = get_user_by_email(email)
        if user is None or not check_password_hash(user["password"], password):
            # Avoid disclosing whether an account exists.
            flash("Invalid email or password.", "error")
            return redirect(url_for("login"))

        session.clear()
        session.permanent = True
        session["user_id"] = user["id"]
        session["user_name"] = user["full_name"]
        flash(f"Welcome back, {user['full_name']}!", "success")
        return redirect(url_for("dashboard"))

    return render_template("auth/login.html")

@app.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("5 per hour", methods=["POST"])
def forgot_password():
    if request.method == "POST":
        # No email/reset-token delivery service is configured yet.
        flash("Password reset is not available yet. Please contact the site administrator.", "error")
        return redirect(url_for("forgot_password"))
    return render_template("auth/forgot_password.html")

@app.route("/dashboard")
def dashboard():
    user_id = session.get("user_id")
    user_name = session.get("user_name", "there")

    if not user_id:
        counts = {"total_tasks": 0, "completed_tasks": 0}
        today_tasks = []
        goal_counts = {"active_goals": 0}
        active_goals = []
        recent_notes = []
    else:
        counts = get_task_counts(user_id)
        all_tasks = get_tasks(user_id)
        goal_counts = get_goal_counts(user_id)
        active_goals = get_active_goals(user_id)
        recent_notes = get_recent_notes(user_id, 5)
        today_tasks = [task for task in all_tasks if not task["completed"]]

    return render_template(
        "dashboard.html",
        greeting="Hello",
        user_name=user_name,
        logged_in=("user_id" in session),
        total_tasks=counts["total_tasks"],
        completed_tasks=counts["completed_tasks"],
        today_tasks=today_tasks,
        recent_notes=recent_notes,
        active_goals=active_goals,
        active_goals_count=goal_counts["active_goals"],
    )

def require_login():
    if "user_id" not in session:
        return redirect(url_for("login"))
    return None

@app.route("/focus")
def focus():
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    return render_template("focus.html")

@app.route("/notes")
def notes():
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    return render_template("notes.html", notes=get_notes(session["user_id"]))

@app.route("/notes/<int:note_id>/edit", methods=["POST"])
def edit_note_route(note_id):
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    title = request.form.get("title", "").strip()
    content = request.form.get("content", "").strip()
    if not title:
        flash("Please enter a note title.", "error")
        return redirect(url_for("notes"))
    if len(title) > 150:
        flash("Note titles must be 150 characters or fewer.", "error")
        return redirect(url_for("notes"))
    if not update_note(note_id, session["user_id"], title, content):
        abort(404)
    flash("Note updated successfully.", "success")
    return redirect(url_for("notes"))

@app.route("/notes/create", methods=["POST"])
def create_note_route():
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    title = request.form.get("title", "").strip()
    content = request.form.get("content", "").strip()
    if not title or len(title) > 150:
        flash("Please enter a note title (150 characters or fewer).", "error")
        return redirect(request.referrer if request.referrer and request.referrer.startswith(request.host_url) else url_for("notes"))
    create_note(session["user_id"], title, content)
    flash("Note created successfully.", "success")
    return redirect(request.referrer if request.referrer and request.referrer.startswith(request.host_url) else url_for("notes"))

@app.route("/notes/<int:note_id>/delete", methods=["POST"])
def delete_note_route(note_id):
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    if not delete_note(note_id, session["user_id"]):
        abort(404)
    flash("Note deleted.", "success")
    return redirect(url_for("notes"))

@app.route("/tasks")
def tasks():
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    return render_template("tasks.html", tasks=get_tasks(session["user_id"]))

@app.route("/goals")
def goals():
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    return render_template("goals.html", goals=get_goals(session["user_id"]))

@app.route("/goals/create", methods=["POST"])
def create_goal_route():
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    target_date = request.form.get("target_date") or None
    if not title or len(title) > 150:
        flash("Please enter a goal title (150 characters or fewer).", "error")
        return redirect(url_for("goals"))
    create_goal(session["user_id"], title, description, target_date)
    flash("Goal added successfully.", "success")
    return redirect(url_for("goals"))

@app.route("/goals/<int:goal_id>/delete", methods=["POST"])
def delete_goal_route(goal_id):
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    if not delete_goal(goal_id, session["user_id"]):
        abort(404)
    flash("Goal deleted.", "success")
    return redirect(url_for("goals"))

@app.route("/goals/<int:goal_id>/progress", methods=["POST"])
def update_goal_progress_route(goal_id):
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    try:
        progress = int(request.form.get("progress", 0))
    except (ValueError, TypeError):
        flash("Invalid progress value.", "error")
        return redirect(url_for("goals"))
    if progress < 0 or progress > 100:
        flash("Progress must be between 0 and 100.", "error")
        return redirect(url_for("goals"))
    if not update_goal_progress(goal_id, session["user_id"], progress):
        abort(404)
    return redirect(url_for("goals"))

@app.route("/tasks/create", methods=["POST"])
def create_task_route():
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    due_date = request.form.get("due_date") or None
    priority = request.form.get("priority", "medium").lower()
    if not title or len(title) > 150:
        flash("Please enter a task title (150 characters or fewer).", "error")
        return redirect(url_for("dashboard") if request.referrer and "/dashboard" in request.referrer else url_for("tasks"))
    if priority not in {"low", "medium", "high"}:
        flash("Invalid task priority.", "error")
        return redirect(url_for("tasks"))
    create_task(session["user_id"], title, description, due_date, priority)
    flash("Task added successfully.", "success")
    return redirect(url_for("dashboard") if request.referrer and "/dashboard" in request.referrer else url_for("tasks"))

@app.route("/tasks/<int:task_id>/toggle", methods=["POST"])
def toggle_task_route(task_id):
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    if not toggle_task(task_id, session["user_id"]):
        abort(404)
    return redirect(url_for("dashboard") if request.referrer and "/dashboard" in request.referrer else url_for("tasks"))

@app.route("/tasks/<int:task_id>/delete", methods=["POST"])
def delete_task_route(task_id):
    auth_redirect = require_login()
    if auth_redirect:
        return auth_redirect
    if not delete_task(task_id, session["user_id"]):
        abort(404)
    flash("Task deleted.", "success")
    return redirect(url_for("dashboard") if request.referrer and "/dashboard" in request.referrer else url_for("tasks"))

@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=not IS_PRODUCTION)
