FROM python:3.10-slim

WORKDIR /app

# ترقية pip وتثبيت المكتبات
RUN pip install --upgrade pip --default-timeout=1000
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# نسخ وتشغيل البوت
COPY bot.py .
CMD ["python", "bot.py"]