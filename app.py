import json
import os
import secrets
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "questions.json"
DB_FILE = BASE_DIR / "quiz.db"
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
ALLOWED_IMAGE_EXTS = {"png", "jpg", "jpeg", "gif", "webp"}
ADMIN_PASSWORD = os.environ.get("QUIZ_ADMIN_PASSWORD", "admin")
TURSO_URL = os.environ.get("TURSO_DATABASE_URL")
TURSO_AUTH_TOKEN = os.environ.get("TURSO_AUTH_TOKEN", "")

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("QUIZ_SECRET_KEY", secrets.token_hex(16))
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB image cap


def _connect():
    if TURSO_URL:
        import libsql
        return libsql.connect(database=TURSO_URL, auth_token=TURSO_AUTH_TOKEN)
    return sqlite3.connect(DB_FILE)


def db_execute(sql, params=()):
    conn = _connect()
    try:
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


def db_query(sql, params=()):
    conn = _connect()
    try:
        cur = conn.execute(sql, params)
        cols = [d[0] for d in cur.description] if cur.description else []
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        conn.close()


def init_db():
    db_execute(
        """
        CREATE TABLE IF NOT EXISTS submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            student_id TEXT NOT NULL,
            year TEXT NOT NULL,
            department TEXT NOT NULL,
            score INTEGER NOT NULL,
            total INTEGER NOT NULL,
            submitted_at TEXT NOT NULL,
            answers_json TEXT NOT NULL
        )
        """
    )


init_db()


def load_questions():
    if not DATA_FILE.exists():
        return []
    with DATA_FILE.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_questions(questions):
    with DATA_FILE.open("w", encoding="utf-8") as f:
        json.dump(questions, f, ensure_ascii=False, indent=2)


def allowed_image(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE_EXTS


def save_uploaded_image(file_storage):
    if not file_storage or file_storage.filename == "":
        return None
    if not allowed_image(file_storage.filename):
        return None
    ext = file_storage.filename.rsplit(".", 1)[1].lower()
    name = f"{uuid.uuid4().hex}.{ext}"
    file_storage.save(UPLOAD_DIR / secure_filename(name))
    return name


def require_admin():
    if not session.get("is_admin"):
        abort(403)


@app.route("/")
def index():
    questions = load_questions()
    return render_template("index.html", count=len(questions))


@app.route("/quiz", methods=["GET", "POST"])
def quiz():
    questions = load_questions()
    if request.method == "POST":
        student_name = (request.form.get("student_name") or "").strip()
        student_id = (request.form.get("student_id") or "").strip()
        year = (request.form.get("year") or "").strip()
        department = (request.form.get("department") or "").strip()

        if not (student_name and student_id and year and department):
            flash("Please fill in your name, student ID, year, and department.", "error")
            return render_template(
                "quiz.html",
                questions=questions,
                form={
                    "student_name": student_name,
                    "student_id": student_id,
                    "year": year,
                    "department": department,
                },
            )

        score = 0
        details = []
        answers = []
        for q in questions:
            picked = request.form.get(f"q_{q['id']}")
            try:
                picked_idx = int(picked) if picked is not None else -1
            except ValueError:
                picked_idx = -1
            correct = picked_idx == q["answer"]
            if correct:
                score += 1
            details.append(
                {
                    "question": q["text"],
                    "image": q.get("image"),
                    "choices": q["choices"],
                    "picked": picked_idx,
                    "answer": q["answer"],
                    "correct": correct,
                }
            )
            answers.append({"qid": q["id"], "picked": picked_idx, "correct": correct})

        db_execute(
            "INSERT INTO submissions "
            "(name, student_id, year, department, score, total, submitted_at, answers_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                student_name,
                student_id,
                year,
                department,
                score,
                len(questions),
                datetime.utcnow().isoformat(timespec="seconds"),
                json.dumps(answers, ensure_ascii=False),
            ),
        )

        return render_template(
            "result.html",
            student_name=student_name,
            student_id=student_id,
            year=year,
            department=department,
            score=score,
            total=len(questions),
            details=details,
        )
    if not questions:
        flash("No questions yet. Ask the teacher to add some.", "warning")
        return redirect(url_for("index"))
    return render_template("quiz.html", questions=questions, form={})


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        if request.form.get("password") == ADMIN_PASSWORD:
            session["is_admin"] = True
            return redirect(url_for("admin"))
        flash("Wrong password.", "error")
    return render_template("admin_login.html")


