FROM python:3.11-slim

# Tizim paketlari (psycopg2 uchun libpq kerak)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev \
    gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Avval dependencieslarni o'rnatish (cache uchun)
COPY requirement.txt .
RUN pip install --no-cache-dir -r requirement.txt

# Manba kodlarni nusxalash
COPY . .

# Bot ishga tushirish
CMD ["python", "bot.py"]
