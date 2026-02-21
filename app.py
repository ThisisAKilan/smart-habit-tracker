from flask import Flask, render_template, request, redirect, session, url_for
import sqlite3
from datetime import date
from werkzeug.security import generate_password_hash, check_password_hash

# --------------------------------------------------
# APP SETUP
# --------------------------------------------------
app = Flask(__name__)
app.secret_key = "smart_habit_tracker_secret"


# --------------------------------------------------
# DATABASE CONNECTION
# --------------------------------------------------
def get_db():
    return sqlite3.connect("habits.db")


# --------------------------------------------------
# DATABASE INITIALIZATION (RUNS SAFELY)
# --------------------------------------------------
def init_db():
    conn = get_db()
    cursor = conn.cursor()

    # USERS TABLE
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            email TEXT UNIQUE,
            password TEXT
        )
    """)

    # HABITS TABLE
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS habits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            goal INTEGER,
            progress INTEGER DEFAULT 0,
            status TEXT DEFAULT 'Incomplete',
            user_id INTEGER
        )
    """)

    # PROGRESS LOG TABLE
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS progress_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            habit_id INTEGER,
            progress INTEGER,
            date TEXT,
            user_id INTEGER
        )
    """)

    conn.commit()
    conn.close()


init_db()


# --------------------------------------------------
# ANALYSIS LOGIC
# --------------------------------------------------
def calculate_user_behavior(user_id):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT h.goal, p.progress
        FROM habits h
        JOIN progress_log p ON h.id = p.habit_id
        WHERE h.user_id = ?
    """, (user_id,))

    records = cursor.fetchall()
    conn.close()

    if not records:
        return {
            "completion_rate": 0,
            "avg_progress": 0,
            "growth_state": "No data yet"
        }

    completed = 0
    total_progress = 0

    for goal, progress in records:
        total_progress += progress
        if progress >= goal:
            completed += 1

    completion_rate = round((completed / len(records)) * 100, 2)
    avg_progress = round(total_progress / len(records), 2)

    if completion_rate >= 75:
        growth = "High Growth User 📈"
    elif completion_rate >= 40:
        growth = "Moderate Growth User 📊"
    else:
        growth = "At-Risk User ⚠️"

    return {
        "completion_rate": completion_rate,
        "avg_progress": avg_progress,
        "growth_state": growth
    }

def generate_recommendation(behavior):
    rate = behavior["completion_rate"]

    if rate >= 75:
        return "🔥 Excellent consistency! Keep pushing forward."
    elif rate >= 40:
        return "⚡ Good progress. Try improving consistency."
    elif rate > 0:
        return "⚠️ Low consistency. Start small and stay regular."
    else:
        return "📌 Add habits and log progress to unlock insights."


def generate_daily_reminder():
    quotes = [
        "Small steps today create big success tomorrow.",
        "Consistency beats motivation.",
        "Your habits define your future.",
        "Discipline today equals freedom tomorrow."
    ]
    return quotes[date.today().day % len(quotes)]


def generate_future_description(behavior):
    rate = behavior["completion_rate"]

    if rate >= 75:
        return "🌟 Your future self is disciplined, confident, and successful."
    elif rate >= 40:
        return "📈 Your future shows steady growth. Stay focused."
    elif rate > 0:
        return "⚠️ Inconsistency may slow progress, but change is possible."
    else:
        return "🚀 Start building habits today to shape your future."


# --------------------------------------------------
# CHART DATA FUNCTIONS
# --------------------------------------------------
def get_progress_chart_data(user_id):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT date, progress
        FROM progress_log
        WHERE user_id = ?
        ORDER BY date
    """, (user_id,))

    data = cursor.fetchall()
    conn.close()

    dates = [row[0] for row in data]
    progress = [row[1] for row in data]

    return dates, progress


def get_completion_pie_data(user_id):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT status FROM habits WHERE user_id = ?
    """, (user_id,))

    rows = cursor.fetchall()
    conn.close()

    completed = sum(1 for r in rows if r[0] == "Completed")
    incomplete = sum(1 for r in rows if r[0] == "Incomplete")

    return completed, incomplete