@app.route("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return redirect(url_for("index"))


@app.route("/admin")
def admin():
    require_admin()
    return render_template("admin.html", questions=load_questions())


@app.route("/admin/results")
def admin_results():
    require_admin()
    rows = db_query(
        "SELECT id, name, student_id, year, department, score, total, submitted_at "
        "FROM submissions ORDER BY submitted_at DESC"
    )
    return render_template("results.html", submissions=rows)


@app.route("/admin/add", methods=["POST"])
def admin_add():
    require_admin()
    text = (request.form.get("text") or "").strip()
    choices = [(request.form.get(f"choice_{i}") or "").strip() for i in range(4)]
    try:
        answer = int(request.form.get("answer", "-1"))
    except ValueError:
        answer = -1

    if not text or any(not c for c in choices) or answer not in (0, 1, 2, 3):
        flash("Fill in the question, all 4 choices, and pick the correct answer.", "error")
        return redirect(url_for("admin"))

    image_name = save_uploaded_image(request.files.get("image"))

    questions = load_questions()
    questions.append(
        {
            "id": uuid.uuid4().hex[:8],
            "text": text,
            "choices": choices,
            "answer": answer,
            "image": image_name,
        }
    )
    save_questions(questions)
    flash("Question added.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/delete/<qid>", methods=["POST"])
def admin_delete(qid):
    require_admin()
    questions = load_questions()
    remaining = []
    for q in questions:
        if q["id"] == qid:
            if q.get("image"):
                try:
                    (UPLOAD_DIR / q["image"]).unlink(missing_ok=True)
                except OSError:
                    pass
            continue
        remaining.append(q)
    save_questions(remaining)
    flash("Question deleted.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/edit/<qid>", methods=["GET", "POST"])
def admin_edit(qid):
    require_admin()
    questions = load_questions()
    idx = next((i for i, q in enumerate(questions) if q["id"] == qid), None)
    if idx is None:
        flash("Question not found.", "error")
        return redirect(url_for("admin"))

    question = questions[idx]

    if request.method == "POST":
        text = (request.form.get("text") or "").strip()
        choices = [(request.form.get(f"choice_{i}") or "").strip() for i in range(4)]
        try:
            answer = int(request.form.get("answer", "-1"))
        except ValueError:
            answer = -1

        if not text or any(not c for c in choices) or answer not in (0, 1, 2, 3):
            flash("Fill in the question, all 4 choices, and pick the correct answer.", "error")
            return redirect(url_for("admin_edit", qid=qid))

        new_image = save_uploaded_image(request.files.get("image"))
        remove_image = request.form.get("remove_image") == "1"

        if new_image or remove_image:
            if question.get("image"):
                try:
                    (UPLOAD_DIR / question["image"]).unlink(missing_ok=True)
                except OSError:
                    pass
            question["image"] = new_image  # None if removed

        question["text"] = text
        question["choices"] = choices
        question["answer"] = answer
        save_questions(questions)
        flash("Question updated.", "success")
        return redirect(url_for("admin"))

    return render_template("edit.html", question=question)


@app.route("/admin/move/<qid>", methods=["POST"])
def admin_move(qid):
    require_admin()
    direction = request.form.get("direction")
    questions = load_questions()
    idx = next((i for i, q in enumerate(questions) if q["id"] == qid), None)
    if idx is None:
        flash("Question not found.", "error")
        return redirect(url_for("admin"))

    if direction == "up" and idx > 0:
        questions[idx - 1], questions[idx] = questions[idx], questions[idx - 1]
    elif direction == "down" and idx < len(questions) - 1:
        questions[idx + 1], questions[idx] = questions[idx], questions[idx + 1]
    else:
        return redirect(url_for("admin"))

    save_questions(questions)
    return redirect(url_for("admin"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
