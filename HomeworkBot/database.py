# ============================================================
#  database.py  —  PostgreSQL ma'lumotlar bazasi (guruh tizimi)
# ============================================================

import psycopg2
import psycopg2.extras
import psycopg2.errorcodes
from psycopg2.extras import RealDictCursor
from config import DATABASE_URL


def get_conn():
    conn = psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
    return conn


def init_db():
    conn = get_conn()
    c = conn.cursor()

    # Guruhlar jadvali
    c.execute("""
        CREATE TABLE IF NOT EXISTS groups (
            id         SERIAL PRIMARY KEY,
            name       TEXT NOT NULL UNIQUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # O'quvchilar jadvali
    c.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id          SERIAL PRIMARY KEY,
            name        TEXT NOT NULL,
            group_id    INTEGER,
            telegram_id BIGINT UNIQUE,
            parent_id   BIGINT,
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (group_id) REFERENCES groups(id)
        )
    """)

    # Vazifalar jadvali
    c.execute("""
        CREATE TABLE IF NOT EXISTS homeworks (
            id          SERIAL PRIMARY KEY,
            group_id    INTEGER NOT NULL,
            subject     TEXT NOT NULL,
            description TEXT NOT NULL,
            deadline    TIMESTAMP NOT NULL,
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (group_id) REFERENCES groups(id)
        )
    """)

    # Topshiriqlar jadvali
    c.execute("""
        CREATE TABLE IF NOT EXISTS submissions (
            id           SERIAL PRIMARY KEY,
            homework_id  INTEGER NOT NULL,
            student_id   INTEGER NOT NULL,
            file_id      TEXT,
            text_content TEXT,
            attempts     INTEGER DEFAULT 1,
            status       TEXT DEFAULT 'pending',
            comment      TEXT,
            submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (homework_id) REFERENCES homeworks(id),
            FOREIGN KEY (student_id)  REFERENCES students(id)
        )
    """)

    # Mas'ul shaxslar jadvali (bir o'quvchiga ko'p mas'ul shaxs)
    c.execute("""
        CREATE TABLE IF NOT EXISTS student_parents (
            id           SERIAL PRIMARY KEY,
            student_id   INTEGER NOT NULL,
            parent_id    BIGINT NOT NULL,
            label        TEXT DEFAULT '',
            UNIQUE(student_id, parent_id),
            FOREIGN KEY (student_id) REFERENCES students(id)
        )
    """)

    # Yordamchi ismlari jadvali
    c.execute("""
        CREATE TABLE IF NOT EXISTS assistant_names (
            assistant_id BIGINT PRIMARY KEY,
            name         TEXT NOT NULL
        )
    """)

    # Yordamchi — guruh biriktiruvi jadvali
    c.execute("""
        CREATE TABLE IF NOT EXISTS assistant_groups (
            assistant_id BIGINT NOT NULL,
            group_id     INTEGER NOT NULL,
            PRIMARY KEY (assistant_id, group_id),
            FOREIGN KEY (group_id) REFERENCES groups(id)
        )
    """)

    # Qayta vazifalar jadvali
    c.execute("""
        CREATE TABLE IF NOT EXISTS retry_homeworks (
            id              SERIAL PRIMARY KEY,
            original_hw_id  INTEGER NOT NULL,
            subject         TEXT NOT NULL,
            description     TEXT NOT NULL,
            deadline        TIMESTAMP NOT NULL,
            created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Qayta vazifa topshiriqlari
    c.execute("""
        CREATE TABLE IF NOT EXISTS retry_assignments (
            id              SERIAL PRIMARY KEY,
            retry_hw_id     INTEGER NOT NULL,
            student_id      INTEGER NOT NULL,
            status          TEXT DEFAULT 'pending',
            file_id         TEXT,
            text_content    TEXT,
            attempts        INTEGER DEFAULT 0,
            submitted_at    TIMESTAMP,
            FOREIGN KEY (retry_hw_id) REFERENCES retry_homeworks(id),
            FOREIGN KEY (student_id)  REFERENCES students(id)
        )
    """)

    conn.commit()
    c.close()
    conn.close()


# ─── YORDAMCHI CRUD ──────────────────────────────────────────

def assign_assistant_group(assistant_id, group_id):
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute(
            "INSERT INTO assistant_groups (assistant_id, group_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (assistant_id, group_id)
        )
        conn.commit()
        return True
    finally:
        conn.close()


def unassign_assistant_group(assistant_id, group_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "DELETE FROM assistant_groups WHERE assistant_id=%s AND group_id=%s",
        (assistant_id, group_id)
    )
    conn.commit()
    conn.close()


def get_assistant_groups(assistant_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT g.* FROM groups g
        JOIN assistant_groups ag ON g.id = ag.group_id
        WHERE ag.assistant_id = %s
        ORDER BY g.name
    """, (assistant_id,))
    rows = c.fetchall()
    conn.close()
    return rows


