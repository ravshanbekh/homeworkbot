# ============================================================
#  scheduler.py  —  Avtomatik vazifalar
# ============================================================

import asyncio
import logging
from datetime import datetime

from telegram import Bot
from config import BOT_TOKEN, CHECK_INTERVAL_MINUTES
from database import get_overdue_not_submitted, set_submission_status

logger = logging.getLogger(__name__)


async def check_deadlines(bot: Bot):
    """Muddati o'tgan, topshirmagan o'quvchilarga xabar."""
    overdue = get_overdue_not_submitted()
    for row in overdue:
        set_submission_status(row["hw_id"], row["student_id"], "missed")
        if row["telegram_id"]:
            try:
                await bot.send_message(
                    chat_id=row["telegram_id"],
                    text=(
                        f"⏰ <b>Muddat o'tdi!</b>\n\n"
                        f"«{row['subject']}» uyga vazifasini vaqtida topshirmadingiz.\n"
                        f"Ustoz xabardor qilindi."
                    ), parse_mode="HTML"
                )
            except Exception as e:
                logger.warning(f"Xabar yuborib bo'lmadi: {e}")
        if row["parent_id"]:
            try:
                await bot.send_message(
                    chat_id=row["parent_id"],
                    text=(
                        f"🚫 Farzandingiz <b>{row['name']}</b> «{row['subject']}» "
                        f"uyga vazifasini belgilangan muddatda topshirmadi."
                    ), parse_mode="HTML"
                )
            except Exception as e:
                logger.warning(f"Ota-onaga xabar yuborib bo'lmadi: {e}")


async def send_reminders(bot: Bot):
    """Muddatga 2 soat qolgan vazifalar uchun eslatma."""
    from database import get_conn
    conn = get_conn()
    homeworks = conn.execute("""
        SELECT h.*, g.name as group_name
        FROM homeworks h JOIN groups g ON h.group_id = g.id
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
                            f"📖 <b>{hw['subject']}</b> vazifasini\n"
                            f"topshirishga ~2 soat qoldi!\n\n"
                            f"/send_hw orqali yuboring."
                        ), parse_mode="HTML"
                    )
                except Exception:
                    pass
    conn.close()


async def send_weekly_parent_reports(bot: Bot):
    """Yakshanba kuni barcha ota-onalarga haftalik hisobot."""
    from database import get_all_parents_for_weekly, get_child_weekly_report, get_student_stats
    students = get_all_parents_for_weekly()
    for st in students:
        try:
            report = get_child_weekly_report(st["id"])
            s = get_student_stats(st["id"])
            correct_list = [hw["subject"] for hw in report["homeworks"] if hw["status"] == "correct"]
            missed_list  = [hw["subject"] for hw in report["homeworks"] if hw["status"] in ("not_submitted", "missed", "wrong")]
            text = (
                f"📊 <b>Haftalik hisobot</b>\n"
                f"👤 Farzandingiz: <b>{st['name']}</b>\n\n"
            )
            if correct_list:
                text += "✅ <b>Bajardi:</b>\n" + "\n".join(f"  • {s}" for s in correct_list) + "\n\n"
            if missed_list:
                text += "🚫 <b>Bajarmadi:</b>\n" + "\n".join(f"  • {s}" for s in missed_list) + "\n\n"
            text += f"📈 Faollik: <b>{s['percent']}%</b>"
            if st["parent_id"]:
                await bot.send_message(chat_id=st["parent_id"], text=text, parse_mode="HTML")
        except Exception as e:
            logger.warning(f"Ota-onaga haftalik xabar yuborib bo'lmadi: {e}")


async def scheduler_loop():
    bot = Bot(token=BOT_TOKEN)
    logger.info("Scheduler ishga tushdi.")
    reminder_sent_hours = set()

    while True:
        now = datetime.now()
        try:
            await check_deadlines(bot)
            await send_reminders(bot)

            # Har yakshanba soat 19:00 da ota-onalarga haftalik hisobot
            if now.weekday() == 6 and now.hour == 19 and now.minute < 30:
                key = f"weekly_{now.strftime('%Y-%W')}"
                if key not in reminder_sent_hours:
                    await send_weekly_parent_reports(bot)
                    reminder_sent_hours.add(key)
                    # Xotira tozalash
                    if len(reminder_sent_hours) > 10:
                        reminder_sent_hours.pop()

        except Exception as e:
            logger.error(f"Scheduler xatosi: {e}")

        await asyncio.sleep(CHECK_INTERVAL_MINUTES * 60)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(scheduler_loop())