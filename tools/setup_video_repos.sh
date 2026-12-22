#!/usr/bin/env bash
# Installs the explainer-video repos (config/video-repos.json): clones each at its pinned commit into
# .cache/video-repos, installs manim + librosa, the Remotion project's packages, and links every repo's Claude skill
# into .claude/skills so Claude Code on the PC loads them. Safe to run again.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
CACHE="${VIDEO_REPOS_DIR:-$ROOT/.cache/video-repos}"; mkdir -p "$CACHE" .claude/skills
python3 - "$CACHE" <<'PY' | while IFS='|' read -r name url commit; do
import json,sys
import os
skip=set(os.environ.get("VIDEO_REPOS_SKIP","").split())
for r in json.load(open("config/video-repos.json"))["repos"]:
    if r["name"] not in skip: print(f"{r['name']}|{r['url']}|{r['commit']}")
PY
  dir="$CACHE/$name"
  if [ ! -d "$dir/.git" ]; then git init -q "$dir"; git -C "$dir" remote add origin "$url"; fi
  if [ "$(git -C "$dir" rev-parse HEAD 2>/dev/null || true)" != "$commit" ]; then
    git -C "$dir" fetch -q --depth 1 origin "$commit" && git -C "$dir" checkout -q FETCH_HEAD
  fi
  echo "ok $name @ ${commit:0:7}"
done
# Claude skills shipped by the repos
link() { if [ -f "$1/SKILL.md" ]; then ln -sfn "$1" ".claude/skills/$2" && echo "skill $2"; fi; }
link "$CACHE/video-shotcraft" video-shotcraft
link "$CACHE/pixelfx/skills/pixelfx" pixelfx
link "$CACHE/lemo-opuscar/tools/directory" lemo-opuscar-directory
python3 -m pip install -q $(python3 -c "import json;print(' '.join(json.load(open('config/video-repos.json'))['python']))") || \
  python3 -m pip install -q --break-system-packages $(python3 -c "import json;print(' '.join(json.load(open('config/video-repos.json'))['python']))")
(cd remotion && npm install --no-audit --no-fund --loglevel=error)
echo "video repos ready in $CACHE"
