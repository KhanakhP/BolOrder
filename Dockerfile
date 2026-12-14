FROM python:3.12-slim

WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# lite: API speech, fits 512 MB hosts. full: adds local STT/TTS/embeddings (CPU torch).
ARG PROFILE=lite
ENV PROFILE=${PROFILE}
COPY pyproject.toml README.md ./
COPY bolorder ./bolorder
RUN if [ "$PROFILE" = "full" ]; then \
      pip install --no-cache-dir torch torchaudio torchcodec \
        --index-url https://download.pytorch.org/whl/cpu; fi \
    && pip install --no-cache-dir ".[${PROFILE}]"

COPY data ./data
COPY mcp_server ./mcp_server
COPY bot ./bot
COPY dashboard ./dashboard

CMD ["python", "bot/telegram_bot.py"]