def get_all_assistant_assignments():
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT ag.assistant_id, g.id as group_id, g.name as group_name
        FROM assistant_groups ag
        JOIN groups g ON g.id = ag.group_id
        ORDER BY ag.assistant_id, g.name
    """)
    rows = c.fetchall()
    conn.close()
    return rows


# ─── YORDAMCHI ISMI CRUD ─────────────────────────────────────

def set_assistant_name(assistant_id, name):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """INSERT INTO assistant_names (assistant_id, name) VALUES (%s, %s)
           ON CONFLICT (assistant_id) DO UPDATE SET name = EXCLUDED.name""",
        (assistant_id, name)
    )
    conn.commit()
    conn.close()


def get_assistant_name(assistant_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT name FROM assistant_names WHERE assistant_id=%s", (assistant_id,))
    row = c.fetchone()
    conn.close()
    return row["name"] if row else str(assistant_id)


def get_all_assistant_names():
    """Barcha yordamchilar ID va ismlari"""
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM assistant_names")
    rows = c.fetchall()
    conn.close()
    return {r["assistant_id"]: r["name"] for r in rows}


# ─── MAS'UL SHAXS CRUD ──────────────────────────────────────

def add_student_parent(student_id, parent_id, label=""):
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute(
            "INSERT INTO student_parents (student_id, parent_id, label) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
            (student_id, parent_id, label)
        )
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        conn.close()


def remove_student_parent(student_id, parent_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "DELETE FROM student_parents WHERE student_id=%s AND parent_id=%s",
        (student_id, parent_id)
    )
    conn.commit()
    conn.close()


def get_student_parents(student_id):
    """O'quvchiga biriktirilgan barcha mas'ul shaxslar"""
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT * FROM student_parents WHERE student_id=%s ORDER BY id",
        (student_id,)
    )
    rows = c.fetchall()
    conn.close()
    return rows


# ─── GURUH CRUD ──────────────────────────────────────────────

def add_group(name):
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute("INSERT INTO groups (name) VALUES (%s) RETURNING id", (name,))
        gid = c.fetchone()["id"]
        conn.commit()
        return gid
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        return None
    finally:
        conn.close()


def get_all_groups():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM groups ORDER BY name")
    rows = c.fetchall()
    conn.close()
    return rows


def get_group(group_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM groups WHERE id=%s", (group_id,))
    row = c.fetchone()
    conn.close()
    return row


def delete_group(group_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM groups WHERE id=%s", (group_id,))
    conn.commit()
    conn.close()


# ─── O'QUVCHI CRUD ───────────────────────────────────────────

def add_student(name, group_id, telegram_id=None, parent_id=None):
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute(
            "INSERT INTO students (name, group_id, telegram_id, parent_id) VALUES (%s, %s, %s, %s)",
            (name, group_id, telegram_id, parent_id)
        )
        conn.commit()
        return True
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        return False
    finally:
        conn.close()


def get_all_students():
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT s.*, g.name as group_name
        FROM students s
        LEFT JOIN groups g ON s.group_id = g.id
        ORDER BY g.name, s.name
    """)
    rows = c.fetchall()
    conn.close()
    return rows


def get_students_by_group(group_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT * FROM students WHERE group_id=%s ORDER BY name", (group_id,)
    )
    rows = c.fetchall()
    conn.close()
    return rows


def get_student_by_telegram(telegram_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT s.*, g.name as group_name FROM students s LEFT JOIN groups g ON s.group_id=g.id WHERE s.telegram_id=%s",
        (telegram_id,)
    )
    row = c.fetchone()
    conn.close()
    return row


