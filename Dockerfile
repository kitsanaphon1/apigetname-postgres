# ---------- Stage 1: Builder ----------
FROM python:3.11-slim AS builder

WORKDIR /app

# ติดตั้ง dependencies สำหรับ build
RUN apt-get update && apt-get install -y build-essential libpq-dev && rm -rf /var/lib/apt/lists/*

# ใช้ requirements.txt (สร้างเพิ่มได้เอง: pip freeze > requirements.txt)
COPY requirements.txt .

RUN pip install --upgrade pip \
    && pip wheel --no-cache-dir --no-deps --wheel-dir /app/wheels -r requirements.txt


# ---------- Stage 2: Final Image ----------
FROM python:3.11-slim

WORKDIR /app

# system libs ที่จำเป็น
RUN apt-get update && apt-get install -y libpq-dev && rm -rf /var/lib/apt/lists/*

# คัดลอก wheels มาลง
COPY --from=builder /app/wheels /wheels
RUN pip install --no-cache /wheels/*

# คัดลอกโค้ด FastAPI
COPY . .

# expose port (uvicorn/gunicorn)
EXPOSE 8000

# ใช้ gunicorn + uvicorn worker (เหมาะ production)
CMD ["gunicorn", "-k", "uvicorn.workers.UvicornWorker", "main:app", "--bind", "0.0.0.0:8000", "--workers", "4"]
