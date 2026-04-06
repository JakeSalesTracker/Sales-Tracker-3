"""
FAS Sales Tracker – app.py
Flask + SQLite single-file application.
Run with:  python app.py
"""

import os
import sqlite3
from datetime import date, datetime
from functools import wraps

from flask import (Flask, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

# ---------------------------------------------------------------------------
# App configuration
# ---------------------------------------------------------------------------
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "fas-tracker-dev-secret-change-me")
app.config["PERMANENT_SESSION_LIFETIME"] = 86400 * 7  # 7 days

DATABASE = os.path.join(os.path.dirname(__file__), "tracker.db")


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE, detect_types=sqlite3.PARSE_DECLTYPES)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA journal_mode=WAL")
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db


@app.teardown_appcontext
def close_db(exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            username     TEXT    UNIQUE NOT NULL,
            password_hash TEXT   NOT NULL,
            display_name TEXT    NOT NULL,
            role         TEXT    NOT NULL DEFAULT 'rep',
            active       INTEGER NOT NULL DEFAULT 1,
            created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS monthly_goals (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id      INTEGER NOT NULL,   -- 0 = team/global
            month        TEXT    NOT NULL,   -- YYYY-MM
            calls_goal   INTEGER DEFAULT 0,
            cash_goal    REAL    DEFAULT 0.0,
            created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, month)
        );

        CREATE TABLE IF NOT EXISTS activity_logs (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id        INTEGER NOT NULL,
            log_date       TEXT    NOT NULL,  -- YYYY-MM-DD
            calls_taken    INTEGER DEFAULT 0,
            cash_collected REAL    DEFAULT 0.0,
            notes          TEXT    DEFAULT '',
            created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, log_date),
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
    """)

    # Seed default admin if not present
    if not db.execute("SELECT 1 FROM users WHERE username='admin'").fetchone():
        db.execute(
            "INSERT INTO users (username, password_hash, display_name, role) VALUES (?,?,?,?)",
            ("admin", generate_password_hash("admin123"), "Administrator", "admin"),
        )
    db.commit()


# ---------------------------------------------------------------------------
# Auth decorators
# ---------------------------------------------------------------------------
def login_required(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapped


def admin_required(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("login"))
        if session.get("role") != "admin":
            flash("Admin access required.", "danger")
            return redirect(url_for("dashboard"))
        return f(*args, **kwargs)
    return wrapped


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------
def current_month():
    return date.today().strftime("%Y-%m")


def month_label(ym: str) -> str:
    """'2026-04' → 'April 2026'"""
    return datetime.strptime(ym, "%Y-%m").strftime("%B %Y")


def adjacent_month(ym: str, delta: int) -> str:
    """Return month string shifted by delta months (+1 or -1)."""
    d = datetime.strptime(ym + "-01", "%Y-%m-%d")
    month = d.month - 1 + delta
    year = d.year + month // 12
    month = month % 12 + 1
    return f"{year}-{month:02d}"


def month_stats(user_id: int, month: str) -> dict:
    db = get_db()
    row = db.execute(
        """SELECT COALESCE(SUM(calls_taken),0)    AS calls,
                  COALESCE(SUM(cash_collected),0) AS cash
           FROM activity_logs
           WHERE user_id=? AND strftime('%Y-%m', log_date)=?""",
        (user_id, month),
    ).fetchone()
    calls = row["calls"]
    cash = row["cash"]
    avg = (cash / calls) if calls > 0 else 0.0
    return {"calls": calls, "cash": cash, "avg": avg}


def user_goal(user_id: int, month: str):
    """Return the goal row for user, falling back to global (user_id=0)."""
    db = get_db()
    g = db.execute(
        "SELECT * FROM monthly_goals WHERE user_id=? AND month=?", (user_id, month)
    ).fetchone()
    if g is None:
        g = db.execute(
            "SELECT * FROM monthly_goals WHERE user_id=0 AND month=?", (month,)
        ).fetchone()
    return g


def goal_pct(actual, target):
    if target and target > 0:
        return min(100, round(actual / target * 100))
    return 0


def upsert_goal(user_id: int, month: str, calls_goal: int, cash_goal: float):
    db = get_db()
    db.execute(
        """INSERT INTO monthly_goals (user_id, month, calls_goal, cash_goal)
           VALUES (?,?,?,?)
           ON CONFLICT(user_id, month) DO UPDATE SET
               calls_goal=excluded.calls_goal,
               cash_goal=excluded.cash_goal,
               updated_at=CURRENT_TIMESTAMP""",
        (user_id, month, calls_goal, cash_goal),
    )


# ---------------------------------------------------------------------------
# Context processor – inject helpers into every template
# ---------------------------------------------------------------------------
@app.context_processor
def globals_ctx():
    return {
        "current_month": current_month(),
        "month_label": month_label,
        "adjacent_month": adjacent_month,
        "session_role": session.get("role"),
        "session_name": session.get("display_name"),
        "session_uid": session.get("user_id"),
    }


# ---------------------------------------------------------------------------
# Routes – Auth
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("admin_panel") if session.get("role") == "admin" else url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("index"))

    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE username=? AND active=1", (username,)
        ).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session.permanent = True
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["display_name"] = user["display_name"]
            session["role"] = user["role"]
            flash(f"Welcome back, {user['display_name']}!", "success")
            return redirect(url_for("admin_panel") if user["role"] == "admin" else url_for("dashboard"))
        flash("Invalid username or password.", "danger")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# Routes – Sales Rep Dashboard
# ---------------------------------------------------------------------------
@app.route("/dashboard")
@login_required
def dashboard():
    month = request.args.get("month", current_month())
    uid = session["user_id"]
    db = get_db()

    stats = month_stats(uid, month)
    goal = user_goal(uid, month)

    recent = db.execute(
        """SELECT * FROM activity_logs
           WHERE user_id=? AND strftime('%Y-%m', log_date)=?
           ORDER BY log_date DESC LIMIT 15""",
        (uid, month),
    ).fetchall()

    return render_template(
        "dashboard.html",
        month=month,
        stats=stats,
        goal=goal,
        recent=recent,
        calls_pct=goal_pct(stats["calls"], goal["calls_goal"] if goal else 0),
        cash_pct=goal_pct(stats["cash"], goal["cash_goal"] if goal else 0),
    )


# ---------------------------------------------------------------------------
# Routes – Log Entry
# ---------------------------------------------------------------------------
@app.route("/log", methods=["GET", "POST"])
@login_required
def log_entry():
    uid = session["user_id"]
    db = get_db()
    today = date.today().isoformat()
    log_date = request.args.get("date", today)

    existing = db.execute(
        "SELECT * FROM activity_logs WHERE user_id=? AND log_date=?", (uid, log_date)
    ).fetchone()

    if request.method == "POST":
        log_date = request.form.get("log_date", today)
        calls = max(0, int(request.form.get("calls_taken", 0) or 0))
        cash = max(0.0, float(request.form.get("cash_collected", 0) or 0))
        notes = request.form.get("notes", "").strip()

        db.execute(
            """INSERT INTO activity_logs (user_id, log_date, calls_taken, cash_collected, notes)
               VALUES (?,?,?,?,?)
               ON CONFLICT(user_id, log_date) DO UPDATE SET
                   calls_taken=excluded.calls_taken,
                   cash_collected=excluded.cash_collected,
                   notes=excluded.notes,
                   updated_at=CURRENT_TIMESTAMP""",
            (uid, log_date, calls, cash, notes),
        )
        db.commit()
        flash("Activity saved!", "success")
        return redirect(url_for("dashboard", month=log_date[:7]))

    return render_template("log_entry.html", log_date=log_date, existing=existing, today=today)


@app.route("/log/delete/<int:log_id>", methods=["POST"])
@login_required
def delete_log(log_id):
    uid = session["user_id"]
    db = get_db()
    row = db.execute("SELECT * FROM activity_logs WHERE id=?", (log_id,)).fetchone()
    if row and (row["user_id"] == uid or session.get("role") == "admin"):
        month = row["log_date"][:7]
        db.execute("DELETE FROM activity_logs WHERE id=?", (log_id,))
        db.commit()
        flash("Entry deleted.", "info")
        return redirect(url_for("dashboard", month=month))
    flash("Not authorised.", "danger")
    return redirect(url_for("dashboard"))


# ---------------------------------------------------------------------------
# Routes – Admin Panel
# ---------------------------------------------------------------------------
@app.route("/admin")
@admin_required
def admin_panel():
    month = request.args.get("month", current_month())
    db = get_db()
    reps = db.execute(
        "SELECT * FROM users WHERE active=1 ORDER BY role DESC, display_name ASC"
    ).fetchall()

    rows = []
    for rep in reps:
        stats = month_stats(rep["id"], month)
        goal = user_goal(rep["id"], month)
        rows.append({
            "user": rep,
            "stats": stats,
            "goal": goal,
            "calls_pct": goal_pct(stats["calls"], goal["calls_goal"] if goal else 0),
            "cash_pct": goal_pct(stats["cash"], goal["cash_goal"] if goal else 0),
        })

    team_calls = sum(r["stats"]["calls"] for r in rows)
    team_cash = sum(r["stats"]["cash"] for r in rows)
    team_avg = (team_cash / team_calls) if team_calls > 0 else 0.0

    return render_template(
        "admin_panel.html",
        rows=rows,
        month=month,
        team_calls=team_calls,
        team_cash=team_cash,
        team_avg=team_avg,
    )


# ---------------------------------------------------------------------------
# Routes – Admin Goals
# ---------------------------------------------------------------------------
@app.route("/admin/goals", methods=["GET", "POST"])
@admin_required
def admin_goals():
    db = get_db()
    month = request.args.get("month", current_month())

    if request.method == "POST":
        month = request.form.get("month", current_month())
        users = db.execute("SELECT id FROM users WHERE active=1").fetchall()
        for u in users:
            uid = u["id"]
            calls_val = int(request.form.get(f"calls_{uid}", 0) or 0)
            cash_val = float(request.form.get(f"cash_{uid}", 0) or 0)
            upsert_goal(uid, month, calls_val, cash_val)

        # Global / team goal
        g_calls = int(request.form.get("calls_global", 0) or 0)
        g_cash = float(request.form.get("cash_global", 0) or 0)
        upsert_goal(0, month, g_calls, g_cash)

        db.commit()
        flash(f"Goals saved for {month_label(month)}.", "success")
        return redirect(url_for("admin_goals", month=month))

    users = db.execute(
        "SELECT * FROM users WHERE active=1 ORDER BY role DESC, display_name ASC"
    ).fetchall()
    user_goals = []
    for u in users:
        goal = db.execute(
            "SELECT * FROM monthly_goals WHERE user_id=? AND month=?", (u["id"], month)
        ).fetchone()
        user_goals.append({"user": u, "goal": goal})

    global_goal = db.execute(
        "SELECT * FROM monthly_goals WHERE user_id=0 AND month=?", (month,)
    ).fetchone()

    return render_template(
        "admin_goals.html",
        user_goals=user_goals,
        global_goal=global_goal,
        month=month,
    )


# ---------------------------------------------------------------------------
# Routes – Admin User Management
# ---------------------------------------------------------------------------
@app.route("/admin/users")
@admin_required
def admin_users():
    db = get_db()
    users = db.execute(
        "SELECT * FROM users ORDER BY role DESC, display_name ASC"
    ).fetchall()
    return render_template("admin_users.html", users=users)


@app.route("/admin/users/add", methods=["POST"])
@admin_required
def admin_add_user():
    db = get_db()
    username = request.form.get("username", "").strip().lower()
    display_name = request.form.get("display_name", "").strip()
    password = request.form.get("password", "")
    role = request.form.get("role", "rep")

    if not all([username, display_name, password]):
        flash("All fields are required.", "danger")
        return redirect(url_for("admin_users"))
    if len(password) < 4:
        flash("Password must be at least 4 characters.", "danger")
        return redirect(url_for("admin_users"))
    if db.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
        flash(f'Username "{username}" is already taken.', "danger")
        return redirect(url_for("admin_users"))

    db.execute(
        "INSERT INTO users (username, password_hash, display_name, role) VALUES (?,?,?,?)",
        (username, generate_password_hash(password), display_name, role),
    )
    db.commit()
    flash(f'User "{display_name}" created.', "success")
    return redirect(url_for("admin_users"))


@app.route("/admin/users/edit/<int:user_id>", methods=["POST"])
@admin_required
def admin_edit_user(user_id):
    db = get_db()
    action = request.form.get("action", "")
    user = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not user:
        flash("User not found.", "danger")
        return redirect(url_for("admin_users"))

    if action == "update_info":
        display_name = request.form.get("display_name", "").strip()
        role = request.form.get("role", "rep")
        if not display_name:
            flash("Display name required.", "danger")
        else:
            db.execute(
                "UPDATE users SET display_name=?, role=? WHERE id=?",
                (display_name, role, user_id),
            )
            db.commit()
            flash("User updated.", "success")

    elif action == "reset_password":
        new_pw = request.form.get("new_password", "")
        if len(new_pw) < 4:
            flash("Password must be at least 4 characters.", "danger")
        else:
            db.execute(
                "UPDATE users SET password_hash=? WHERE id=?",
                (generate_password_hash(new_pw), user_id),
            )
            db.commit()
            flash("Password reset.", "success")

    elif action == "toggle_active":
        if user["username"] == "admin":
            flash("Cannot deactivate the main admin account.", "danger")
        else:
            new_status = 0 if user["active"] else 1
            db.execute("UPDATE users SET active=? WHERE id=?", (new_status, user_id))
            db.commit()
            label = "activated" if new_status else "deactivated"
            flash(f'User {user["display_name"]} {label}.', "success")

    return redirect(url_for("admin_users"))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    with app.app_context():
        init_db()
    app.run(debug=True, port=5000)
