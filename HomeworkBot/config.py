# ============================================================
#  config.py  —  Sozlamalar
#  Shu yerga o'zingizning ma'lumotlaringizni kiriting
# ============================================================

import os
from dotenv import load_dotenv

load_dotenv()

# 1) @BotFather dan olgan token
BOT_TOKEN = os.environ.get("BOT_TOKEN", "8913894213:AAFTOIRtEoy_o0GtXxX-EwMgj3ehd3_wQNU")

# 2) Sizning Telegram ID ingiz (@userinfobot ga yozing)
TEACHER_ID = int(os.environ.get("TEACHER_ID", "7033081509"))

# 2b) Yordamchi ustoz Telegram ID lari ro'yxati
# @userinfobot ga yozib ID larni oling va shu yerga qo'shing
_raw_assistants = os.environ.get("ASSISTANT_IDS", "8337072897,8452442361,8382831546")
ASSISTANT_IDS = [int(x.strip()) for x in _raw_assistants.split(",") if x.strip()]

# 3) O'quvchiga nechta qayta urinish berilsin
MAX_ATTEMPTS = int(os.environ.get("MAX_ATTEMPTS", "3"))

# 4) Muddat tekshiruvi qancha vaqtda bir ishlaydi (daqiqa)
CHECK_INTERVAL_MINUTES = int(os.environ.get("CHECK_INTERVAL_MINUTES", "30"))

# 5) PostgreSQL ulanish URL
DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://bot_user:bot_password@localhost:5432/homeworkbot"
)