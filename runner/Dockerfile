# GoClip's machine for customers' jobs (owner 2026-12-23). One container = one job, then it ends. Built from the repo's root:
#   docker build -f runner/Dockerfile -t goclip-runner .
FROM python:3.12-slim-bookworm
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 HF_HOME=/opt/hf PUPPETEER_CACHE_DIR=/opt/puppeteer PYTHONUNBUFFERED=1 \
    VIDEO_REPOS_SKIP="mcp-for-blender lemo-opuscar"
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends ca-certificates curl git ffmpeg jq procps util-linux build-essential pkg-config \
      libcairo2-dev libpango1.0-dev fonts-inter fonts-jetbrains-mono fonts-noto-color-emoji fonts-liberation \
      libnss3 libnspr4 libdbus-1-3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 \
      libxrandr2 libgbm1 libasound2 libxshmfence1 libgl1 libglib2.0-0 >/dev/null \
  && curl -fsSL https://nodejs.org/dist/v22.21.1/node-v22.21.1-linux-x64.tar.xz | tar -xJ -C /usr/local --strip-components=1 \
  && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install -q --no-cache-dir -e . 'faster-whisper>=1.1,<2' 'opencv-python-headless>=4.8,<5' 'openvino>=2024.4' 'numpy>=2,<3' 'pillow>=10,<13' 'claude-agent-sdk==0.2.204'
COPY config ./config
COPY remotion/package.json remotion/package-lock.json remotion/tsconfig.json ./remotion/
COPY tools/setup_video_repos.sh ./tools/
RUN bash tools/setup_video_repos.sh && rm -rf /root/.npm /root/.cache/pip \
  && (cd remotion && npx remotion browser ensure >/dev/null && npx -y puppeteer browsers install chrome >/dev/null)
RUN python -c "from faster_whisper import WhisperModel as W; [W(m, device='cpu', compute_type='int8') for m in ('small', 'large-v3-turbo')]"
COPY remotion/library ./remotion/library
COPY tools/goclip_workspace.sh tools/goclip_collect.sh tools/goclip_agent.py ./tools/
COPY assets/goclip ./assets/goclip
COPY assets/fonts ./assets/fonts
COPY assets/brand/golide-symbol.png ./assets/brand/golide-symbol.png
RUN useradd -m editor && chmod -R a+rX /app /opt
CMD ["python", "-m", "golide_engine.goclip.runner"]