def link_student_telegram(student_id, telegram_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE students SET telegram_id=%s WHERE id=%s", (telegram_id, student_id))
    conn.commit()
    conn.close()


def link_parent(student_id, parent_telegram_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE students SET parent_id=%s WHERE id=%s", (parent_telegram_id, student_id))
    conn.commit()
    conn.close()


def move_student_to_group(student_id, group_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE students SET group_id=%s WHERE id=%s", (group_id, student_id))
    conn.commit()
    conn.close()


# ─── VAZIFA CRUD ─────────────────────────────────────────────

def add_homework(group_id, subject, description, deadline):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO homeworks (group_id, subject, description, deadline) VALUES (%s, %s, %s, %s) RETURNING id",
        (group_id, subject, description, deadline)
    )
    hw_id = c.fetchone()["id"]
    conn.commit()
    conn.close()
    return hw_id


def get_active_homeworks_by_group(group_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT * FROM homeworks WHERE group_id=%s AND deadline > NOW() ORDER BY deadline",
        (group_id,)
    )
    rows = c.fetchall()
    conn.close()
    return rows


def get_all_active_homeworks():
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT h.*, g.name as group_name
        FROM homeworks h
        JOIN groups g ON h.group_id = g.id
        WHERE h.deadline > NOW()
        ORDER BY g.name, h.deadline
    """)
    rows = c.fetchall()
    conn.close()
    return rows


def get_homework(hw_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM homeworks WHERE id=%s", (hw_id,))
    row = c.fetchone()
    conn.close()
    return row


# ─── TOPSHIRIQ CRUD ──────────────────────────────────────────

def get_submission(hw_id, student_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT * FROM submissions WHERE homework_id=%s AND student_id=%s",
        (hw_id, student_id)
    )
    row = c.fetchone()
    conn.close()
    return row


def upsert_submission(hw_id, student_id, file_id=None, text_content=None):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT id, attempts FROM submissions WHERE homework_id=%s AND student_id=%s",
        (hw_id, student_id)
    )
    existing = c.fetchone()
    if existing:
        c.execute(
            """UPDATE submissions SET file_id=%s, text_content=%s, status='pending',
               attempts=attempts+1, submitted_at=CURRENT_TIMESTAMP WHERE id=%s""",
            (file_id, text_content, existing["id"])
        )
        attempts = existing["attempts"] + 1
    else:
        c.execute(
            "INSERT INTO submissions (homework_id, student_id, file_id, text_content, attempts, status) VALUES (%s, %s, %s, %s, 1, 'pending')",
            (hw_id, student_id, file_id, text_content)
        )
        attempts = 1
    conn.commit()
    conn.close()
    return attempts


def set_submission_status(hw_id, student_id, status, comment=None):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "UPDATE submissions SET status=%s, comment=%s WHERE homework_id=%s AND student_id=%s",
        (status, comment, hw_id, student_id)
    )
    conn.commit()
    conn.close()


def get_pending_submissions():
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT s.*, st.name as student_name, h.subject, h.description, g.name as group_name
        FROM submissions s
        JOIN students st ON s.student_id = st.id
        JOIN homeworks h  ON s.homework_id = h.id
        JOIN groups g     ON h.group_id = g.id
        WHERE s.status = 'pending'
        ORDER BY s.submitted_at
    """)
    rows = c.fetchall()
    conn.close()
    return rows


def get_homework_report(hw_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM homeworks WHERE id=%s", (hw_id,))
    hw = c.fetchone()
    c.execute("SELECT * FROM students WHERE group_id=%s", (hw["group_id"],))
    all_students = c.fetchall()
    c.execute("SELECT * FROM submissions WHERE homework_id=%s", (hw_id,))
    submitted = c.fetchall()
    conn.close()
    submitted_ids = {r["student_id"] for r in submitted}
    not_submitted = [s for s in all_students if s["id"] not in submitted_ids]
    return submitted, not_submitted


def get_overdue_not_submitted():
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT h.id as hw_id, h.subject, h.deadline, h.group_id,
               st.id as student_id, st.name, st.telegram_id, st.parent_id
        FROM homeworks h
        JOIN students st ON st.group_id = h.group_id
        WHERE h.deadline < NOW()
          AND st.id NOT IN (
              SELECT student_id FROM submissions WHERE homework_id = h.id
          )
    """)
    rows = c.fetchall()
    conn.close()
    return rows


def get_pending_by_group(group_id):
    """Guruh bo'yicha pending topshiriqlar (guruhga berilgan vazifalar)"""
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT
            s.id           as sub_id,
            s.homework_id,
            s.student_id,
            s.file_id,
            s.text_content,
            s.attempts,
            s.status,
            s.comment,
            s.submitted_at,
            st.name        as student_name,
            st.telegram_id as student_tg,
            st.parent_id,
            h.subject,
            h.description  as hw_description,
            g.name         as group_name
        FROM submissions s
        JOIN students st ON s.student_id  = st.id
        JOIN homeworks h  ON s.homework_id = h.id
        JOIN groups g     ON h.group_id    = g.id
        WHERE s.status   = 'pending'
          AND h.group_id = %s
        ORDER BY s.submitted_at
    """, (group_id,))
    rows = c.fetchall()
    conn.close()
    return rows


def get_pending_individual_by_group(group_id):
    """Guruh o'quvchilariga ALOHIDA berilgan vazifalar — pending topshiriqlar"""
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT
            s.id           as sub_id,
            s.homework_id,
            s.student_id,
            s.file_id,
            s.text_content,
            s.attempts,
            s.status,
            s.comment,
            s.submitted_at,
            st.name        as student_name,
            st.telegram_id as student_tg,
            st.parent_id,
            h.subject,
            h.description  as hw_description,
            g.name         as group_name
        FROM submissions s
        JOIN students st ON s.student_id  = st.id
        JOIN homeworks h  ON s.homework_id = h.id
        JOIN groups g     ON st.group_id   = g.id
        WHERE s.status     = 'pending'
          AND st.group_id  = %s
          AND h.group_id  != %s
        ORDER BY s.submitted_at
    """, (group_id, group_id))
    rows = c.fetchall()
    conn.close()
    return rows


# ─── HAFTALIK VA OYLIK HISOBOT ───────────────────────────────

def get_report_data(days: int):
    """
    So'nggi `days` kun ichida berilgan vazifalar va ular bo'yicha
    o'quvchilarning holati.
    Qaytaradi: list of dict {hw, group_name, students: [{name, status}]}
    """
    conn = get_conn()
    c = conn.cursor()

    c.execute("""
        SELECT h.*, g.name as group_name
        FROM homeworks h
        JOIN groups g ON h.group_id = g.id
        WHERE h.created_at >= NOW() - INTERVAL '%s days'
        ORDER BY g.name, h.created_at
    """, (days,))
    homeworks = c.fetchall()

    result = []
    for hw in homeworks:
        c.execute(
            "SELECT * FROM students WHERE group_id=%s ORDER BY name",
            (hw["group_id"],)
        )
        all_students = c.fetchall()

        student_rows = []
        for st in all_students:
            c.execute(
                "SELECT status FROM submissions WHERE homework_id=%s AND student_id=%s",
                (hw["id"], st["id"])
            )
            sub = c.fetchone()
            status = sub["status"] if sub else "not_submitted"
            student_rows.append({"name": st["name"], "status": status})

        result.append({
            "hw_id": hw["id"],
            "subject": hw["subject"],
            "group_name": hw["group_name"],
            "deadline": hw["deadline"],
            "created_at": hw["created_at"],
            "students": student_rows,
        })

    conn.close()
    return result


# ─── HAFTALIK KUN BO'YICHA HISOBOT ──────────────────────────

def get_weekly_missed_by_day():
    """
    So'nggi 7 kun ichida berilgan vazifalar.
    Har bir kun uchun: {date, homeworks: [{hw_id, subject, group_id, group_name, missed_students: [{id, name, telegram_id, parent_id}]}]}
    missed = hech topshirmagan YOKI 3 urinish tugagan (wrong)
    """
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT h.*, g.name as group_name
        FROM homeworks h
        JOIN groups g ON h.group_id = g.id
        WHERE h.created_at >= NOW() - INTERVAL '7 days'
        ORDER BY DATE(h.created_at), h.id
    """)
    homeworks = c.fetchall()

    from collections import defaultdict
    days = defaultdict(list)

    for hw in homeworks:
        c.execute(
            "SELECT * FROM students WHERE group_id=%s ORDER BY name", (hw["group_id"],)
        )
        all_students = c.fetchall()

        missed = []
        for st in all_students:
            c.execute(
                "SELECT status, attempts FROM submissions WHERE homework_id=%s AND student_id=%s",
                (hw["id"], st["id"])
            )
            sub = c.fetchone()
            # Bajarmagan: topshirmagan yoki wrong (3 urinish tugagan)
            if not sub or sub["status"] in ("not_submitted", "missed", "wrong"):
                missed.append({
                    "id": st["id"],
                    "name": st["name"],
                    "telegram_id": st["telegram_id"],
                    "parent_id": st["parent_id"],
                })

        if missed:
            # PostgreSQL timestamp ni string ga o'tkazish
            date_key = str(hw["created_at"])[:10]  # "2025-05-27"
            days[date_key].append({
                "hw_id": hw["id"],
                "subject": hw["subject"],
                "group_id": hw["group_id"],
                "group_name": hw["group_name"],
                "missed_students": missed,
            })

    conn.close()
    # Sort by date
    return [(k, days[k]) for k in sorted(days.keys())]


def add_retry_homework(original_hw_id, student_ids, subject, description, deadline):
    """
    Bajarmaganlar uchun qayta vazifa yaratadi.
    """
    conn = get_conn()
    c = conn.cursor()

    c.execute(
        "INSERT INTO retry_homeworks (original_hw_id, subject, description, deadline) VALUES (%s, %s, %s, %s) RETURNING id",
        (original_hw_id, subject, description, deadline)
    )
    retry_id = c.fetchone()["id"]

    for sid in student_ids:
        c.execute(
            "INSERT INTO retry_assignments (retry_hw_id, student_id) VALUES (%s, %s)",
            (retry_id, sid)
        )

    conn.commit()
    conn.close()
    return retry_id


def get_retry_assignment(retry_hw_id, student_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT * FROM retry_assignments WHERE retry_hw_id=%s AND student_id=%s",
        (retry_hw_id, student_id)
    )
    row = c.fetchone()
    conn.close()
    return row


def get_student_active_retries(student_id):
    """O'quvchining topshirilmagan qayta vazifalari."""
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT ra.*, rh.subject, rh.description, rh.deadline, rh.original_hw_id
        FROM retry_assignments ra
        JOIN retry_homeworks rh ON ra.retry_hw_id = rh.id
        WHERE ra.student_id = %s AND ra.status = 'pending'
        ORDER BY rh.deadline
    """, (student_id,))
    rows = c.fetchall()
    conn.close()
    return rows


def submit_retry(retry_hw_id, student_id, file_id=None, text_content=None):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        UPDATE retry_assignments
        SET file_id=%s, text_content=%s, attempts=attempts+1, submitted_at=CURRENT_TIMESTAMP
        WHERE retry_hw_id=%s AND student_id=%s
    """, (file_id, text_content, retry_hw_id, student_id))
    conn.commit()
    conn.close()


