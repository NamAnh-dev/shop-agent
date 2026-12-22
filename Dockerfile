# Giao diện Shop Agent: xem lại lượt chấm chạy được ngay, không cần LLM.
#     docker compose up --build        rồi mở http://localhost:8501
FROM python:3.12-slim
WORKDIR /srv
# Cài thư viện trước khi chép code: sửa code thì Docker không phải cài lại từ đầu
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home shop && chown -R shop /srv
USER shop
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"
CMD ["streamlit", "run", "app/streamlit_app.py", "--server.address=0.0.0.0", "--server.headless=true"]
