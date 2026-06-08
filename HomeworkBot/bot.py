# ============================================================
#  bot.py  —  Asosiy Telegram bot (guruh tizimi bilan)
# ============================================================

import logging
from datetime import datetime, timedelta

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup, ReplyKeyboardRemove
)
from telegram.ext import (
    ApplicationBuilder, CommandHandler, MessageHandler,
    CallbackQueryHandler, ConversationHandler, ContextTypes, filters
)

from config import BOT_TOKEN, TEACHER_ID, MAX_ATTEMPTS, ASSISTANT_IDS
from database import (
    init_db,
    add_group, get_all_groups, get_group, delete_group,
    add_student, get_all_students, get_students_by_group,
    get_student_by_telegram, link_student_telegram, link_parent, move_student_to_group,
    add_homework, get_active_homeworks_by_group, get_all_active_homeworks,
    get_homework, get_submission, upsert_submission, set_submission_status,
    get_pending_submissions, get_homework_report,
    get_pending_by_group, get_pending_individual_by_group,
    assign_assistant_group, unassign_assistant_group,
    get_assistant_groups, get_all_assistant_assignments,
    add_student_parent, remove_student_parent, get_student_parents,
    set_assistant_name, get_assistant_name, get_all_assistant_names,
    get_report_data,
    get_weekly_missed_by_day, add_retry_homework,
    get_retry_assignment, get_student_active_retries,
    submit_retry, approve_retry, get_pending_retries,
    get_student_stats, get_group_stats, get_child_weekly_report,
    get_all_parents_for_weekly, delete_homework, update_homework,
    get_homework_by_id_for_delete
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ───1 Conversation states ──────────────────────────────────────
(
    ADD_GROUP_NAME,
    ADD_STUDENT_NAME, ADD_STUDENT_GROUP, ADD_STUDENT_PARENT,
    LINK_CHOOSE_GROUP, LINK_CHOOSE_STUDENT, LINK_TG_ID,
    MOVE_CHOOSE_STUDENT, MOVE_CHOOSE_GROUP,
    HW_TARGET_TYPE, HW_CHOOSE_GROUP, HW_CHOOSE_STUDENT_IND,
    HW_SUBJECT, HW_DESCRIPTION, HW_DEADLINE,
    SUBMIT_CHOOSE_HW, SUBMIT_CONTENT,
    ASST_CHECK_TYPE, ASST_CHOOSE_GROUP,
    ASSIGN_CHOOSE_ASST, ASSIGN_CHOOSE_GROUP, ASSIGN_ACTION,
    LPAR_CHOOSE_GROUP, LPAR_CHOOSE_STUDENT, LPAR_TG_ID,
    ASST_REPORT_CHOOSE,
    RETRY_HW_SUBJECT, RETRY_HW_DESC, RETRY_HW_DEADLINE,
    RETRY_SUBMIT_CHOOSE, RETRY_SUBMIT_CONTENT,
    DELETE_HW_CHOOSE,
    EDIT_HW_CHOOSE, EDIT_HW_FIELD, EDIT_HW_VALUE,
) = range(35)

DAYS_UZ = {
    "Monday": "Dushanba", "Tuesday": "Seshanba", "Wednesday": "Chorshanba",
    "Thursday": "Payshanba", "Friday": "Juma", "Saturday": "Shanba", "Sunday": "Yakshanba"
}


def is_teacher(uid): return uid == TEACHER_ID
def is_assistant(uid): return uid in ASSISTANT_IDS
def is_staff(uid): return uid == TEACHER_ID or uid in ASSISTANT_IDS


def teacher_only(func):
    async def wrapper(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if not is_teacher(update.effective_user.id):
            await update.message.reply_text("⛔ Bu buyruq faqat ustoz uchun.")
            return
        return await func(update, ctx)
    wrapper.__name__ = func.__name__
    return wrapper


def staff_only(func):
    async def wrapper(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if not is_staff(update.effective_user.id):
            await update.message.reply_text("⛔ Bu buyruq faqat ustoz va assistantlar uchun.")
            return
        return await func(update, ctx)
    wrapper.__name__ = func.__name__
    return wrapper


async def notify_parent(app, parent_id, text):
    if parent_id:
        try:
            await app.bot.send_message(chat_id=parent_id, text=text, parse_mode="HTML")
        except Exception as e:
            logger.warning(f"Ota-onaga xabar yuborib bo'lmadi: {e}")


async def notify_parents(app, student_id, text):
    parents = get_student_parents(student_id)
    for p in parents:
        try:
            await app.bot.send_message(chat_id=p["parent_id"], text=text, parse_mode="HTML")
        except Exception as e:
            logger.warning(f"Mas'ul shaxsga xabar yuborib bo'lmadi {p['parent_id']}: {e}")


def groups_keyboard():
    groups = get_all_groups()
    return [[g["name"]] for g in groups]


# ════════════════════════════════════════════════════════════
#  START
# ════════════════════════════════════════════════════════════

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if is_teacher(uid):
        text = (
            "👨‍🏫 <b>Ustoz paneli</b>\n\n"
            "📁 <b>Guruhlar:</b>\n"
            "/add_group — Yangi guruh yaratish\n"
            "/groups — Guruhlar ro'yxati\n\n"
            "👤 <b>O'quvchilar:</b>\n"
            "/add_student — O'quvchi qo'shish\n"
            "/link_student — O'quvchiga Telegram biriktirish\n"
            "/move_student — O'quvchini boshqa guruhga o'tkazish\n"
            "/students — Barcha o'quvchilar\n\n"
            "📚 <b>Vazifalar:</b>\n"
            "/new_hw — Uyga vazifa berish\n"
            "/pending — Tekshirilmagan vazifalar\n"
            "/report — Umumiy hisobot\n"
            "/period_report — Haftalik/Oylik hisobot\n"
            "/weekly_missed — Haftalik bajarmaganlar\n"
            "/asst_report — Yordamchi hisoboti\n"
            "/delete_hw — Vazifani o'chirish\n"
            "/edit_hw — Vazifani tahrirlash\n\n"
            "👥 <b>Yordamchilar:</b>\n"
            "/assign_assistant — Guruh biriktirish\n"
            "/assistants — Biriktiruvlar ro'yxati\n\n"
            "👨‍👩‍👧 <b>Mas'ul shaxslar:</b>\n"
            "/link_parent — Mas'ul shaxs biriktirish\n\n"
            "📊 <b>Statistika:</b>\n"
            "/group_stats — Guruh statistikasi"
        )
        await update.message.reply_text(text, parse_mode="HTML")

    elif is_assistant(uid):
        keyboard = ReplyKeyboardMarkup(
            [["📋 Vazifalarni tekshirish", "📊 Hisobot"]],
            resize_keyboard=True
        )
        await update.message.reply_text(
            "👨‍🏫 <b>Yordamchi ustoz paneli</b>\n\n"
            "📋 Vazifalarni tekshirish — topshirilgan ishlarni ko'rish\n"
            "📊 Hisobot — guruhlar kesimida holat",
            parse_mode="HTML",
            reply_markup=keyboard
        )

    else:
        student = get_student_by_telegram(uid)
        if student:
            text = (
                f"Salom, <b>{student['name']}</b>! 📚\n"
                f"Guruh: <b>{student['group_name']}</b>\n\n"
                "/homeworks — Vazifalarimni ko'rish\n"
                "/send_hw — Vazifa topshirish\n"
                "/send_retry — Qayta vazifa topshirish\n"
                "/my_stats — Mening statistikam"
            )
        else:
            text = "Salom! Siz ro'yxatda yo'qsiz. Ustozingizdan so'rang."
        await update.message.reply_text(text, parse_mode="HTML")


# ════════════════════════════════════════════════════════════
#  GURUH
# ════════════════════════════════════════════════════════════

@teacher_only
async def add_group_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📁 Yangi guruh nomini kiriting:\n(masalan: 9-A, 10-B, Matematika kursi)",
        reply_markup=ReplyKeyboardRemove()
    )
    return ADD_GROUP_NAME


async def add_group_name(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    name = update.message.text.strip()
    gid = add_group(name)
    if gid:
        await update.message.reply_text(f"✅ <b>{name}</b> guruhi yaratildi!", parse_mode="HTML")
    else:
        await update.message.reply_text(f"⚠️ <b>{name}</b> guruh allaqachon mavjud.", parse_mode="HTML")
    return ConversationHandler.END


@teacher_only
async def groups_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    groups = get_all_groups()
    if not groups:
        await update.message.reply_text("Guruhlar yo'q. /add_group bilan yarating.")
        return
    text = "📁 <b>Guruhlar:</b>\n\n"
    for g in groups:
        students = get_students_by_group(g["id"])
        text += f"• <b>{g['name']}</b> — {len(students)} ta o'quvchi\n"
    await update.message.reply_text(text, parse_mode="HTML")


# ════════════════════════════════════════════════════════════
#  O'QUVCHI
# ════════════════════════════════════════════════════════════

@staff_only
async def add_student_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    groups = get_all_groups()
    if not groups:
        await update.message.reply_text("Avval guruh yarating: /add_group")
        return ConversationHandler.END
    await update.message.reply_text(
        "👤 O'quvchining to'liq ismini kiriting:",
        reply_markup=ReplyKeyboardRemove()
    )
    return ADD_STUDENT_NAME


async def add_student_name(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data["new_student_name"] = update.message.text.strip()
    await update.message.reply_text(
        "📁 Qaysi guruhga qo'shilsin?",
        reply_markup=ReplyKeyboardMarkup(groups_keyboard(), one_time_keyboard=True)
    )
    return ADD_STUDENT_GROUP


async def add_student_group(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    gname = update.message.text.strip()
    groups = get_all_groups()
    group = next((g for g in groups if g["name"] == gname), None)
    if not group:
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return ADD_STUDENT_GROUP
    ctx.user_data["new_student_group_id"] = group["id"]
    ctx.user_data["new_student_group_name"] = group["name"]
    await update.message.reply_text(
        f"👨‍👩‍👧 Mas'ul shaxs Telegram ID sini kiriting:\n"
        f"(Yo'q bo'lsa /skip yozing — keyinroq /link_parent orqali qo'shsa bo'ladi)\n\n"
        f"Nom ham qo'shmoqchi bo'lsangiz: <code>ID Ism</code>\n"
        f"Masalan: <code>123456789 Ota</code>",
        parse_mode="HTML",
        reply_markup=ReplyKeyboardRemove()
    )
    return ADD_STUDENT_PARENT


async def add_student_parent_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    name = ctx.user_data["new_student_name"]
    group_id = ctx.user_data["new_student_group_id"]
    group_name = ctx.user_data["new_student_group_name"]

    from database import get_conn as _gc
    conn = _gc()
    cur = conn.execute(
        "INSERT INTO students (name, group_id) VALUES (?,?)", (name, group_id)
    )
    student_id = cur.lastrowid
    conn.commit()
    conn.close()

    parent_text = ""
    if text.lower() != "/skip":
        parts = text.split(None, 1)
        try:
            parent_id = int(parts[0])
            label = parts[1] if len(parts) > 1 else ""
            add_student_parent(student_id, parent_id, label)
            parent_text = f"\n👨‍👩‍👧 Mas'ul shaxs: <code>{parent_id}</code> {label}"
        except ValueError:
            parent_text = "\n⚠️ Mas'ul shaxs ID si noto'g'ri — keyinroq /link_parent orqali qo'shing."

    await update.message.reply_text(
        f"✅ <b>{name}</b> — <b>{group_name}</b> guruhiga qo'shildi!{parent_text}\n\n"
        f"Telegram ID biriktirish uchun: /link_student",
        parse_mode="HTML", reply_markup=ReplyKeyboardRemove()
    )
    return ConversationHandler.END


@staff_only
async def link_student_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    groups = get_all_groups()
    if not groups:
        await update.message.reply_text("Guruhlar yo'q.")
        return ConversationHandler.END
    await update.message.reply_text(
        "📁 Qaysi guruh?",
        reply_markup=ReplyKeyboardMarkup(groups_keyboard(), one_time_keyboard=True)
    )
    return LINK_CHOOSE_GROUP


async def link_choose_group(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    name = update.message.text.strip()
    groups = get_all_groups()
    group = next((g for g in groups if g["name"] == name), None)
    if not group:
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return LINK_CHOOSE_GROUP
    students = get_students_by_group(group["id"])
    if not students:
        await update.message.reply_text("Bu guruhda o'quvchi yo'q.")
        return ConversationHandler.END
    ctx.user_data["link_group_id"] = group["id"]
    keyboard = [[s["name"]] for s in students]
    await update.message.reply_text(
        "👤 Qaysi o'quvchi?",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True)
    )
    return LINK_CHOOSE_STUDENT


async def link_choose_student(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    sname = update.message.text.strip()
    students = get_students_by_group(ctx.user_data["link_group_id"])
    student = next((s for s in students if s["name"] == sname), None)
    if not student:
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return LINK_CHOOSE_STUDENT
    ctx.user_data["link_student_id"] = student["id"]
    ctx.user_data["link_student_name"] = student["name"]
    await update.message.reply_text(
        f"<b>{student['name']}</b> ning Telegram ID sini kiriting\n"
        f"(O'quvchi @userinfobot ga yozib ID olsin):",
        parse_mode="HTML", reply_markup=ReplyKeyboardRemove()
    )
    return LINK_TG_ID


async def link_tg_id(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        tg_id = int(update.message.text.strip())
    except ValueError:
        await update.message.reply_text("Raqam kiriting.")
        return LINK_TG_ID
    link_student_telegram(ctx.user_data["link_student_id"], tg_id)
    await update.message.reply_text(
        f"✅ <b>{ctx.user_data['link_student_name']}</b> ga Telegram ID biriktirildi.",
        parse_mode="HTML"
    )
    return ConversationHandler.END


@staff_only
async def move_student_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    students = get_all_students()
    if not students:
        await update.message.reply_text("O'quvchilar yo'q.")
        return ConversationHandler.END
    keyboard = [[f"{s['name']} ({s['group_name'] or 'Guruhsiz'})"] for s in students]
    await update.message.reply_text(
        "👤 Qaysi o'quvchini ko'chirmoqchisiz?",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True)
    )
    return MOVE_CHOOSE_STUDENT


async def move_choose_student(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    students = get_all_students()
    student = next((s for s in students if f"{s['name']} ({s['group_name'] or 'Guruhsiz'})" == text), None)
    if not student:
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return MOVE_CHOOSE_STUDENT
    ctx.user_data["move_student_id"] = student["id"]
    ctx.user_data["move_student_name"] = student["name"]
    await update.message.reply_text(
        f"📁 <b>{student['name']}</b> ni qaysi guruhga o'tkazasiz?",
        parse_mode="HTML",
        reply_markup=ReplyKeyboardMarkup(groups_keyboard(), one_time_keyboard=True)
    )
    return MOVE_CHOOSE_GROUP


async def move_choose_group(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    gname = update.message.text.strip()
    groups = get_all_groups()
    group = next((g for g in groups if g["name"] == gname), None)
    if not group:
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return MOVE_CHOOSE_GROUP
    move_student_to_group(ctx.user_data["move_student_id"], group["id"])
    await update.message.reply_text(
        f"✅ <b>{ctx.user_data['move_student_name']}</b> → <b>{gname}</b> guruhiga o'tkazildi.",
        parse_mode="HTML", reply_markup=ReplyKeyboardRemove()
    )
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════
#  VAZIFA BERISH
# ════════════════════════════════════════════════════════════

@staff_only
async def new_hw_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    groups = get_all_groups()
    if not groups:
        await update.message.reply_text("Avval guruh yarating: /add_group")
        return ConversationHandler.END
    keyboard = [["📁 Guruhga", "👤 Alohida o'quvchiga"]]
    await update.message.reply_text(
        "Vazifani kimga berasiz?",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True)
    )
    return HW_TARGET_TYPE


async def hw_target_type(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    choice = update.message.text.strip()
    if choice == "📁 Guruhga":
        ctx.user_data["hw_individual"] = False
        await update.message.reply_text(
            "📁 Qaysi guruhga?",
            reply_markup=ReplyKeyboardMarkup(groups_keyboard(), one_time_keyboard=True)
        )
        return HW_CHOOSE_GROUP
    elif choice == "👤 Alohida o'quvchiga":
        ctx.user_data["hw_individual"] = True
        students = get_all_students()
        if not students:
            await update.message.reply_text("O'quvchilar yo'q.")
            return ConversationHandler.END
        keyboard = [[f"{s['name']} ({s['group_name'] or 'Guruhsiz'})"] for s in students]
        await update.message.reply_text(
            "👤 Qaysi o'quvchiga?",
            reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True)
        )
        return HW_CHOOSE_STUDENT_IND
    else:
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return HW_TARGET_TYPE


async def hw_choose_student_ind(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    students = get_all_students()
    student = next((s for s in students if f"{s['name']} ({s['group_name'] or 'Guruhsiz'})" == text), None)
    if not student:
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return HW_CHOOSE_STUDENT_IND
    ctx.user_data["hw_group_id"] = student["group_id"]
    ctx.user_data["hw_group_name"] = student["group_name"] or "Guruhsiz"
    ctx.user_data["hw_target_student_id"] = student["id"]
    ctx.user_data["hw_target_student_name"] = student["name"]
    ctx.user_data["hw_target_student_tg"] = student["telegram_id"]
    await update.message.reply_text(
        f"📖 <b>{student['name']}</b> uchun mavzu kiriting:",
        parse_mode="HTML", reply_markup=ReplyKeyboardRemove()
    )
    return HW_SUBJECT


async def hw_choose_group(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    gname = update.message.text.strip()
    groups = get_all_groups()
    group = next((g for g in groups if g["name"] == gname), None)
    if not group:
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return HW_CHOOSE_GROUP
    ctx.user_data["hw_group_id"] = group["id"]
    ctx.user_data["hw_group_name"] = group["name"]
    await update.message.reply_text(
        f"📖 <b>{group['name']}</b> uchun mavzu kiriting:",
        parse_mode="HTML", reply_markup=ReplyKeyboardRemove()
    )
    return HW_SUBJECT


async def hw_subject(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data["hw_subject"] = update.message.text.strip()
    await update.message.reply_text("📝 Vazifa tavsifini kiriting:")
    return HW_DESCRIPTION


async def hw_description(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data["hw_desc"] = update.message.text.strip()
    keyboard = [["24 soat", "48 soat"], ["72 soat", "1 hafta"]]
    await update.message.reply_text(
        "⏰ Muddat tanlang:",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True)
    )
    return HW_DEADLINE


async def hw_deadline(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    hours_map = {"24 soat": 24, "48 soat": 48, "72 soat": 72, "1 hafta": 168}
    hours = hours_map.get(update.message.text.strip())
    if not hours:
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return HW_DEADLINE

    deadline = datetime.now() + timedelta(hours=hours)
    hw_id = add_homework(
        ctx.user_data["hw_group_id"],
        ctx.user_data["hw_subject"],
        ctx.user_data["hw_desc"],
        deadline.strftime("%Y-%m-%d %H:%M:%S")
    )

    if ctx.user_data.get("hw_individual"):
        tg_id = ctx.user_data.get("hw_target_student_tg")
        sname = ctx.user_data.get("hw_target_student_name")
        if tg_id:
            try:
                await ctx.bot.send_message(
                    chat_id=tg_id,
                    text=(
                        f"📚 <b>Sizga alohida uyga vazifa!</b>\n\n"
                        f"📖 Mavzu: <b>{ctx.user_data['hw_subject']}</b>\n"
                        f"📝 {ctx.user_data['hw_desc']}\n"
                        f"⏰ Muddat: {deadline.strftime('%d.%m.%Y %H:%M')}\n\n"
                        f"/send_hw orqali yuboring."
                    ),
                    parse_mode="HTML"
                )
            except Exception as e:
                logger.warning(f"Xabar yuborib bo'lmadi {sname}: {e}")
        await update.message.reply_text(
            f"✅ <b>{sname}</b> ga alohida vazifa berildi!\n"
            f"⏰ {deadline.strftime('%d.%m.%Y %H:%M')}",
            parse_mode="HTML", reply_markup=ReplyKeyboardRemove()
        )
    else:
        students = get_students_by_group(ctx.user_data["hw_group_id"])
        sent = 0
        for s in students:
            if s["telegram_id"]:
                try:
                    await ctx.bot.send_message(
                        chat_id=s["telegram_id"],
                        text=(
                            f"📚 <b>Yangi uyga vazifa!</b>\n\n"
                            f"📁 Guruh: <b>{ctx.user_data['hw_group_name']}</b>\n"
                            f"📖 Mavzu: <b>{ctx.user_data['hw_subject']}</b>\n"
                            f"📝 {ctx.user_data['hw_desc']}\n"
                            f"⏰ Muddat: {deadline.strftime('%d.%m.%Y %H:%M')}\n\n"
                            f"/send_hw orqali yuboring."
                        ),
                        parse_mode="HTML"
                    )
                    sent += 1
                except Exception as e:
                    logger.warning(f"Xabar yuborib bo'lmadi {s['name']}: {e}")
        await update.message.reply_text(
            f"✅ Vazifa yaratildi! (ID: {hw_id})\n"
            f"📨 {sent}/{len(students)} o'quvchiga xabar yuborildi.\n"
            f"⏰ {deadline.strftime('%d.%m.%Y %H:%M')}",
            reply_markup=ReplyKeyboardRemove()
        )
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════
#  VAZIFA TOPSHIRISH
# ════════════════════════════════════════════════════════════

async def send_hw_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    student = get_student_by_telegram(update.effective_user.id)
    if not student:
        await update.message.reply_text("Siz ro'yxatda yo'qsiz.")
        return ConversationHandler.END
    homeworks = get_active_homeworks_by_group(student["group_id"])
    if not homeworks:
        await update.message.reply_text("Hozircha aktiv uyga vazifa yo'q.")
        return ConversationHandler.END
    keyboard = []
    for hw in homeworks:
        sub = get_submission(hw["id"], student["id"])
        icon = ""
        if sub:
            icon = {"correct": "✅ ", "wrong": "❌ ", "pending": "⏳ "}.get(sub["status"], "⏳ ")
        deadline = datetime.strptime(hw["deadline"], "%Y-%m-%d %H:%M:%S")
        keyboard.append([f"{icon}{hw['id']}: {hw['subject']} ({deadline.strftime('%d.%m %H:%M')})"])
    ctx.user_data["s_id"] = student["id"]
    ctx.user_data["s_name"] = student["name"]
    ctx.user_data["s_parent"] = student["parent_id"]
    await update.message.reply_text(
        "📚 Qaysi vazifani topshirmoqchisiz?",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True)
    )
    return SUBMIT_CHOOSE_HW


async def submit_choose_hw(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    try:
        hw_id = int(text.split(":")[0].replace("✅ ", "").replace("❌ ", "").replace("⏳ ", "").strip())
    except (ValueError, IndexError):
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return SUBMIT_CHOOSE_HW
    hw = get_homework(hw_id)
    if not hw:
        await update.message.reply_text("Vazifa topilmadi.")
        return ConversationHandler.END
    sub = get_submission(hw_id, ctx.user_data["s_id"])
    if sub and sub["attempts"] >= MAX_ATTEMPTS and sub["status"] != "pending":
        await update.message.reply_text(
            f"⛔ {MAX_ATTEMPTS} ta urinishdan foydalandingiz.",
            reply_markup=ReplyKeyboardRemove()
        )
        return ConversationHandler.END
    ctx.user_data["hw_id"] = hw_id
    ctx.user_data["hw_subject"] = hw["subject"]
    await update.message.reply_text(
        f"📝 <b>{hw['subject']}</b> vazifasini yuboring (matn, rasm yoki fayl):",
        parse_mode="HTML", reply_markup=ReplyKeyboardRemove()
    )
    return SUBMIT_CONTENT


async def submit_content(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    hw_id = ctx.user_data["hw_id"]
    student_id = ctx.user_data["s_id"]
    student_name = ctx.user_data["s_name"]
    parent_id = ctx.user_data["s_parent"]
    file_id = text_content = None
    if update.message.photo:
        file_id = update.message.photo[-1].file_id
    elif update.message.document:
        file_id = update.message.document.file_id
    elif update.message.text:
        text_content = update.message.text
    else:
        await update.message.reply_text("Matn, rasm yoki fayl yuboring.")
        return SUBMIT_CONTENT
    attempts = upsert_submission(hw_id, student_id, file_id, text_content)
    hw = get_homework(hw_id)
    await update.message.reply_text(
        f"✅ Qabul qilindi! ({attempts}/{MAX_ATTEMPTS} urinish)\nUstoz tekshiradi."
    )
    caption = (
        f"📬 <b>Yangi topshiriq</b>\n\n"
        f"👤 {student_name}\n"
        f"📖 {hw['subject']}\n"
        f"🔁 Urinish: {attempts}/{MAX_ATTEMPTS}"
    )
    if text_content:
        caption += f"\n📝 {text_content}"
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ To'g'ri", callback_data=f"correct:{hw_id}:{student_id}"),
        InlineKeyboardButton("❌ Xato",    callback_data=f"wrong:{hw_id}:{student_id}"),
    ]])
    if file_id and update.message.photo:
        await ctx.bot.send_photo(TEACHER_ID, photo=file_id, caption=caption, parse_mode="HTML", reply_markup=kb)
    elif file_id:
        await ctx.bot.send_document(TEACHER_ID, document=file_id, caption=caption, parse_mode="HTML", reply_markup=kb)
    else:
        await ctx.bot.send_message(TEACHER_ID, text=caption, parse_mode="HTML", reply_markup=kb)
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════
#  CALLBACK HANDLER (to'g'ri/xato)
# ════════════════════════════════════════════════════════════

async def callback_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id

    if not is_staff(uid):
        await query.answer("⛔ Ruxsat yo'q.", show_alert=True)
        return

    parts = query.data.split(":")
    action = parts[0]
    if action in ("correct", "wrong"):
        hw_id, student_id = int(parts[1]), int(parts[2])
        from database import get_conn
        conn = get_conn()
        student = conn.execute("SELECT * FROM students WHERE id=?", (student_id,)).fetchone()
        conn.close()
        hw = get_homework(hw_id)
        if action == "correct":
            set_submission_status(hw_id, student_id, "correct")
            await query.edit_message_reply_markup(reply_markup=None)
            await query.message.reply_text(f"✅ <b>{student['name']}</b> — To'g'ri!", parse_mode="HTML")
            if student["telegram_id"]:
                await ctx.bot.send_message(student["telegram_id"], "🎉 Vazifangiz <b>to'g'ri</b> bajarildi!", parse_mode="HTML")
            if student["parent_id"]:
                await notify_parents(ctx.application, student_id,
                    f"✅ Farzandingiz <b>{student['name']}</b> vazifasini to'g'ri bajardi!")
        else:
            sub = get_submission(hw_id, student_id)
            attempts = sub["attempts"] if sub else 1
            if attempts >= MAX_ATTEMPTS:
                set_submission_status(hw_id, student_id, "wrong")
                await query.edit_message_reply_markup(reply_markup=None)
                await query.message.reply_text(f"❌ <b>{student['name']}</b> — {MAX_ATTEMPTS} ta urinish tugadi.", parse_mode="HTML")
                if student["telegram_id"]:
                    await ctx.bot.send_message(student["telegram_id"],
                        f"❌ {MAX_ATTEMPTS} ta urinish tugadi. Vazifani to'g'ri bajara olmadingiz.")
                if student["parent_id"]:
                    await notify_parents(ctx.application, student_id,
                        f"❌ Farzandingiz <b>{student['name']}</b> vazifasini {MAX_ATTEMPTS} urinishdan keyin ham bajara olmadi.")
            else:
                ctx.bot_data[f"wp:{query.message.message_id}"] = {
                    "hw_id": hw_id, "student_id": student_id,
                    "attempts": attempts, "student": dict(student), "hw": dict(hw),
                    "msg_id": query.message.message_id
                }
                kb = InlineKeyboardMarkup([[
                    InlineKeyboardButton("💬 Izoh qoldiraman", callback_data=f"cyes:{query.message.message_id}"),
                    InlineKeyboardButton("➡️ Izohsiz", callback_data=f"cno:{query.message.message_id}"),
                ]])
                await query.edit_message_reply_markup(reply_markup=kb)
    elif action == "cyes":
        msg_id = parts[1]
        ctx.user_data["comment_for"] = msg_id
        ctx.user_data["awaiting_comment"] = True
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text("✏️ Izohingizni yozing:")
    elif action == "cno":
        msg_id = parts[1]
        pending = ctx.bot_data.get(f"wp:{msg_id}", {})
        if pending:
            await _send_wrong_feedback(ctx, pending, comment=None)
        await query.edit_message_reply_markup(reply_markup=None)


async def _send_wrong_feedback(ctx, pending, comment):
    hw_id = pending["hw_id"]
    student_id = pending["student_id"]
    attempts = pending["attempts"]
    student = pending["student"]
    remaining = MAX_ATTEMPTS - attempts
    set_submission_status(hw_id, student_id, "pending", comment)
    msg = "❌ Vazifangizda xatolik bor.\n"
    if comment:
        msg += f"💬 Izoh: {comment}\n"
    msg += f"🔁 {remaining} ta urinish qoldi. /send_hw orqali qayta yuboring."
    if student.get("telegram_id"):
        await ctx.bot.send_message(student["telegram_id"], msg)
    if student.get("parent_id") and comment:
        await notify_parents(ctx.application, student_id,
            f"⚠️ Farzandingiz <b>{student['name']}</b> ning vazifasida xatolik.\nIzoh: {comment}")


async def text_message_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    if is_assistant(uid) and update.message.text in ("📋 Vazifalarni tekshirish",):
        return

    if is_staff(uid) and update.message.text == "📊 Hisobot":
        await report_cmd(update, ctx)
        return

    if not is_staff(uid):
        return

    if ctx.user_data.get("awaiting_comment"):
        comment = update.message.text.strip()
        msg_id = ctx.user_data.pop("comment_for", None)
        ctx.user_data.pop("awaiting_comment", None)
        pending = ctx.bot_data.get(f"wp:{msg_id}", {})
        if pending:
            await _send_wrong_feedback(ctx, pending, comment)
            await update.message.reply_text("✅ Izoh yuborildi.")


# ════════════════════════════════════════════════════════════
#  HISOBOTLAR
# ════════════════════════════════════════════════════════════

@teacher_only
async def pending_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    subs = get_pending_submissions()
    if not subs:
        await update.message.reply_text("✅ Tekshirilmagan vazifa yo'q.")
        return

    from collections import defaultdict
    by_group = defaultdict(list)
    for s in subs:
        by_group[s["group_name"]].append(s)

    all_assignments = get_all_assistant_assignments()
    names = get_all_assistant_names()
    group_to_asst = {}
    all_groups = get_all_groups()
    for row in all_assignments:
        gname_match = next((g["name"] for g in all_groups if g["id"] == row["group_id"]), None)
        if gname_match:
            aname = names.get(row["assistant_id"], str(row["assistant_id"]))
            group_to_asst[gname_match] = aname

    text = f"⏳ <b>Tekshirilmagan: {len(subs)} ta</b>\n\n"
    for gname, gsubs in by_group.items():
        asst = group_to_asst.get(gname, "Biriktirilmagan")
        text += f"📁 <b>{gname}</b> | 👤 {asst}\n"
        for s in gsubs:
            text += f"  • {s['student_name']} — {s['subject']} ({s['attempts']}/{MAX_ATTEMPTS} urinish)\n"
        text += "\n"

    await update.message.reply_text(text, parse_mode="HTML")


async def report_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_staff(uid):
        await update.message.reply_text("⛔ Ruxsat yo'q.")
        return

    if is_teacher(uid):
        homeworks = get_all_active_homeworks()
        title = "📊 <b>Barcha guruhlar hisoboti</b>"
    else:
        assigned_groups = get_assistant_groups(uid)
        if not assigned_groups:
            await update.message.reply_text(
                "⚠️ Sizga hali hech qaysi guruh biriktirilmagan.",
                reply_markup=ReplyKeyboardMarkup(
                    [["📋 Vazifalarni tekshirish", "📊 Hisobot"]], resize_keyboard=True)
            )
            return
        group_ids = [g["id"] for g in assigned_groups]
        homeworks = [hw for hw in get_all_active_homeworks() if hw["group_id"] in group_ids]
        gnames = ", ".join(g["name"] for g in assigned_groups)
        title = f"📊 <b>Hisobot: {gnames}</b>"

    if not homeworks:
        await update.message.reply_text("Aktiv vazifalar yo'q.")
        return

    from database import get_conn
    conn = get_conn()

    def nm(sid):
        r = conn.execute("SELECT name FROM students WHERE id=?", (sid,)).fetchone()
        return r["name"] if r else "?"

    text = title + "\n\n"
    for hw in homeworks:
        submitted, not_submitted = get_homework_report(hw["id"])
        deadline = datetime.strptime(hw["deadline"], "%Y-%m-%d %H:%M:%S")
        text += f"📁 <b>{hw['group_name']}</b> | 📖 <b>{hw['subject']}</b> ⏰ {deadline.strftime('%d.%m %H:%M')}\n"
        correct = [s for s in submitted if s["status"] == "correct"]
        wrong   = [s for s in submitted if s["status"] == "wrong"]
        pending = [s for s in submitted if s["status"] == "pending"]
        if correct: text += "✅ " + ", ".join(nm(s["student_id"]) for s in correct) + "\n"
        if pending: text += "⏳ " + ", ".join(nm(s["student_id"]) for s in pending) + "\n"
        if wrong:   text += "❌ " + ", ".join(nm(s["student_id"]) for s in wrong) + "\n"
        if not_submitted: text += "🚫 " + ", ".join(s["name"] for s in not_submitted) + "\n"
        text += "\n"
    conn.close()

    if len(text) > 4000:
        for chunk in [text[i:i+4000] for i in range(0, len(text), 4000)]:
            await update.message.reply_text(chunk, parse_mode="HTML")
    else:
        await update.message.reply_text(text, parse_mode="HTML")


def _build_report_text(data, title):
    if not data:
        return title + "\n\nBu davrda berilgan vazifa yo'q."
    lines = [title, ""]
    for item in data:
        lines.append(f"📁 <b>{item['group_name']}</b> | 📖 <b>{item['subject']}</b>")
        try:
            dl = datetime.strptime(item['deadline'], "%Y-%m-%d %H:%M:%S")
            lines.append(f"⏰ Muddat: {dl.strftime('%d.%m.%Y %H:%M')}")
        except Exception:
            pass
        correct = [s["name"] for s in item["students"] if s["status"] == "correct"]
        pending = [s["name"] for s in item["students"] if s["status"] == "pending"]
        wrong   = [s["name"] for s in item["students"] if s["status"] == "wrong"]
        missed  = [s["name"] for s in item["students"] if s["status"] in ("not_submitted", "missed")]
        if correct: lines.append("✅ Bajardi:     " + ", ".join(correct))
        if pending: lines.append("⏳ Tekshirilmoqda: " + ", ".join(pending))
        if wrong:   lines.append("❌ Xato:       " + ", ".join(wrong))
        if missed:  lines.append("🚫 Bajarmadi:  " + ", ".join(missed))
        lines.append("")
    return "\n".join(lines)


def _build_only_text(data, title, only: str):
    if not data:
        return title + "\n\nBu davrda berilgan vazifa yo'q."
    lines = [title, ""]
    for item in data:
        if only == "done":
            names = [s["name"] for s in item["students"] if s["status"] == "correct"]
            icon = "✅"
        else:
            names = [s["name"] for s in item["students"] if s["status"] in ("not_submitted", "missed", "wrong")]
            icon = "🚫"
        if not names:
            continue
        lines.append(f"📁 <b>{item['group_name']}</b> | 📖 <b>{item['subject']}</b>")
        lines.append(f"{icon} " + ", ".join(names))
        lines.append("")
    if len(lines) == 2:
        return title + "\n\nHech kim yo'q."
    return "\n".join(lines)


async def period_report_menu(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_staff(uid):
        await update.message.reply_text("⛔ Ruxsat yo'q.")
        return
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("📅 Haftalik hisobot", callback_data="preport:7"),
            InlineKeyboardButton("📆 Oylik hisobot",   callback_data="preport:30"),
        ],
        [
            InlineKeyboardButton("📅✅ Haftalik — faqat bajarganlar",  callback_data="preport:7:done"),
            InlineKeyboardButton("📅🚫 Haftalik — faqat bajarmaganlar", callback_data="preport:7:missed"),
        ],
        [
            InlineKeyboardButton("📆✅ Oylik — faqat bajarganlar",    callback_data="preport:30:done"),
            InlineKeyboardButton("📆🚫 Oylik — faqat bajarmaganlar",  callback_data="preport:30:missed"),
        ],
    ])
    await update.message.reply_text(
        "📊 <b>Davriy hisobot</b>\n\nQaysi hisobotni ko'rmoqchisiz?",
        parse_mode="HTML", reply_markup=keyboard
    )


async def period_report_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    parts = query.data.split(":")
    if parts[0] != "preport":
        return
    days = int(parts[1])
    only = parts[2] if len(parts) > 2 else None
    period_label = "haftalik (7 kun)" if days == 7 else "oylik (30 kun)"
    uid = query.from_user.id
    data = get_report_data(days)

    if not is_teacher(uid):
        assigned = get_assistant_groups(uid)
        assigned_ids = {g["id"] for g in assigned}
        from database import get_conn as _gc
        conn = _gc()
        assigned_names = {row["name"] for row in conn.execute(
            "SELECT name FROM groups WHERE id IN ({})".format(
                ",".join("?" * len(assigned_ids))
            ), list(assigned_ids)
        ).fetchall()} if assigned_ids else set()
        conn.close()
        data = [d for d in data if d["group_name"] in assigned_names]

    if only == "done":
        title = f"✅ <b>Faqat bajarganlar — {period_label}</b>"
        text = _build_only_text(data, title, "done")
    elif only == "missed":
        title = f"🚫 <b>Faqat bajarmaganlar — {period_label}</b>"
        text = _build_only_text(data, title, "missed")
    else:
        title = f"📊 <b>Hisobot — {period_label}</b>"
        text = _build_report_text(data, title)

    if len(text) > 4000:
        await query.message.reply_text(text[:4000], parse_mode="HTML")
        for chunk in [text[i:i+4000] for i in range(4000, len(text), 4000)]:
            await query.message.reply_text(chunk, parse_mode="HTML")
    else:
        await query.message.reply_text(text, parse_mode="HTML")


@teacher_only
async def students_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    students = get_all_students()
    if not students:
        await update.message.reply_text("O'quvchilar yo'q.")
        return
    text = f"👥 <b>O'quvchilar ({len(students)} ta)</b>\n\n"
    last_group = None
    for s in students:
        gname = s["group_name"] or "Guruhsiz"
        if gname != last_group:
            text += f"\n📁 <b>{gname}</b>\n"
            last_group = gname
        tg = "✅" if s["telegram_id"] else "❌"
        parent = "✅" if s["parent_id"] else "❌"
        text += f"  • {s['name']} TG:{tg} Ota-ona:{parent}\n"
    await update.message.reply_text(text, parse_mode="HTML")


async def student_homeworks(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    student = get_student_by_telegram(update.effective_user.id)
    if not student:
        await update.message.reply_text("Siz ro'yxatda yo'qsiz.")
        return
    hws = get_active_homeworks_by_group(student["group_id"])
    if not hws:
        await update.message.reply_text("Aktiv vazifa yo'q.")
        return
    text = "📚 <b>Vazifalaringiz:</b>\n\n"
    for hw in hws:
        sub = get_submission(hw["id"], student["id"])
        deadline = datetime.strptime(hw["deadline"], "%Y-%m-%d %H:%M:%S")
        if sub:
            icon = {"correct": "✅", "wrong": "❌", "pending": "⏳"}.get(sub["status"], "⏳")
            info = f" ({sub['attempts']}/{MAX_ATTEMPTS})"
        else:
            icon, info = "🔲", ""
        text += (
            f"{icon} <b>{hw['subject']}</b>{info}\n"
            f"📝 {hw['description']}\n"
            f"⏰ Muddat: {deadline.strftime('%d.%m.%Y %H:%M')}\n\n"
        )
    await update.message.reply_text(text, parse_mode="HTML")


# ════════════════════════════════════════════════════════════
#  YORDAMCHI HISOBOTI
# ════════════════════════════════════════════════════════════

@teacher_only
async def asst_report_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    names = get_all_assistant_names()
    if not ASSISTANT_IDS:
        await update.message.reply_text("Yordamchilar yo'q.")
        return ConversationHandler.END
    keyboard = [[f"👤 {names.get(aid, aid)} ({aid})"] for aid in ASSISTANT_IDS]
    keyboard.append(["📊 Barcha yordamchilar", "❌ Bekor qilish"])
    await update.message.reply_text(
        "Qaysi yordamchining hisobotini ko'rmoqchisiz?",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
    )
    return ASST_REPORT_CHOOSE


async def asst_report_choose(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    if text == "❌ Bekor qilish":
        await update.message.reply_text("Bekor qilindi.", reply_markup=ReplyKeyboardRemove())
        return ConversationHandler.END

    from database import get_conn
    conn = get_conn()

    def nm(sid):
        r = conn.execute("SELECT name FROM students WHERE id=?", (sid,)).fetchone()
        return r["name"] if r else "?"

    def make_report(group_ids, title):
        homeworks = [hw for hw in get_all_active_homeworks() if hw["group_id"] in group_ids]
        if not homeworks:
            return title + "\n\nAktiv vazifalar yo'q."
        t = title + "\n\n"
        for hw in homeworks:
            submitted, not_submitted = get_homework_report(hw["id"])
            deadline = datetime.strptime(hw["deadline"], "%Y-%m-%d %H:%M:%S")
            t += f"📁 <b>{hw['group_name']}</b> | 📖 <b>{hw['subject']}</b> ⏰ {deadline.strftime('%d.%m %H:%M')}\n"
            correct = [s for s in submitted if s["status"] == "correct"]
            wrong   = [s for s in submitted if s["status"] == "wrong"]
            pending = [s for s in submitted if s["status"] == "pending"]
            if correct: t += "✅ " + ", ".join(nm(s["student_id"]) for s in correct) + "\n"
            if pending: t += "⏳ " + ", ".join(nm(s["student_id"]) for s in pending) + "\n"
            if wrong:   t += "❌ " + ", ".join(nm(s["student_id"]) for s in wrong) + "\n"
            if not_submitted: t += "🚫 " + ", ".join(s["name"] for s in not_submitted) + "\n"
            t += "\n"
        return t

    import re
    names = get_all_assistant_names()

    if text == "📊 Barcha yordamchilar":
        full_text = "📊 <b>Barcha yordamchilar hisoboti</b>\n\n"
        for aid in ASSISTANT_IDS:
            aname = names.get(aid, str(aid))
            groups = get_assistant_groups(aid)
            if not groups:
                full_text += f"👤 <b>{aname}</b> — guruh biriktirilmagan\n\n"
                continue
            gids = [g["id"] for g in groups]
            full_text += make_report(gids, f"👤 <b>{aname}</b> | {', '.join(g['name'] for g in groups)}") + "\n"
    else:
        match = re.search(r'\((\d+)\)', text)
        if not match:
            await update.message.reply_text("Ro'yxatdan tanlang.")
            conn.close()
            return ASST_REPORT_CHOOSE
        aid = int(match.group(1))
        aname = names.get(aid, str(aid))
        groups = get_assistant_groups(aid)
        if not groups:
            conn.close()
            await update.message.reply_text(
                f"👤 <b>{aname}</b> ga hali guruh biriktirilmagan.",
                parse_mode="HTML", reply_markup=ReplyKeyboardRemove()
            )
            return ConversationHandler.END
        gids = [g["id"] for g in groups]
        full_text = make_report(gids, f"📊 <b>{aname}</b> hisoboti | {', '.join(g['name'] for g in groups)}")

    conn.close()
    if len(full_text) > 4000:
        for chunk in [full_text[i:i+4000] for i in range(0, len(full_text), 4000)]:
            await update.message.reply_text(chunk, parse_mode="HTML")
    else:
        await update.message.reply_text(full_text, parse_mode="HTML", reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════
#  LINK PARENT
# ════════════════════════════════════════════════════════════

@teacher_only
async def link_parent_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    groups = get_all_groups()
    if not groups:
        await update.message.reply_text("Guruhlar yo'q.", reply_markup=ReplyKeyboardRemove())
        return ConversationHandler.END
    await update.message.reply_text(
        "👨‍👩‍👧 <b>Mas'ul shaxs biriktirish</b>\n\n📁 Qaysi guruh?",
        parse_mode="HTML",
        reply_markup=ReplyKeyboardMarkup(groups_keyboard(), one_time_keyboard=True, resize_keyboard=True)
    )
    return LPAR_CHOOSE_GROUP


async def lpar_choose_group(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    gname = update.message.text.strip()
    groups = get_all_groups()
    group = next((g for g in groups if g["name"] == gname), None)
    if not group:
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return LPAR_CHOOSE_GROUP
    students = get_students_by_group(group["id"])
    if not students:
        await update.message.reply_text("Bu guruhda o'quvchi yo'q.", reply_markup=ReplyKeyboardRemove())
        return ConversationHandler.END
    ctx.user_data["lpar_group_id"] = group["id"]
    keyboard = [[s["name"]] for s in students]
    await update.message.reply_text(
        "👤 Qaysi o'quvchiga mas'ul shaxs biriktirasiz?",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
    )
    return LPAR_CHOOSE_STUDENT


async def lpar_choose_student(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    sname = update.message.text.strip()
    students = get_students_by_group(ctx.user_data["lpar_group_id"])
    student = next((s for s in students if s["name"] == sname), None)
    if not student:
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return LPAR_CHOOSE_STUDENT
    ctx.user_data["lpar_student_id"] = student["id"]
    ctx.user_data["lpar_student_name"] = student["name"]
    parents = get_student_parents(student["id"])
    if parents:
        plist = "\n".join(f"  • <code>{p['parent_id']}</code> {p['label'] or ''}" for p in parents)
        current = f"Biriktirilgan mas'ul shaxslar ({len(parents)} ta):\n{plist}"
    else:
        current = "Hali mas'ul shaxs biriktirilmagan"
    keyboard = ReplyKeyboardMarkup(
        [["➕ Yangi qo'shish"], ["🗑 O'chirish"], ["❌ Bekor qilish"]],
        one_time_keyboard=True, resize_keyboard=True
    )
    await update.message.reply_text(
        f"👤 <b>{student['name']}</b>\n{current}\n\nNima qilmoqchisiz?",
        parse_mode="HTML", reply_markup=keyboard
    )
    return LPAR_TG_ID


async def lpar_tg_id(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    student_id = ctx.user_data["lpar_student_id"]
    sname = ctx.user_data["lpar_student_name"]

    if text == "❌ Bekor qilish":
        await update.message.reply_text("Bekor qilindi.", reply_markup=ReplyKeyboardRemove())
        return ConversationHandler.END

    elif text == "➕ Yangi qo'shish":
        await update.message.reply_text(
            "Mas'ul shaxsning Telegram ID sini kiriting:\n"
            "(Ular @userinfobot ga yozib ID olsin)\n\n"
            "Nom qo'shmoqchi bo'lsangiz: <code>ID Ism</code>\n"
            "Masalan: <code>123456789 Ota</code>",
            parse_mode="HTML", reply_markup=ReplyKeyboardRemove()
        )
        ctx.user_data["lpar_action"] = "add"
        return LPAR_TG_ID

    elif text == "🗑 O'chirish":
        parents = get_student_parents(student_id)
        if not parents:
            await update.message.reply_text("Mas'ul shaxslar yo'q.", reply_markup=ReplyKeyboardRemove())
            return ConversationHandler.END
        keyboard = ReplyKeyboardMarkup(
            [[f"{p['parent_id']} {p['label'] or ''}".strip()] for p in parents] + [["❌ Bekor qilish"]],
            one_time_keyboard=True, resize_keyboard=True
        )
        await update.message.reply_text("Qaysi mas'ul shaxsni o'chirasiz?", reply_markup=keyboard)
        ctx.user_data["lpar_action"] = "remove"
        return LPAR_TG_ID

    elif ctx.user_data.get("lpar_action") == "add":
        parts = text.split(None, 1)
        try:
            parent_id = int(parts[0])
            label = parts[1] if len(parts) > 1 else ""
        except ValueError:
            await update.message.reply_text("Raqam kiriting. Masalan: 123456789 yoki 123456789 Ota")
            return LPAR_TG_ID
        add_student_parent(student_id, parent_id, label)
        parents = get_student_parents(student_id)
        plist = "\n".join(f"  • <code>{p['parent_id']}</code> {p['label'] or ''}" for p in parents)
        await update.message.reply_text(
            f"✅ <b>{sname}</b> ga mas'ul shaxs qo'shildi!\n\n"
            f"Jami {len(parents)} ta mas'ul shaxs:\n{plist}",
            parse_mode="HTML", reply_markup=ReplyKeyboardRemove()
        )
        return ConversationHandler.END

    elif ctx.user_data.get("lpar_action") == "remove":
        parts = text.split(None, 1)
        try:
            parent_id = int(parts[0])
        except ValueError:
            await update.message.reply_text("Ro'yxatdan tanlang.")
            return LPAR_TG_ID
        remove_student_parent(student_id, parent_id)
        await update.message.reply_text(
            f"🗑 <b>{sname}</b> dan mas'ul shaxs o'chirildi.",
            parse_mode="HTML", reply_markup=ReplyKeyboardRemove()
        )
        return ConversationHandler.END

    else:
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return LPAR_TG_ID


# ════════════════════════════════════════════════════════════
#  ASSIGN ASSISTANT
# ════════════════════════════════════════════════════════════

async def assign_assistant_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_teacher(update.effective_user.id):
        await update.message.reply_text("⛔ Bu buyruq faqat ustoz uchun.")
        return ConversationHandler.END
    if not ASSISTANT_IDS:
        await update.message.reply_text(
            "⚠️ config.py da ASSISTANT_IDS bo'sh. Avval yordamchi ID larini qo'shing.",
            reply_markup=ReplyKeyboardRemove()
        )
        return ConversationHandler.END
    names = get_all_assistant_names()
    keyboard = [[f"👤 {names.get(aid, aid)} ({aid})"] for aid in ASSISTANT_IDS]
    keyboard.append(["❌ Bekor qilish"])
    await update.message.reply_text(
        "👤 Qaysi yordamchini sozlamoqchisiz?",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
    )
    return ASSIGN_CHOOSE_ASST


async def assign_choose_asst(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    if text == "❌ Bekor qilish":
        await update.message.reply_text("Bekor qilindi.", reply_markup=ReplyKeyboardRemove())
        return ConversationHandler.END
    import re
    match = re.search(r'\((\d+)\)', text)
    if match:
        aid = int(match.group(1))
    else:
        try:
            aid = int(text.replace("👤 ", "").strip())
        except ValueError:
            await update.message.reply_text("Ro'yxatdan tanlang.")
            return ASSIGN_CHOOSE_ASST
    if aid not in ASSISTANT_IDS:
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return ASSIGN_CHOOSE_ASST

    ctx.user_data["assign_aid"] = aid
    aname = get_assistant_name(aid)

    if aname == str(aid):
        await update.message.reply_text(
            f"Bu yordamchi uchun ism kiritilmagan.\n"
            f"Ismini kiriting (masalan: Aslbek):",
            reply_markup=ReplyKeyboardRemove()
        )
        ctx.user_data["assign_waiting_name"] = True
        return ASSIGN_CHOOSE_GROUP

    assigned = get_assistant_groups(aid)
    assigned_names = ", ".join(g["name"] for g in assigned) if assigned else "yo'q"
    all_groups = get_all_groups()
    keyboard = [[g["name"]] for g in all_groups]
    keyboard.append(["✏️ Ismni o'zgartirish", "❌ Bekor qilish"])
    await update.message.reply_text(
        f"👤 <b>{aname}</b> ({aid})\n"
        f"📁 Biriktirilgan: <b>{assigned_names}</b>\n\n"
        f"Qaysi guruhni biriktirish/olib tashlash:",
        parse_mode="HTML",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
    )
    return ASSIGN_CHOOSE_GROUP


async def assign_choose_group(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    gname = update.message.text.strip()
    aid = ctx.user_data["assign_aid"]

    if gname == "❌ Bekor qilish":
        await update.message.reply_text("Bekor qilindi.", reply_markup=ReplyKeyboardRemove())
        return ConversationHandler.END

    if ctx.user_data.get("assign_waiting_name"):
        ctx.user_data.pop("assign_waiting_name")
        set_assistant_name(aid, gname)
        assigned = get_assistant_groups(aid)
        assigned_names = ", ".join(g["name"] for g in assigned) if assigned else "yo'q"
        all_groups = get_all_groups()
        keyboard = [[g["name"]] for g in all_groups]
        keyboard.append(["✏️ Ismni o'zgartirish", "❌ Bekor qilish"])
        await update.message.reply_text(
            f"✅ Ism saqlandi: <b>{gname}</b>\n"
            f"📁 Biriktirilgan: <b>{assigned_names}</b>\n\n"
            f"Qaysi guruhni biriktirish/olib tashlash:",
            parse_mode="HTML",
            reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
        )
        return ASSIGN_CHOOSE_GROUP

    if gname == "✏️ Ismni o'zgartirish":
        await update.message.reply_text("Yangi ismni kiriting:", reply_markup=ReplyKeyboardRemove())
        ctx.user_data["assign_waiting_name"] = True
        return ASSIGN_CHOOSE_GROUP

    all_groups = get_all_groups()
    group = next((g for g in all_groups if g["name"] == gname), None)
    if not group:
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return ASSIGN_CHOOSE_GROUP

    ctx.user_data["assign_gid"] = group["id"]
    ctx.user_data["assign_gname"] = group["name"]
    assigned = get_assistant_groups(aid)
    already = any(g["id"] == group["id"] for g in assigned)

    if already:
        keyboard = ReplyKeyboardMarkup(
            [["🗑 Olib tashlash", "❌ Bekor qilish"]],
            one_time_keyboard=True, resize_keyboard=True
        )
        await update.message.reply_text(
            f"⚠️ <b>{group['name']}</b> allaqachon biriktirilgan.\nOlib tashlaysizmi?",
            parse_mode="HTML", reply_markup=keyboard
        )
    else:
        keyboard = ReplyKeyboardMarkup(
            [["✅ Biriktirish", "❌ Bekor qilish"]],
            one_time_keyboard=True, resize_keyboard=True
        )
        await update.message.reply_text(
            f"<b>{group['name']}</b> guruhini biriktirish?",
            parse_mode="HTML", reply_markup=keyboard
        )
    return ASSIGN_ACTION


async def assign_action(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    aid   = ctx.user_data["assign_aid"]
    gid   = ctx.user_data["assign_gid"]
    gname = ctx.user_data["assign_gname"]
    aname = get_assistant_name(aid)

    if text == "✅ Biriktirish":
        assign_assistant_group(aid, gid)
        await update.message.reply_text(
            f"✅ <b>{aname}</b> → <b>{gname}</b> guruhiga biriktirildi!",
            parse_mode="HTML", reply_markup=ReplyKeyboardRemove()
        )
    elif text == "🗑 Olib tashlash":
        unassign_assistant_group(aid, gid)
        await update.message.reply_text(
            f"🗑 Yordamchi <b>{aid}</b> — <b>{gname}</b> guruhidan olib tashlandi.",
            parse_mode="HTML", reply_markup=ReplyKeyboardRemove()
        )
    else:
        await update.message.reply_text("Bekor qilindi.", reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END


@teacher_only
async def assistant_list_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    rows = get_all_assistant_assignments()
    if not rows:
        await update.message.reply_text("Hali hech qaysi yordamchi guruhga biriktirilmagan.")
        return
    result = {}
    for r in rows:
        aid = r["assistant_id"]
        if aid not in result:
            result[aid] = []
        result[aid].append(r["group_name"])
    text = "👥 <b>Yordamchilar va guruhlar:</b>\n\n"
    for aid, gnames in result.items():
        text += f"👤 <b>{aid}</b>\n"
        for g in gnames:
            text += f"  📁 {g}\n"
        text += "\n"
    await update.message.reply_text(text, parse_mode="HTML")


# ════════════════════════════════════════════════════════════
#  YORDAMCHI TEKSHIRUV
# ════════════════════════════════════════════════════════════

async def asst_check_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_staff(uid):
        return
    groups = get_all_groups()
    if not groups:
        await update.message.reply_text("Guruhlar yo'q.", reply_markup=ReplyKeyboardRemove())
        return ConversationHandler.END
    keyboard = ReplyKeyboardMarkup(
        [["📁 Guruh bo'yicha", "👤 Alohida o'quvchi"],
         ["❌ Bekor qilish"]],
        one_time_keyboard=True, resize_keyboard=True
    )
    await update.message.reply_text("Qaysi turdagi vazifalarni tekshirasiz?", reply_markup=keyboard)
    return ASST_CHECK_TYPE


async def asst_check_type(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    choice = update.message.text.strip()
    if choice == "❌ Bekor qilish":
        await update.message.reply_text("Bekor qilindi.", reply_markup=ReplyKeyboardMarkup(
            [["📋 Vazifalarni tekshirish"]], resize_keyboard=True))
        return ConversationHandler.END
    if choice not in ("📁 Guruh bo'yicha", "👤 Alohida o'quvchi"):
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return ASST_CHECK_TYPE

    ctx.user_data["asst_check_mode"] = "group" if choice == "📁 Guruh bo'yicha" else "individual"
    uid = update.effective_user.id
    if is_teacher(uid):
        groups = get_all_groups()
    else:
        groups = get_assistant_groups(uid)
    if not groups:
        await update.message.reply_text(
            "⚠️ Sizga hali hech qaysi guruh biriktirilmagan.\nUstozingizdan so'rang.",
            reply_markup=ReplyKeyboardMarkup([["📋 Vazifalarni tekshirish", "📊 Hisobot"]], resize_keyboard=True)
        )
        return ConversationHandler.END
    keyboard = ReplyKeyboardMarkup(
        [[g["name"]] for g in groups] + [["❌ Bekor qilish"]],
        one_time_keyboard=True, resize_keyboard=True
    )
    await update.message.reply_text("📁 Qaysi guruhni tekshirasiz?", reply_markup=keyboard)
    return ASST_CHOOSE_GROUP


async def asst_choose_group(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    gname = update.message.text.strip()
    if gname == "❌ Bekor qilish":
        await update.message.reply_text("Bekor qilindi.", reply_markup=ReplyKeyboardMarkup(
            [["📋 Vazifalarni tekshirish"]], resize_keyboard=True))
        return ConversationHandler.END

    groups = get_all_groups()
    group = next((g for g in groups if g["name"] == gname), None)
    if not group:
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return ASST_CHOOSE_GROUP

    mode = ctx.user_data.get("asst_check_mode", "group")
    if mode == "group":
        subs = get_pending_by_group(group["id"])
        title = f"📁 <b>{gname}</b> guruhi — guruhga berilgan vazifalar"
    else:
        subs = get_pending_individual_by_group(group["id"])
        title = f"📁 <b>{gname}</b> guruhi — alohida o'quvchilarga berilgan vazifalar"

    back_kb = ReplyKeyboardMarkup([["📋 Vazifalarni tekshirish"]], resize_keyboard=True)

    if not subs:
        await update.message.reply_text(
            f"{title}\n\n✅ Tekshirilmagan topshiriq yo'q.",
            parse_mode="HTML", reply_markup=back_kb
        )
        return ConversationHandler.END

    await update.message.reply_text(
        f"{title}\n\n📬 <b>{len(subs)} ta topshiriq</b> kutmoqda:",
        parse_mode="HTML", reply_markup=back_kb
    )

    for sub in subs:
        caption = (
            f"👤 <b>{sub['student_name']}</b>\n"
            f"📁 Guruh: {sub['group_name']}\n"
            f"📖 Mavzu: <b>{sub['subject']}</b>\n"
            f"🔁 Urinish: {sub['attempts']}/{MAX_ATTEMPTS}\n"
            f"🕐 {sub['submitted_at']}"
        )
        if sub["text_content"]:
            caption += f"\n📝 {sub['text_content']}"
        kb = InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ To'g'ri", callback_data=f"correct:{sub['homework_id']}:{sub['student_id']}"),
            InlineKeyboardButton("❌ Xato",    callback_data=f"wrong:{sub['homework_id']}:{sub['student_id']}"),
        ]])
        try:
            if sub["file_id"]:
                try:
                    await ctx.bot.send_photo(
                        update.effective_user.id,
                        photo=sub["file_id"],
                        caption=caption, parse_mode="HTML", reply_markup=kb
                    )
                except Exception:
                    await ctx.bot.send_document(
                        update.effective_user.id,
                        document=sub["file_id"],
                        caption=caption, parse_mode="HTML", reply_markup=kb
                    )
            else:
                await update.message.reply_text(caption, parse_mode="HTML", reply_markup=kb)
        except Exception as e:
            logger.warning(f"Topshiriq yuborishda xato: {e}")

    return ConversationHandler.END


async def cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ Bekor qilindi.", reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════
#  HAFTALIK KUN BO'YICHA HISOBOT + QAYTA VAZIFA
# ════════════════════════════════════════════════════════════

async def weekly_missed_report(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_staff(uid):
        await update.message.reply_text("⛔ Ruxsat yo'q.")
        return

    data = get_weekly_missed_by_day()
    if not data:
        await update.message.reply_text("✅ Bu hafta hamma vazifalarni bajardi!")
        return

    if not is_teacher(uid):
        assigned = get_assistant_groups(uid)
        allowed_group_ids = {g["id"] for g in assigned}
        data = [(d, [hw for hw in hws if hw["group_id"] in allowed_group_ids]) for d, hws in data]
        data = [(d, hws) for d, hws in data if hws]

    text = "📅 <b>Haftalik — bajarmaganlar (kun bo'yicha)</b>\n\n"
    buttons = []

    for date_str, hws in data:
        try:
            dt = datetime.strptime(date_str, "%Y-%m-%d")
            day_name = DAYS_UZ.get(dt.strftime("%A"), dt.strftime("%A"))
            date_label = f"{day_name} ({dt.strftime('%d.%m')})"
        except Exception:
            date_label = date_str

        text += f"📆 <b>{date_label}</b>\n"
        hw_ids_for_day = []
        for hw in hws:
            names = ", ".join(s["name"] for s in hw["missed_students"])
            text += f"  📖 {hw['subject']} [{hw['group_name']}]\n"
            text += f"  🚫 {names}\n"
            hw_ids_for_day.append(str(hw["hw_id"]))
        text += "\n"

        hw_ids_str = ",".join(hw_ids_for_day)
        buttons.append([InlineKeyboardButton(
            f"📤 {date_label} — qayta vazifa ber",
            callback_data=f"retry_assign:{hw_ids_str}:{date_str}"
        )])

    kb = InlineKeyboardMarkup(buttons)

    if len(text) > 4000:
        await update.message.reply_text(text[:4000], parse_mode="HTML")
        await update.message.reply_text(text[4000:], parse_mode="HTML", reply_markup=kb)
    else:
        await update.message.reply_text(text, parse_mode="HTML", reply_markup=kb)


async def retry_assign_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    parts = query.data.split(":")
    hw_ids = [int(x) for x in parts[1].split(",")]
    date_str = parts[2]

    all_data = get_weekly_missed_by_day()
    target_students = {}
    for d, hws in all_data:
        if d == date_str:
            for hw in hws:
                if hw["hw_id"] in hw_ids:
                    for st in hw["missed_students"]:
                        target_students[st["id"]] = st

    if not target_students:
        await query.message.reply_text("Bu kun uchun bajarmaganlar topilmadi.")
        return

    ctx.user_data["retry_student_ids"] = list(target_students.keys())
    ctx.user_data["retry_students_info"] = list(target_students.values())
    ctx.user_data["retry_hw_ids"] = hw_ids
    ctx.user_data["retry_date"] = date_str

    names = ", ".join(st["name"] for st in target_students.values())
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        day_name = DAYS_UZ.get(dt.strftime("%A"), dt.strftime("%A"))
        date_label = f"{day_name} ({dt.strftime('%d.%m')})"
    except Exception:
        date_label = date_str

    await query.message.reply_text(
        f"📤 <b>{date_label}</b> bajarmaganlar uchun qayta vazifa:\n"
        f"👥 O'quvchilar: <b>{names}</b>\n\n"
        f"📖 Vazifa mavzusini kiriting:",
        parse_mode="HTML"
    )
    return RETRY_HW_SUBJECT


async def retry_hw_subject(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data["retry_subject"] = update.message.text.strip()
    await update.message.reply_text("📝 Vazifa tavsifini kiriting:")
    return RETRY_HW_DESC


async def retry_hw_desc(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data["retry_desc"] = update.message.text.strip()
    keyboard = [["24 soat", "48 soat"], ["72 soat", "1 hafta"]]
    await update.message.reply_text(
        "⏰ Muddat tanlang:",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True)
    )
    return RETRY_HW_DEADLINE


async def retry_hw_deadline(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    hours_map = {"24 soat": 24, "48 soat": 48, "72 soat": 72, "1 hafta": 168}
    hours = hours_map.get(update.message.text.strip())
    if not hours:
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return RETRY_HW_DEADLINE

    deadline = datetime.now() + timedelta(hours=hours)
    student_ids = ctx.user_data["retry_student_ids"]
    students_info = ctx.user_data["retry_students_info"]
    hw_ids = ctx.user_data["retry_hw_ids"]
    subject = ctx.user_data["retry_subject"]
    desc = ctx.user_data["retry_desc"]

    sent = 0
    for orig_hw_id in hw_ids:
        add_retry_homework(
            orig_hw_id, student_ids, subject, desc,
            deadline.strftime("%Y-%m-%d %H:%M:%S")
        )
        for st in students_info:
            if st.get("telegram_id"):
                try:
                    await update.message.bot.send_message(
                        chat_id=st["telegram_id"],
                        text=(
                            f"📚 <b>Sizga qayta vazifa!</b>\n\n"
                            f"📖 Mavzu: <b>{subject}</b>\n"
                            f"📝 {desc}\n"
                            f"⏰ Muddat: {deadline.strftime('%d.%m.%Y %H:%M')}\n\n"
                            f"Vazifani /send_retry orqali yuboring."
                        ),
                        parse_mode="HTML"
                    )
                    sent += 1
                except Exception as e:
                    logger.warning(f"Xabar yuborib bo'lmadi {st['name']}: {e}")

    names = ", ".join(st["name"] for st in students_info)
    await update.message.reply_text(
        f"✅ Qayta vazifa berildi!\n"
        f"👥 {names}\n"
        f"📨 {sent} ta xabar yuborildi.\n"
        f"⏰ {deadline.strftime('%d.%m.%Y %H:%M')}",
        parse_mode="HTML", reply_markup=ReplyKeyboardRemove()
    )
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════
#  O'QUVCHI QAYTA VAZIFA TOPSHIRISH
# ════════════════════════════════════════════════════════════

async def send_retry_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    student = get_student_by_telegram(update.effective_user.id)
    if not student:
        await update.message.reply_text("Siz ro'yxatda yo'qsiz.")
        return ConversationHandler.END

    retries = get_student_active_retries(student["id"])
    if not retries:
        await update.message.reply_text("Sizda qayta vazifa yo'q.")
        return ConversationHandler.END

    keyboard = []
    for r in retries:
        try:
            dl = datetime.strptime(r["deadline"], "%Y-%m-%d %H:%M:%S")
            dl_str = dl.strftime("%d.%m %H:%M")
        except Exception:
            dl_str = r["deadline"]
        keyboard.append([f"{r['retry_hw_id']}: {r['subject']} (⏰ {dl_str})"])

    ctx.user_data["retry_s_id"] = student["id"]
    ctx.user_data["retry_s_name"] = student["name"]
    ctx.user_data["retry_s_parent"] = student["parent_id"]

    await update.message.reply_text(
        "📚 Qaysi qayta vazifani topshirmoqchisiz?",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True)
    )
    return RETRY_SUBMIT_CHOOSE


async def retry_submit_choose(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    try:
        retry_hw_id = int(text.split(":")[0].strip())
    except (ValueError, IndexError):
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return RETRY_SUBMIT_CHOOSE
    ctx.user_data["active_retry_hw_id"] = retry_hw_id
    await update.message.reply_text(
        "📝 Vazifangizni yuboring (matn, rasm yoki fayl):",
        reply_markup=ReplyKeyboardRemove()
    )
    return RETRY_SUBMIT_CONTENT


async def retry_submit_content(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    retry_hw_id = ctx.user_data["active_retry_hw_id"]
    student_id = ctx.user_data["retry_s_id"]
    student_name = ctx.user_data["retry_s_name"]

    file_id = text_content = None
    if update.message.photo:
        file_id = update.message.photo[-1].file_id
    elif update.message.document:
        file_id = update.message.document.file_id
    elif update.message.text:
        text_content = update.message.text
    else:
        await update.message.reply_text("Matn, rasm yoki fayl yuboring.")
        return RETRY_SUBMIT_CONTENT

    submit_retry(retry_hw_id, student_id, file_id, text_content)
    await update.message.reply_text("✅ Qayta topshiriq qabul qilindi! Ustoz tekshiradi.")

    from database import get_conn as _gc
    conn = _gc()
    rh = conn.execute("SELECT * FROM retry_homeworks WHERE id=?", (retry_hw_id,)).fetchone()
    conn.close()

    caption = (
        f"🔄 <b>Qayta topshiriq</b>\n\n"
        f"👤 {student_name}\n"
        f"📖 {rh['subject'] if rh else '?'}\n"
    )
    if text_content:
        caption += f"📝 {text_content}"

    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Tasdiqlash", callback_data=f"rapprove:{retry_hw_id}:{student_id}"),
        InlineKeyboardButton("❌ Rad etish",  callback_data=f"rreject:{retry_hw_id}:{student_id}"),
    ]])

    if file_id and update.message.photo:
        await update.message.bot.send_photo(TEACHER_ID, photo=file_id, caption=caption, parse_mode="HTML", reply_markup=kb)
    elif file_id:
        await update.message.bot.send_document(TEACHER_ID, document=file_id, caption=caption, parse_mode="HTML", reply_markup=kb)
    else:
        await update.message.bot.send_message(TEACHER_ID, text=caption, parse_mode="HTML", reply_markup=kb)

    return ConversationHandler.END


async def retry_approve_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    parts = query.data.split(":")
    action = parts[0]
    retry_hw_id = int(parts[1])
    student_id = int(parts[2])

    from database import get_conn as _gc
    conn = _gc()
    student = conn.execute("SELECT * FROM students WHERE id=?", (student_id,)).fetchone()
    rh = conn.execute("SELECT * FROM retry_homeworks WHERE id=?", (retry_hw_id,)).fetchone()
    conn.close()

    if action == "rapprove":
        approve_retry(retry_hw_id, student_id)
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text(
            f"✅ <b>{student['name']}</b> qayta topshiriq tasdiqlandi!",
            parse_mode="HTML"
        )
        if student["telegram_id"]:
            await ctx.bot.send_message(
                student["telegram_id"],
                f"🎉 <b>Qayta topshiriqingiz tasdiqlandi!</b>\n"
                f"📖 {rh['subject'] if rh else ''} ✅",
                parse_mode="HTML"
            )
        if student["parent_id"]:
            await notify_parent(ctx.application, student["parent_id"],
                f"✅ Farzandingiz <b>{student['name']}</b> qayta topshiriqni bajardi!")

    elif action == "rreject":
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text(
            f"❌ <b>{student['name']}</b> qayta topshiriq rad etildi.",
            parse_mode="HTML"
        )
        if student["telegram_id"]:
            await ctx.bot.send_message(
                student["telegram_id"],
                "❌ Qayta topshiriqingiz qabul qilinmadi. Ustozingiz bilan bog'laning."
            )


# ════════════════════════════════════════════════════════════
#  STATISTIKA
# ════════════════════════════════════════════════════════════

async def my_stats(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    student = get_student_by_telegram(update.effective_user.id)
    if not student:
        await update.message.reply_text("Siz ro'yxatda yo'qsiz.")
        return
    s = get_student_stats(student["id"])
    bar = "🟢" * (s["percent"] // 10) + "⬜" * (10 - s["percent"] // 10)
    text = (
        f"📊 <b>{student['name']} — Statistika (30 kun)</b>\n"
        f"📁 Guruh: <b>{student['group_name']}</b>\n\n"
        f"📚 Jami vazifa:     <b>{s['total']}</b>\n"
        f"✅ Bajardi:         <b>{s['correct']}</b>\n"
        f"⏳ Tekshirilmoqda: <b>{s['pending']}</b>\n"
        f"❌ Xato:           <b>{s['wrong']}</b>\n"
        f"🚫 Bajarmadi:      <b>{s['missed']}</b>\n\n"
        f"📈 Faollik: {bar} <b>{s['percent']}%</b>"
    )
    await update.message.reply_text(text, parse_mode="HTML")


@teacher_only
async def group_stats_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    groups = get_all_groups()
    if not groups:
        await update.message.reply_text("Guruhlar yo'q.")
        return
    text = "📊 <b>Guruh statistikasi (30 kun)</b>\n\n"
    for g in groups:
        rows = get_group_stats(g["id"])
        if not rows:
            continue
        total_avg = sum(r["percent"] for r in rows) // len(rows) if rows else 0
        text += f"📁 <b>{g['name']}</b> — o'rtacha: <b>{total_avg}%</b>\n"
        for r in sorted(rows, key=lambda x: -x["percent"]):
            bar = "🟢" if r["percent"] >= 70 else ("🟡" if r["percent"] >= 40 else "🔴")
            text += f"  {bar} {r['name']}: {r['correct']}/{r['total']} ({r['percent']}%)\n"
        text += "\n"
    if len(text) > 4000:
        for chunk in [text[i:i+4000] for i in range(0, len(text), 4000)]:
            await update.message.reply_text(chunk, parse_mode="HTML")
    else:
        await update.message.reply_text(text, parse_mode="HTML")


# ════════════════════════════════════════════════════════════
#  AVTOMATIK ESLATMA
# ════════════════════════════════════════════════════════════

async def send_reminders(bot):
    from database import get_conn as _gc
    conn = _gc()
    homeworks = conn.execute("""
        SELECT h.*, g.name as group_name
        FROM homeworks h
        JOIN groups g ON h.group_id = g.id
        WHERE h.deadline BETWEEN DATETIME('now', '+1 hour') AND DATETIME('now', '+3 hours')
    """).fetchall()
    for hw in homeworks:
        students = conn.execute(
            "SELECT * FROM students WHERE group_id=?", (hw["group_id"],)
        ).fetchall()
        for st in students:
            sub = conn.execute(
                "SELECT status FROM submissions WHERE homework_id=? AND student_id=?",
                (hw["id"], st["id"])
            ).fetchone()
            if sub and sub["status"] == "correct":
                continue
            if st["telegram_id"]:
                try:
                    await bot.send_message(
                        chat_id=st["telegram_id"],
                        text=(
                            f"⏰ <b>Eslatma!</b>\n\n"
                            f"📖 <b>{hw['subject']}</b> vazifasini topshirishga\n"
                            f"2 soat qoldi!\n\n"
                            f"/send_hw orqali yuboring."
                        ),
                        parse_mode="HTML"
                    )
                except Exception:
                    pass
    conn.close()


# ════════════════════════════════════════════════════════════
#  OTA-ONA PANELI
# ════════════════════════════════════════════════════════════

async def parent_child_report(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    parent_id = update.effective_user.id
    from database import get_conn as _gc
    conn = _gc()
    student = conn.execute(
        "SELECT * FROM students WHERE parent_id=?", (parent_id,)
    ).fetchone()
    conn.close()

    if not student:
        await update.message.reply_text(
            "Siz hech qaysi o'quvchiga ota-ona sifatida biriktirilmagansiz.\n"
            "Ustozingizdan so'rang."
        )
        return

    report = get_child_weekly_report(student["id"])
    s = get_student_stats(student["id"])

    text = (
        f"👨‍👩‍👧 <b>Farzandingiz: {report['student']['name']}</b>\n"
        f"📁 Guruh: <b>{report['student'].get('group_name', '?')}</b>\n\n"
        f"📅 <b>Bu hafta ({len(report['homeworks'])} ta vazifa):</b>\n\n"
    )
    for hw in report["homeworks"]:
        icons = {"correct": "✅", "wrong": "❌", "pending": "⏳", "not_submitted": "🚫", "missed": "🚫"}
        icon = icons.get(hw["status"], "🚫")
        text += f"{icon} {hw['subject']}\n"
    text += (
        f"\n📈 <b>30 kunlik natija:</b>\n"
        f"✅ Bajardi: {s['correct']}/{s['total']} ({s['percent']}%)\n"
        f"🚫 Bajarmadi: {s['missed']}\n"
    )
    await update.message.reply_text(text, parse_mode="HTML")


async def send_weekly_parent_reports(bot):
    students = get_all_parents_for_weekly()
    for st in students:
        report = get_child_weekly_report(st["id"])
        s = get_student_stats(st["id"])
        correct_list = [hw["subject"] for hw in report["homeworks"] if hw["status"] == "correct"]
        missed_list  = [hw["subject"] for hw in report["homeworks"] if hw["status"] in ("not_submitted", "missed", "wrong")]
        text = (
            f"📊 <b>Haftalik hisobot</b>\n"
            f"👤 Farzandingiz: <b>{st['name']}</b>\n\n"
        )
        if correct_list:
            text += "✅ Bajardi:\n" + "\n".join(f"  • {subj}" for subj in correct_list) + "\n\n"
        if missed_list:
            text += "🚫 Bajarmadi:\n" + "\n".join(f"  • {subj}" for subj in missed_list) + "\n\n"
        text += f"📈 Faollik: <b>{s['percent']}%</b>"
        if st["parent_id"]:
            try:
                await bot.send_message(chat_id=st["parent_id"], text=text, parse_mode="HTML")
            except Exception:
                pass


# ════════════════════════════════════════════════════════════
#  VAZIFANI O'CHIRISH / TAHRIRLASH
# ════════════════════════════════════════════════════════════

@teacher_only
async def delete_hw_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    hws = get_all_active_homeworks()
    if not hws:
        await update.message.reply_text("Aktiv vazifalar yo'q.")
        return ConversationHandler.END
    keyboard = [[f"❌ {hw['id']}: {hw['subject']} [{hw['group_name']}]"] for hw in hws]
    await update.message.reply_text(
        "Qaysi vazifani o'chirmoqchisiz?",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True)
    )
    return DELETE_HW_CHOOSE


async def delete_hw_choose(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    try:
        hw_id = int(text.replace("❌ ", "").split(":")[0].strip())
    except (ValueError, IndexError):
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return DELETE_HW_CHOOSE
    hw = get_homework_by_id_for_delete(hw_id)
    if not hw:
        await update.message.reply_text("Topilmadi.")
        return ConversationHandler.END
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Ha, o'chirish", callback_data=f"delhw:{hw_id}"),
        InlineKeyboardButton("❌ Bekor", callback_data="delhw:cancel"),
    ]])
    await update.message.reply_text(
        f"<b>{hw['subject']}</b> vazifasini o'chirishni tasdiqlaysizmi?\n"
        f"⚠️ Barcha topshiriqlar ham o'chadi!",
        parse_mode="HTML", reply_markup=kb
    )
    return ConversationHandler.END


async def delete_hw_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    parts = query.data.split(":")
    if parts[1] == "cancel":
        await query.edit_message_text("❌ Bekor qilindi.")
        return
    hw_id = int(parts[1])
    hw = get_homework_by_id_for_delete(hw_id)
    delete_homework(hw_id)
    await query.edit_message_text(
        f"✅ <b>{hw['subject'] if hw else hw_id}</b> vazifasi o'chirildi.",
        parse_mode="HTML"
    )


@teacher_only
async def edit_hw_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    hws = get_all_active_homeworks()
    if not hws:
        await update.message.reply_text("Aktiv vazifalar yo'q.")
        return ConversationHandler.END
    keyboard = [[f"✏️ {hw['id']}: {hw['subject']} [{hw['group_name']}]"] for hw in hws]
    await update.message.reply_text(
        "Qaysi vazifani tahrirlaysiz?",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True)
    )
    return EDIT_HW_CHOOSE


async def edit_hw_choose(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    try:
        hw_id = int(text.replace("✏️ ", "").split(":")[0].strip())
    except (ValueError, IndexError):
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return EDIT_HW_CHOOSE
    hw = get_homework_by_id_for_delete(hw_id)
    if not hw:
        await update.message.reply_text("Topilmadi.")
        return ConversationHandler.END
    ctx.user_data["edit_hw_id"] = hw_id
    keyboard = [["📖 Mavzu", "📝 Tavsif", "⏰ Muddat"]]
    await update.message.reply_text(
        f"<b>{hw['subject']}</b> — nimani o'zgartirasiz?",
        parse_mode="HTML",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True)
    )
    return EDIT_HW_FIELD


async def edit_hw_field(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    field = update.message.text.strip()
    ctx.user_data["edit_hw_field"] = field
    if field == "⏰ Muddat":
        keyboard = [["24 soat", "48 soat"], ["72 soat", "1 hafta"]]
        await update.message.reply_text(
            "Yangi muddatni tanlang:",
            reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True)
        )
    elif field in ("📖 Mavzu", "📝 Tavsif"):
        prompts = {"📖 Mavzu": "Yangi mavzuni kiriting:", "📝 Tavsif": "Yangi tavsifni kiriting:"}
        await update.message.reply_text(prompts[field], reply_markup=ReplyKeyboardRemove())
    else:
        await update.message.reply_text("Ro'yxatdan tanlang.")
        return EDIT_HW_FIELD
    return EDIT_HW_VALUE


async def edit_hw_value(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    value = update.message.text.strip()
    hw_id = ctx.user_data["edit_hw_id"]
    field = ctx.user_data["edit_hw_field"]
    hours_map = {"24 soat": 24, "48 soat": 48, "72 soat": 72, "1 hafta": 168}

    if field == "📖 Mavzu":
        update_homework(hw_id, subject=value)
    elif field == "📝 Tavsif":
        update_homework(hw_id, description=value)
    elif field == "⏰ Muddat":
        hours = hours_map.get(value)
        if not hours:
            await update.message.reply_text("Ro'yxatdan tanlang.")
            return EDIT_HW_VALUE
        deadline = datetime.now() + timedelta(hours=hours)
        update_homework(hw_id, deadline=deadline.strftime("%Y-%m-%d %H:%M:%S"))
        value = deadline.strftime("%d.%m.%Y %H:%M")

    await update.message.reply_text(
        f"✅ Vazifa yangilandi: <b>{value}</b>",
        parse_mode="HTML", reply_markup=ReplyKeyboardRemove()
    )
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════
#  MAIN — eng oxirida, barcha funksiyalar aniqlangandan keyin
# ════════════════════════════════════════════════════════════

def main():
    import asyncio, sys
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    init_db()
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    # ── Conversation handlerlar ──────────────────────────────
    add_group_conv = ConversationHandler(
        entry_points=[CommandHandler("add_group", add_group_start)],
        states={ADD_GROUP_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_group_name)]},
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    add_student_conv = ConversationHandler(
        entry_points=[CommandHandler("add_student", add_student_start)],
        states={
            ADD_STUDENT_NAME:   [MessageHandler(filters.TEXT & ~filters.COMMAND, add_student_name)],
            ADD_STUDENT_GROUP:  [MessageHandler(filters.TEXT & ~filters.COMMAND, add_student_group)],
            ADD_STUDENT_PARENT: [MessageHandler(
                (filters.TEXT | filters.COMMAND) & ~filters.Regex("^/cancel$"),
                add_student_parent_handler
            )],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    link_conv = ConversationHandler(
        entry_points=[CommandHandler("link_student", link_student_start)],
        states={
            LINK_CHOOSE_GROUP:   [MessageHandler(filters.TEXT & ~filters.COMMAND, link_choose_group)],
            LINK_CHOOSE_STUDENT: [MessageHandler(filters.TEXT & ~filters.COMMAND, link_choose_student)],
            LINK_TG_ID:          [MessageHandler(filters.TEXT & ~filters.COMMAND, link_tg_id)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    move_conv = ConversationHandler(
        entry_points=[CommandHandler("move_student", move_student_start)],
        states={
            MOVE_CHOOSE_STUDENT: [MessageHandler(filters.TEXT & ~filters.COMMAND, move_choose_student)],
            MOVE_CHOOSE_GROUP:   [MessageHandler(filters.TEXT & ~filters.COMMAND, move_choose_group)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    new_hw_conv = ConversationHandler(
        entry_points=[CommandHandler("new_hw", new_hw_start)],
        states={
            HW_TARGET_TYPE:        [MessageHandler(filters.TEXT & ~filters.COMMAND, hw_target_type)],
            HW_CHOOSE_GROUP:       [MessageHandler(filters.TEXT & ~filters.COMMAND, hw_choose_group)],
            HW_CHOOSE_STUDENT_IND: [MessageHandler(filters.TEXT & ~filters.COMMAND, hw_choose_student_ind)],
            HW_SUBJECT:            [MessageHandler(filters.TEXT & ~filters.COMMAND, hw_subject)],
            HW_DESCRIPTION:        [MessageHandler(filters.TEXT & ~filters.COMMAND, hw_description)],
            HW_DEADLINE:           [MessageHandler(filters.TEXT & ~filters.COMMAND, hw_deadline)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    submit_conv = ConversationHandler(
        entry_points=[CommandHandler("send_hw", send_hw_start)],
        states={
            SUBMIT_CHOOSE_HW: [MessageHandler(filters.TEXT & ~filters.COMMAND, submit_choose_hw)],
            SUBMIT_CONTENT:   [MessageHandler(
                (filters.TEXT | filters.PHOTO | filters.Document.ALL) & ~filters.COMMAND,
                submit_content
            )],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    asst_check_conv = ConversationHandler(
        entry_points=[MessageHandler(
            filters.TEXT & filters.Regex("^📋 Vazifalarni tekshirish$"),
            asst_check_start
        )],
        states={
            ASST_CHECK_TYPE:   [MessageHandler(filters.TEXT & ~filters.COMMAND, asst_check_type)],
            ASST_CHOOSE_GROUP: [MessageHandler(filters.TEXT & ~filters.COMMAND, asst_choose_group)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    assign_conv = ConversationHandler(
        entry_points=[CommandHandler("assign_assistant", assign_assistant_start)],
        states={
            ASSIGN_CHOOSE_ASST:  [MessageHandler(filters.TEXT & ~filters.COMMAND, assign_choose_asst)],
            ASSIGN_CHOOSE_GROUP: [MessageHandler(filters.TEXT & ~filters.COMMAND, assign_choose_group)],
            ASSIGN_ACTION:       [MessageHandler(filters.TEXT & ~filters.COMMAND, assign_action)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    asst_report_conv = ConversationHandler(
        entry_points=[CommandHandler("asst_report", asst_report_start)],
        states={
            ASST_REPORT_CHOOSE: [MessageHandler(filters.TEXT & ~filters.COMMAND, asst_report_choose)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    link_parent_conv = ConversationHandler(
        entry_points=[CommandHandler("link_parent", link_parent_start)],
        states={
            LPAR_CHOOSE_GROUP:   [MessageHandler(filters.TEXT & ~filters.COMMAND, lpar_choose_group)],
            LPAR_CHOOSE_STUDENT: [MessageHandler(filters.TEXT & ~filters.COMMAND, lpar_choose_student)],
            LPAR_TG_ID:          [MessageHandler(filters.TEXT & ~filters.COMMAND, lpar_tg_id)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    retry_assign_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(retry_assign_callback, pattern="^retry_assign:")],
        states={
            RETRY_HW_SUBJECT:  [MessageHandler(filters.TEXT & ~filters.COMMAND, retry_hw_subject)],
            RETRY_HW_DESC:     [MessageHandler(filters.TEXT & ~filters.COMMAND, retry_hw_desc)],
            RETRY_HW_DEADLINE: [MessageHandler(filters.TEXT & ~filters.COMMAND, retry_hw_deadline)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    retry_submit_conv = ConversationHandler(
        entry_points=[CommandHandler("send_retry", send_retry_start)],
        states={
            RETRY_SUBMIT_CHOOSE:  [MessageHandler(filters.TEXT & ~filters.COMMAND, retry_submit_choose)],
            RETRY_SUBMIT_CONTENT: [MessageHandler(
                (filters.TEXT | filters.PHOTO | filters.Document.ALL) & ~filters.COMMAND,
                retry_submit_content
            )],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    delete_hw_conv = ConversationHandler(
        entry_points=[CommandHandler("delete_hw", delete_hw_start)],
        states={
            DELETE_HW_CHOOSE: [MessageHandler(filters.TEXT & ~filters.COMMAND, delete_hw_choose)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    edit_hw_conv = ConversationHandler(
        entry_points=[CommandHandler("edit_hw", edit_hw_start)],
        states={
            EDIT_HW_CHOOSE: [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_hw_choose)],
            EDIT_HW_FIELD:  [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_hw_field)],
            EDIT_HW_VALUE:  [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_hw_value)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    # ── Handlerlarni qo'shish (ConversationHandler lar birinchi) ──
    app.add_handler(delete_hw_conv)
    app.add_handler(edit_hw_conv)
    app.add_handler(retry_assign_conv)
    app.add_handler(retry_submit_conv)
    app.add_handler(add_group_conv)
    app.add_handler(add_student_conv)
    app.add_handler(link_conv)
    app.add_handler(move_conv)
    app.add_handler(new_hw_conv)
    app.add_handler(submit_conv)
    app.add_handler(asst_check_conv)
    app.add_handler(assign_conv)
    app.add_handler(asst_report_conv)
    app.add_handler(link_parent_conv)

    # ── Oddiy command handlerlar ──
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("groups", groups_cmd))
    app.add_handler(CommandHandler("students", students_cmd))
    app.add_handler(CommandHandler("pending", pending_cmd))
    app.add_handler(CommandHandler("report", report_cmd))
    app.add_handler(CommandHandler("period_report", period_report_menu))
    app.add_handler(CommandHandler("weekly_missed", weekly_missed_report))
    app.add_handler(CommandHandler("my_stats", my_stats))
    app.add_handler(CommandHandler("group_stats", group_stats_cmd))
    app.add_handler(CommandHandler("child_report", parent_child_report))
    app.add_handler(CommandHandler("homeworks", student_homeworks))
    app.add_handler(CommandHandler("assistants", assistant_list_cmd))

    # ── Callback handlerlar ──
    app.add_handler(CallbackQueryHandler(period_report_callback, pattern="^preport:"))
    app.add_handler(CallbackQueryHandler(retry_approve_callback, pattern="^r(approve|reject):"))
    app.add_handler(CallbackQueryHandler(delete_hw_callback, pattern="^delhw:"))
    app.add_handler(CallbackQueryHandler(callback_handler))

    # ── Matn handler (eng oxirida) ──
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_message_handler))

    logger.info("Bot ishga tushdi...")
    app.run_polling()


if __name__ == "__main__":
    main()