def approve_retry(retry_hw_id, student_id):
    """
    Ustoz tasdiqlaydi:
    1. retry_assignments → status='correct'
    2. original submissions → status='correct'  (oylik hisobotga ta'sir qiladi)
    """
    conn = get_conn()
    c = conn.cursor()
    # retry_hw ning original_hw_id sini olamiz
    c.execute(
        "SELECT original_hw_id FROM retry_homeworks WHERE id=%s", (retry_hw_id,)
    )
    rh = c.fetchone()
    if rh:
        original_hw_id = rh["original_hw_id"]
        # Original submission bormi?
        c.execute(
            "SELECT id FROM submissions WHERE homework_id=%s AND student_id=%s",
            (original_hw_id, student_id)
        )
        existing = c.fetchone()
        if existing:
            c.execute(
                "UPDATE submissions SET status='correct', comment='Qayta topshirib bajardi' WHERE homework_id=%s AND student_id=%s",
                (original_hw_id, student_id)
            )
        else:
            # Topshirmagan bo'lsa yangi qator qo'shamiz
            c.execute(
                "INSERT INTO submissions (homework_id, student_id, status, attempts, comment) VALUES (%s, %s, 'correct', 1, 'Qayta topshirib bajardi')",
                (original_hw_id, student_id)
            )
        c.execute(
            "UPDATE retry_assignments SET status='correct' WHERE retry_hw_id=%s AND student_id=%s",
            (retry_hw_id, student_id)
        )
    conn.commit()
    conn.close()


