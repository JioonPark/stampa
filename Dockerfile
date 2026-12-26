FROM python:3.11-slim

# CadQuery(OpenCascade) 실행에 필요한 시스템 라이브러리와 기본 폰트
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 libglib2.0-0 libxrender1 libxext6 libsm6 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY stamp_gen.py app.py stampa_logo.json stampa_digits.json ./
COPY static/ ./static/
# 측면 숫자에 폰트 파일을 쓸 경우: COPY fonts/ ./fonts/  후 stamp_gen.py 의 FONT 를 "fonts/파일명.otf" 로 지정

ENV PORT=8080 PYTHONUNBUFFERED=1
EXPOSE 8080
CMD exec uvicorn app:app --host 0.0.0.0 --port $PORT
