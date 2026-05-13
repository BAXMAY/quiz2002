import json
import os
import secrets
import uuid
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
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
ALLOWED_IMAGE_EXTS = {"png", "jpg", "jpeg", "gif", "webp"}
ADMIN_PASSWORD = os.environ.get("QUIZ_ADMIN_PASSWORD", "admin")

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("QUIZ_SECRET_KEY", secrets.token_hex(16))
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB image cap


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
        student_name = (request.form.get("student_name") or "Student").strip()
        score = 0
        details = []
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
        return render_template(
            "result.html",
            student_name=student_name,
            score=score,
            total=len(questions),
            details=details,
        )
    if not questions:
        flash("No questions yet. Ask the teacher to add some.", "warning")
        return redirect(url_for("index"))
    return render_template("quiz.html", questions=questions)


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


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