def get_pending_retries():
    """Ustoz uchun: tekshirilmagan qayta topshiriqlar."""
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT ra.*, rh.subject, rh.original_hw_id,
               st.name as student_name, st.telegram_id, st.parent_id,
               g.name as group_name
        FROM retry_assignments ra
        JOIN retry_homeworks rh ON ra.retry_hw_id = rh.id
        JOIN students st ON ra.student_id = st.id
        LEFT JOIN groups g ON st.group_id = g.id
        WHERE ra.status = 'pending'
          AND ra.submitted_at IS NOT NULL
          AND (ra.file_id IS NOT NULL OR ra.text_content IS NOT NULL)
        ORDER BY ra.submitted_at
    """)
    rows = c.fetchall()
    conn.close()
    return rows


# ─── STATISTIKA ──────────────────────────────────────────────

def get_student_stats(student_id):
    """O'quvchining umumiy statistikasi."""
    conn = get_conn()
    c = conn.cursor()

    c.execute("""
        SELECT COUNT(*) as cnt FROM homeworks h
        JOIN students st ON st.group_id = h.group_id
        WHERE st.id = %s AND h.created_at >= NOW() - INTERVAL '30 days'
    """, (student_id,))
    total = c.fetchone()["cnt"]

    c.execute("""
        SELECT COUNT(*) as cnt FROM submissions
        WHERE student_id=%s AND status='correct'
        AND submitted_at >= NOW() - INTERVAL '30 days'
    """, (student_id,))
    correct = c.fetchone()["cnt"]

    c.execute("""
        SELECT COUNT(*) as cnt FROM submissions
        WHERE student_id=%s AND status='wrong'
        AND submitted_at >= NOW() - INTERVAL '30 days'
    """, (student_id,))
    wrong = c.fetchone()["cnt"]

    c.execute("""
        SELECT COUNT(*) as cnt FROM submissions
        WHERE student_id=%s AND status='pending'
        AND submitted_at >= NOW() - INTERVAL '30 days'
    """, (student_id,))
    pending = c.fetchone()["cnt"]

    missed = total - correct - wrong - pending
    if missed < 0:
        missed = 0

    percent = round((correct / total * 100)) if total > 0 else 0
    conn.close()
    return {
        "total": total, "correct": correct,
        "wrong": wrong, "pending": pending,
        "missed": missed, "percent": percent
    }


