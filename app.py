import base64
import json
import os
import secrets
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

import requests
from flask import (
    Flask,
    Response,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from lesson_content import LESSON_PAGES

BASE_DIR = Path(__file__).resolve().parent
DB_FILE = BASE_DIR / "quiz.db"
ALLOWED_IMAGE_EXTS = {"png", "jpg", "jpeg", "gif", "webp"}
EXT_TO_MIME = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "gif": "image/gif",
    "webp": "image/webp",
}
ADMIN_PASSWORD = os.environ.get("QUIZ_ADMIN_PASSWORD", "admin")
TURSO_URL = os.environ.get("TURSO_DATABASE_URL")
TURSO_AUTH_TOKEN = os.environ.get("TURSO_AUTH_TOKEN", "")

DEFAULT_LANG = "th"
TRANSLATIONS = {
    "th": {
        "lang_name": "TH",
        "other_lang_name": "EN",
        "site_title": "แบบทดสอบนักเรียน",
        "nav_home": "หน้าหลัก",
        "nav_lesson": "บทเรียน",
        "nav_quiz": "ทำแบบทดสอบ",
        "nav_teacher": "ครูผู้สอน",
        "nav_admin": "ผู้ดูแลระบบ",
        "nav_logout": "ออกจากระบบ",
        "lesson_title": "บทเรียน",
        "page_n_of_m": "หน้า {n} จาก {m}",
        "previous": "ก่อนหน้า",
        "next": "ถัดไป",
        "done_to_quiz": "ไปทำแบบทดสอบ",
        "welcome": "ยินดีต้อนรับ!",
        "quiz_count": "แบบทดสอบนี้มีทั้งหมด {n} ข้อ",
        "start_quiz": "เริ่มทำแบบทดสอบ",
        "no_questions_msg": "ยังไม่มีคำถาม กรุณากลับมาใหม่ภายหลัง",
        "student_info": "ข้อมูลนักเรียน",
        "full_name": "ชื่อ-นามสกุล",
        "student_id": "รหัสนักเรียน",
        "year": "ชั้นปี",
        "select_year": "เลือกชั้นปี",
        "year_n": "ปี {n}",
        "department": "สาขาวิชา",
        "dept_placeholder": "เช่น วิทยาการคอมพิวเตอร์",
        "your_name_placeholder": "กรอกชื่อ-นามสกุล",
        "question_n": "ข้อที่ {n}",
        "submit_answers": "ส่งคำตอบ",
        "score_summary": "{name} คุณได้คะแนน {s} จาก {t} คะแนน",
        "id_year_dept": "รหัส: {sid} · ปี {y} · {d}",
        "correct": "ถูก",
        "wrong": "ผิด",
        "correct_answer": "คำตอบที่ถูกต้อง",
        "your_answer": "คำตอบของคุณ",
        "try_again": "ทำอีกครั้ง",
        "teacher_login": "เข้าสู่ระบบครูผู้สอน",
        "password": "รหัสผ่าน",
        "login": "เข้าสู่ระบบ",
        "default_password_hint": "รหัสผ่านเริ่มต้นคือ <code>admin</code> (กำหนดผ่านตัวแปร <code>QUIZ_ADMIN_PASSWORD</code>)",
        "view_student_results": "ดูผลคะแนนนักเรียน",
        "add_new_question": "เพิ่มคำถามใหม่",
        "question_text": "ข้อความคำถาม",
        "image_optional": "รูปภาพ (ไม่บังคับ, ไม่เกิน 5MB)",
        "choice_n": "ตัวเลือก {n}",
        "correct_answer_label": "คำตอบที่ถูกต้อง",
        "select_correct_choice": "เลือกตัวเลือกที่ถูกต้อง",
        "choice_n_label": "ตัวเลือก {n}",
        "add_question": "เพิ่มคำถาม",
        "existing_questions": "คำถามทั้งหมด ({n})",
        "no_questions_yet": "ยังไม่มีคำถาม",
        "up": "ขึ้น",
        "down": "ลง",
        "edit": "แก้ไข",
        "delete": "ลบ",
        "confirm_delete": "ลบคำถามนี้ใช่หรือไม่?",
        "edit_question": "แก้ไขคำถาม",
        "current_image": "รูปภาพปัจจุบัน:",
        "remove_current_image": "ลบรูปภาพปัจจุบัน",
        "replace_image": "เปลี่ยนรูปภาพ (ไม่บังคับ, ไม่เกิน 5MB)",
        "save_changes": "บันทึก",
        "cancel": "ยกเลิก",
        "student_results": "ผลคะแนนนักเรียน ({n})",
        "no_submissions": "ยังไม่มีการส่งแบบทดสอบ",
        "submitted": "ส่งเมื่อ",
        "name": "ชื่อ",
        "score": "คะแนน",
        "flash_no_questions": "ยังไม่มีคำถาม โปรดให้ครูเพิ่มคำถามก่อน",
        "flash_fill_student_info": "กรุณากรอกชื่อ รหัสนักเรียน ชั้นปี และสาขาวิชา",
        "flash_wrong_password": "รหัสผ่านไม่ถูกต้อง",
        "flash_fill_question": "กรุณากรอกคำถาม ตัวเลือกทั้ง 4 ข้อ และเลือกคำตอบที่ถูกต้อง",
        "flash_question_added": "เพิ่มคำถามแล้ว",
        "flash_question_deleted": "ลบคำถามแล้ว",
        "flash_question_not_found": "ไม่พบคำถาม",
        "flash_question_updated": "อัปเดตคำถามแล้ว",
    },
    "en": {
        "lang_name": "EN",
        "other_lang_name": "TH",
        "site_title": "Student Quiz",
        "nav_home": "Home",
        "nav_lesson": "Lesson",
        "nav_quiz": "Take Quiz",
        "nav_teacher": "Teacher",
        "nav_admin": "Admin",
        "nav_logout": "Logout",
        "lesson_title": "Lesson",
        "page_n_of_m": "Page {n} of {m}",
        "previous": "Previous",
        "next": "Next",
        "done_to_quiz": "Go to Quiz",
        "welcome": "Welcome!",
        "quiz_count": "This quiz has {n} question(s).",
        "start_quiz": "Start Quiz",
        "no_questions_msg": "No questions available yet. Please come back later.",
        "student_info": "Student Info",
        "full_name": "Full name",
        "student_id": "Student ID",
        "year": "Year",
        "select_year": "Select year",
        "year_n": "Year {n}",
        "department": "Department",
        "dept_placeholder": "e.g. Computer Science",
        "your_name_placeholder": "Enter your full name",
        "question_n": "Question {n}",
        "submit_answers": "Submit Answers",
        "score_summary": "{name}, you scored {s} out of {t}.",
        "id_year_dept": "ID: {sid} · Year {y} · {d}",
        "correct": "Correct",
        "wrong": "Wrong",
        "correct_answer": "correct answer",
        "your_answer": "your answer",
        "try_again": "Try Again",
        "teacher_login": "Teacher Login",
        "password": "Password",
        "login": "Login",
        "default_password_hint": "Default password is <code>admin</code> (set via <code>QUIZ_ADMIN_PASSWORD</code>)",
        "view_student_results": "View Student Results",
        "add_new_question": "Add a new question",
        "question_text": "Question text",
        "image_optional": "Image (optional, max 5MB)",
        "choice_n": "Choice {n}",
        "correct_answer_label": "Correct answer",
        "select_correct_choice": "Select the correct choice",
        "choice_n_label": "Choice {n}",
        "add_question": "Add Question",
        "existing_questions": "Existing questions ({n})",
        "no_questions_yet": "No questions yet.",
        "up": "Up",
        "down": "Down",
        "edit": "Edit",
        "delete": "Delete",
        "confirm_delete": "Delete this question?",
        "edit_question": "Edit question",
        "current_image": "Current image:",
        "remove_current_image": "Remove current image",
        "replace_image": "Replace image (optional, max 5MB)",
        "save_changes": "Save changes",
        "cancel": "Cancel",
        "student_results": "Student Results ({n})",
        "no_submissions": "No submissions yet.",
        "submitted": "Submitted",
        "name": "Name",
        "score": "Score",
        "flash_no_questions": "No questions yet. Ask the teacher to add some.",
        "flash_fill_student_info": "Please fill in your name, student ID, year, and department.",
        "flash_wrong_password": "Wrong password.",
        "flash_fill_question": "Fill in the question, all 4 choices, and pick the correct answer.",
        "flash_question_added": "Question added.",
        "flash_question_deleted": "Question deleted.",
        "flash_question_not_found": "Question not found.",
        "flash_question_updated": "Question updated.",
    },
}

