FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg fontconfig fonts-inter fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md ./
COPY karaoke ./karaoke
# CPU wheels keep the image small; for a GPU host start from a CUDA base image and drop the index URL.
RUN pip install --no-cache-dir torch torchaudio --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir ".[ml]"
# Bake the model weights into the image so jobs never download anything.
RUN python -m karaoke fetch-models

ENV KARAOKE_DATA=/data
VOLUME /data
EXPOSE 8000
CMD ["python", "-m", "karaoke", "serve", "--host", "0.0.0.0", "--port", "8000"]