def get_habit_comparison_data(user_id):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT name, progress FROM habits WHERE user_id = ?
    """, (user_id,))

    data = cursor.fetchall()
    conn.close()

    labels = [d[0] for d in data]
    values = [d[1] for d in data]

    return labels, values


# --------------------------------------------------
# ROUTES
# --------------------------------------------------
@app.route("/")
def welcome():
    return render_template("welcome.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        name = request.form.get("name")
        email = request.form["email"]
        password = request.form["password"]

        conn = get_db()
        cursor = conn.cursor()

        cursor.execute("SELECT id, password FROM users WHERE email = ?", (email,))
        user = cursor.fetchone()

        if user:
            if check_password_hash(user[1], password):
                session["user_id"] = user[0]
                conn.close()
                return redirect(url_for("dashboard"))
            else:
                conn.close()
                return render_template("login.html", error="Wrong password")

        hashed_pw = generate_password_hash(password)
        cursor.execute(
            "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
            (name, email, hashed_pw)
        )
        conn.commit()
        session["user_id"] = cursor.lastrowid
        conn.close()
        return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard", methods=["GET", "POST"])
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]
    conn = get_db()
    cursor = conn.cursor()

    if request.method == "POST":
        habit = request.form["habit"]
        goal = int(request.form["goal"])

        cursor.execute("""
            INSERT INTO habits (name, goal, progress, status, user_id)
            VALUES (?, ?, 0, 'Incomplete', ?)
        """, (habit, goal, user_id))

        conn.commit()

    cursor.execute("SELECT * FROM habits WHERE user_id = ?", (user_id,))
    habits = cursor.fetchall()
    conn.close()

    behavior = calculate_user_behavior(user_id)

    return render_template(
        "dashboard.html",
        habits=habits,
        behavior=behavior,
        recommendation=generate_recommendation(behavior),
        reminder=generate_daily_reminder(),
        future_description=generate_future_description(behavior)
    )


@app.route("/update/<int:habit_id>", methods=["POST"])
def update(habit_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    progress = int(request.form["progress"])
    today = date.today().isoformat()
    user_id = session["user_id"]

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT goal FROM habits WHERE id = ? AND user_id = ?",
        (habit_id, user_id)
    )
    row = cursor.fetchone()

    if not row:
        conn.close()
        return redirect(url_for("dashboard"))

    goal = row[0]
    status = "Completed" if progress >= goal else "Incomplete"

    cursor.execute("""
        UPDATE habits
        SET progress = ?, status = ?
        WHERE id = ? AND user_id = ?
    """, (progress, status, habit_id, user_id))

    cursor.execute("""
        INSERT INTO progress_log (habit_id, progress, date, user_id)
        VALUES (?, ?, ?, ?)
    """, (habit_id, progress, today, user_id))

    conn.commit()
    conn.close()

    return redirect(url_for("dashboard"))


@app.route("/progress")
def progress():
    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]

    chart_dates, chart_progress = get_progress_chart_data(user_id)
    completed_count, incomplete_count = get_completion_pie_data(user_id)
    habit_labels, habit_avg_progress = get_habit_comparison_data(user_id)

    return render_template(
        "progress.html",
        chart_dates=chart_dates,
        chart_progress=chart_progress,
        completed_count=completed_count,
        incomplete_count=incomplete_count,
        habit_labels=habit_labels,
        habit_avg_progress=habit_avg_progress
    )


@app.route("/profile")
def profile():
    if "user_id" not in session:
        return redirect("/login")

    user_id = session["user_id"]

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT name, email FROM users WHERE id = ?",
        (user_id,)
    )
    user_data = cursor.fetchone()
    conn.close()

    behavior = calculate_user_behavior(user_id)
    future_description = generate_future_description(behavior)

    user = {
        "name": user_data[0],
        "email": user_data[1]
    }

    return render_template(
        "profile.html",
        user=user,
        behavior=behavior,
        future_description=future_description
    )
# --------------------------------------------------
# RUN
# --------------------------------------------------
if __name__ == "__main__":
    app.run(debug=True)