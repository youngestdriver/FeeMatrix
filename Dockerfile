FROM python:3.12-alpine

WORKDIR /app

COPY crypto-fee-server.py crypto-fee-editor.html crypto-transfer-fees.json manifest.webmanifest sw.js ./
COPY icons ./icons

ENV PYTHONUNBUFFERED=1 \
    FEEMATRIX_DATA_DIR=/data

EXPOSE 8888
VOLUME ["/data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8888/health', timeout=3)" || exit 1

CMD ["python3", "/app/crypto-fee-server.py", "--host", "0.0.0.0", "--port", "8888"]
