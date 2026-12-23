FROM python:3.12-slim
WORKDIR /app
COPY app.py .
RUN useradd -m app && mkdir -p /app/data && chown -R app /app
USER app
ENV STATE_FILE=/app/data/seen.json INTERVAL=21600
VOLUME ["/app/data"]
# 每 INTERVAL 秒检查一次并推送新免费游戏（默认 6 小时）
CMD ["sh", "-c", "while true; do python3 app.py --notify; sleep ${INTERVAL}; done"]