app = Flask(__name__)
app.secret_key = os.environ.get("QUIZ_SECRET_KEY", secrets.token_hex(16))
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB image cap


# --- DB layer -------------------------------------------------------------
# When TURSO_DATABASE_URL is set we talk to Turso over its HTTP pipeline API
# (POST /v2/pipeline). No native libsql bindings, no replica file, no sync
# polling -- each request is one HTTPS call. Without TURSO_DATABASE_URL we
# fall back to a local sqlite3 file so dev keeps working.

_TURSO_HTTP_URL = (
    TURSO_URL.replace("libsql://", "https://", 1) + "/v2/pipeline"
    if TURSO_URL
    else None
)
_turso_session = requests.Session() if TURSO_URL else None


def _to_arg(value):
    if value is None:
        return {"type": "null", "value": None}
    if isinstance(value, bool):
        return {"type": "integer", "value": "1" if value else "0"}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    if isinstance(value, (bytes, bytearray)):
        return {"type": "blob", "base64": base64.b64encode(bytes(value)).decode("ascii")}
    return {"type": "text", "value": str(value)}


def _from_value(v):
    if v is None:
        return None
    t = v.get("type")
    if t == "null":
        return None
    if t == "integer":
        return int(v["value"])
    if t == "float":
        return float(v["value"])
    if t == "blob":
        return base64.b64decode(v["base64"])
    return v.get("value")