def get_group_stats(group_id):
    """Guruh statistikasi — so'nggi 30 kun."""
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT * FROM students WHERE group_id=%s ORDER BY name", (group_id,)
    )
    students = c.fetchall()
    conn.close()

    rows = []
    for st in students:
        s = get_student_stats(st["id"])
        rows.append({"name": st["name"], **s})

    return rows


def get_child_weekly_report(student_id):
    """Ota-ona uchun: farzandning haftalik hisoboti."""
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT s.*, g.name as group_name FROM students s LEFT JOIN groups g ON s.group_id=g.id WHERE s.id=%s",
        (student_id,)
    )
    student = c.fetchone()

    c.execute("""
        SELECT h.*, g.name as group_name
        FROM homeworks h
        JOIN groups g ON h.group_id = g.id
        WHERE h.group_id = %s AND h.created_at >= NOW() - INTERVAL '7 days'
        ORDER BY h.created_at
    """, (student["group_id"],))
    homeworks = c.fetchall()

    items = []
    for hw in homeworks:
        c.execute(
            "SELECT status FROM submissions WHERE homework_id=%s AND student_id=%s",
            (hw["id"], student_id)
        )
        sub = c.fetchone()
        status = sub["status"] if sub else "not_submitted"
        items.append({"subject": hw["subject"], "status": status,
                      "deadline": hw["deadline"]})

    conn.close()
    return {"student": dict(student), "homeworks": items}


def get_all_parents_for_weekly():
    """Yakshanba kuni barcha ota-onalarga yuborish uchun."""
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT * FROM students WHERE parent_id IS NOT NULL AND parent_id != 0"
    )
    students = c.fetchall()
    conn.close()
    return students


def get_homework_by_id_for_delete(hw_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM homeworks WHERE id=%s", (hw_id,))
    row = c.fetchone()
    conn.close()
    return row


def delete_homework(hw_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM submissions WHERE homework_id=%s", (hw_id,))
    c.execute("DELETE FROM homeworks WHERE id=%s", (hw_id,))
    conn.commit()
    conn.close()


def update_homework(hw_id, subject=None, description=None, deadline=None):
    conn = get_conn()
    c = conn.cursor()
    if subject:
        c.execute("UPDATE homeworks SET subject=%s WHERE id=%s", (subject, hw_id))
    if description:
        c.execute("UPDATE homeworks SET description=%s WHERE id=%s", (description, hw_id))
    if deadline:
        c.execute("UPDATE homeworks SET deadline=%s WHERE id=%s", (deadline, hw_id))
    conn.commit()
    conn.close()