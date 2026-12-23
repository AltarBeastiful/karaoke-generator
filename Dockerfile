# sphn (needed by demucs) has no Linux aarch64 wheel, so on ARM it is compiled here; on x86_64 pip
# just downloads the published one. diffq (needed by audio-separator) has no Python 3.12 wheel at all.
FROM python:3.12-slim AS wheels
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential cmake pkg-config libopus-dev \
 && rm -rf /var/lib/apt/lists/*
RUN pip wheel --no-cache-dir --no-deps sphn==0.2.1 -w /wheels
RUN pip wheel --no-cache-dir --no-deps diffq==0.2.4 -w /wheels

FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg fontconfig fonts-inter fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*

# Claude Code CLI for the optional AI review (native build, x86_64 and aarch64). It logs in with
# CLAUDE_CODE_OAUTH_TOKEN, given at run time: no token or API key goes in the image.
ARG CLAUDE_CODE_VERSION=2.1.355
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl \
 && rm -rf /var/lib/apt/lists/* \
 && curl -fsSL https://claude.ai/install.sh -o /tmp/install-claude.sh \
 && bash /tmp/install-claude.sh "$CLAUDE_CODE_VERSION" \
 && rm /tmp/install-claude.sh
ENV PATH=/root/.local/bin:$PATH DISABLE_AUTOUPDATER=1
RUN claude --version

WORKDIR /app
# The dependencies and the models come before the code, so that a change to the code does not fetch
# them again (about 3 GB). The empty package stands in for it until then.
COPY pyproject.toml ./
RUN mkdir karaoke && touch README.md karaoke/__init__.py
COPY --from=wheels /wheels /wheels
# CPU wheels keep the image small; for a GPU host start from a CUDA base image and drop the index URL.
# The versions are pinned in pyproject.toml too, or the second install would replace torch with a newer
# one that this torchaudio cannot load. torchvision (audio-separator brings it in) comes from here as
# well: the one on PyPI does not load beside the CPU build of torch.
RUN pip install --no-cache-dir torch==2.11.0 torchaudio==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir /wheels/*.whl ".[ml]"
# Bake the model weights into the image so jobs never download anything.
COPY karaoke/models.py /tmp/fetch/models.py
RUN python /tmp/fetch/models.py

COPY README.md ./
COPY karaoke ./karaoke
RUN pip install --no-cache-dir --no-deps .

# The commit the image was built from, shown in a karaoke's details (deploy/deploy.sh passes it).
ARG KARAOKE_VERSION=unknown
ENV KARAOKE_VERSION=$KARAOKE_VERSION

ENV KARAOKE_DATA=/data
VOLUME /data
EXPOSE 8000
CMD ["python", "-m", "karaoke", "serve", "--host", "0.0.0.0", "--port", "8000"]