def _turso_run(sql, params):
    payload = {
        "requests": [
            {"type": "execute", "stmt": {"sql": sql, "args": [_to_arg(p) for p in params]}},
            {"type": "close"},
        ]
    }
    resp = _turso_session.post(
        _TURSO_HTTP_URL,
        headers={
            "Authorization": f"Bearer {TURSO_AUTH_TOKEN}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    first = data["results"][0]
    if first.get("type") == "error":
        raise RuntimeError(first["error"]["message"])
    return first["response"]["result"]


def db_execute(sql, params=()):
    if TURSO_URL:
        _turso_run(sql, params)
        return
    conn = sqlite3.connect(DB_FILE)
    try:
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


def db_query(sql, params=()):
    if TURSO_URL:
        result = _turso_run(sql, params)
        cols = [c["name"] for c in result.get("cols", [])]
        return [
            dict(zip(cols, [_from_value(v) for v in row]))
            for row in result.get("rows", [])
        ]
    conn = sqlite3.connect(DB_FILE)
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
    db_execute(
        """
        CREATE TABLE IF NOT EXISTS questions (
            id TEXT PRIMARY KEY,
            text TEXT NOT NULL,
            choices_json TEXT NOT NULL,
            answer INTEGER NOT NULL,
            image_blob BLOB,
            image_mime TEXT,
            position INTEGER NOT NULL
        )
        """
    )


init_db()


# --- Question helpers ------------------------------------------------------

def list_questions():
    rows = db_query(
        "SELECT id, text, choices_json, answer, image_mime, position "
        "FROM questions ORDER BY position, id"
    )
    return [
        {
            "id": r["id"],
            "text": r["text"],
            "choices": json.loads(r["choices_json"]),
            "answer": r["answer"],
            "has_image": r["image_mime"] is not None,
        }
        for r in rows
    ]


def get_question(qid):
    rows = db_query(
        "SELECT id, text, choices_json, answer, image_mime "
        "FROM questions WHERE id = ?",
        (qid,),
    )
    if not rows:
        return None
    r = rows[0]
    return {
        "id": r["id"],
        "text": r["text"],
        "choices": json.loads(r["choices_json"]),
        "answer": r["answer"],
        "has_image": r["image_mime"] is not None,
    }


def next_position():
    rows = db_query("SELECT COALESCE(MAX(position), -1) + 1 AS p FROM questions")
    return rows[0]["p"] if rows else 0


def add_question(text, choices, answer, image_data, image_mime):
    db_execute(
        "INSERT INTO questions (id, text, choices_json, answer, image_blob, image_mime, position) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            uuid.uuid4().hex[:8],
            text,
            json.dumps(choices, ensure_ascii=False),
            answer,
            image_data,
            image_mime,
            next_position(),
        ),
    )


def update_question(qid, text, choices, answer, image_data, image_mime, remove_image):
    db_execute(
        "UPDATE questions SET text=?, choices_json=?, answer=? WHERE id=?",
        (text, json.dumps(choices, ensure_ascii=False), answer, qid),
    )
    if remove_image:
        db_execute(
            "UPDATE questions SET image_blob=NULL, image_mime=NULL WHERE id=?",
            (qid,),
        )
    if image_data is not None:
        db_execute(
            "UPDATE questions SET image_blob=?, image_mime=? WHERE id=?",
            (image_data, image_mime, qid),
        )


def delete_question(qid):
    db_execute("DELETE FROM questions WHERE id=?", (qid,))


def move_question(qid, direction):
    rows = db_query("SELECT id, position FROM questions ORDER BY position, id")
    ids = [r["id"] for r in rows]
    if qid not in ids:
        return
    idx = ids.index(qid)
    if direction == "up" and idx > 0:
        a, b = rows[idx - 1], rows[idx]
    elif direction == "down" and idx < len(rows) - 1:
        a, b = rows[idx], rows[idx + 1]
    else:
        return
    db_execute("UPDATE questions SET position=? WHERE id=?", (b["position"], a["id"]))
    db_execute("UPDATE questions SET position=? WHERE id=?", (a["position"], b["id"]))


# --- Image upload helpers --------------------------------------------------

def read_uploaded_image(file_storage):
    """Return (bytes, mime) for a Werkzeug FileStorage, or (None, None)."""
    if not file_storage or not file_storage.filename:
        return None, None
    if "." not in file_storage.filename:
        return None, None
    ext = file_storage.filename.rsplit(".", 1)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        return None, None
    data = file_storage.read()
    if not data:
        return None, None
    mime = file_storage.mimetype or EXT_TO_MIME.get(ext, "application/octet-stream")
    return data, mime


def require_admin():
    if not session.get("is_admin"):
        abort(403)


# --- i18n ------------------------------------------------------------------

def current_lang():
    lang = session.get("lang", DEFAULT_LANG)
    return lang if lang in TRANSLATIONS else DEFAULT_LANG


def t(key, **kwargs):
    s = TRANSLATIONS[current_lang()].get(key, key)
    if kwargs:
        try:
            s = s.format(**kwargs)
        except (KeyError, IndexError):
            pass
    return s


@app.context_processor
def inject_i18n():
    lang = current_lang()
    other = "en" if lang == "th" else "th"
    return {
        "t": t,
        "current_lang": lang,
        "other_lang": other,
    }


@app.route("/lang/<code>")
def set_lang(code):
    if code in TRANSLATIONS:
        session["lang"] = code
    return redirect(request.referrer or url_for("index"))


# --- Routes ----------------------------------------------------------------

@app.route("/")
def index():
    questions = list_questions()
    return render_template("index.html", count=len(questions))


@app.route("/lesson")
def lesson_index():
    return redirect(url_for("lesson_page", n=1))


@app.route("/lesson/<int:n>")
def lesson_page(n):
    if n < 1 or n > len(LESSON_PAGES):
        return redirect(url_for("lesson_page", n=1))
    page = LESSON_PAGES[n - 1]
    return render_template(
        "lesson.html",
        page=page,
        n=n,
        total=len(LESSON_PAGES),
        prev_n=n - 1 if n > 1 else None,
        next_n=n + 1 if n < len(LESSON_PAGES) else None,
    )


@app.route("/quiz", methods=["GET", "POST"])
def quiz():
    questions = list_questions()
    if request.method == "POST":
        student_name = (request.form.get("student_name") or "").strip()
        student_id = (request.form.get("student_id") or "").strip()
        year = (request.form.get("year") or "").strip()
        department = (request.form.get("department") or "").strip()

        if not (student_name and student_id and year and department):
            flash(t("flash_fill_student_info"), "error")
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
                    "id": q["id"],
                    "question": q["text"],
                    "has_image": q["has_image"],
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
        flash(t("flash_no_questions"), "warning")
        return redirect(url_for("index"))
    return render_template("quiz.html", questions=questions, form={})


@app.route("/question/<qid>/image")
def question_image(qid):
    rows = db_query(
        "SELECT image_blob, image_mime FROM questions WHERE id = ?",
        (qid,),
    )
    if not rows or not rows[0]["image_blob"]:
        abort(404)
    return Response(
        rows[0]["image_blob"],
        mimetype=rows[0]["image_mime"] or "application/octet-stream",
    )


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        if request.form.get("password") == ADMIN_PASSWORD:
            session["is_admin"] = True
            return redirect(url_for("admin"))
        flash(t("flash_wrong_password"), "error")
    return render_template("admin_login.html")


@app.route("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return redirect(url_for("index"))


@app.route("/admin")
def admin():
    require_admin()
    return render_template("admin.html", questions=list_questions())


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
        flash(t("flash_fill_question"), "error")
        return redirect(url_for("admin"))

    image_data, image_mime = read_uploaded_image(request.files.get("image"))
    add_question(text, choices, answer, image_data, image_mime)
    flash(t("flash_question_added"), "success")
    return redirect(url_for("admin"))


@app.route("/admin/delete/<qid>", methods=["POST"])
def admin_delete(qid):
    require_admin()
    delete_question(qid)
    flash(t("flash_question_deleted"), "success")
    return redirect(url_for("admin"))


@app.route("/admin/edit/<qid>", methods=["GET", "POST"])
def admin_edit(qid):
    require_admin()
    question = get_question(qid)
    if question is None:
        flash(t("flash_question_not_found"), "error")
        return redirect(url_for("admin"))

    if request.method == "POST":
        text = (request.form.get("text") or "").strip()
        choices = [(request.form.get(f"choice_{i}") or "").strip() for i in range(4)]
        try:
            answer = int(request.form.get("answer", "-1"))
        except ValueError:
            answer = -1

        if not text or any(not c for c in choices) or answer not in (0, 1, 2, 3):
            flash(t("flash_fill_question"), "error")
            return redirect(url_for("admin_edit", qid=qid))

        image_data, image_mime = read_uploaded_image(request.files.get("image"))
        remove_image = request.form.get("remove_image") == "1"
        update_question(qid, text, choices, answer, image_data, image_mime, remove_image)
        flash(t("flash_question_updated"), "success")
        return redirect(url_for("admin"))

    return render_template("edit.html", question=question)


@app.route("/admin/move/<qid>", methods=["POST"])
def admin_move(qid):
    require_admin()
    direction = request.form.get("direction")
    move_question(qid, direction)
    return redirect(url_for("admin"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
