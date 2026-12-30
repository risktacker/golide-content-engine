#!/usr/bin/env bash
# The editor's folder for one clip: the Remotion project, the repos as published, the clip and the brief.
# usage: goclip_workspace.sh <in> <workspace> <edit|fix> [what to change]
set -euo pipefail
IN="$1"; WS="$2"; MODE="$3"; CHANGE="${4:-}"
mkdir -p "$WS"/{public,out,src,repos,.claude/skills}
cp remotion/package.json remotion/package-lock.json remotion/tsconfig.json "$WS/"
if [ "${LINK_MODULES:-}" = 1 ]; then ln -s "$PWD/remotion/node_modules" "$WS/node_modules"; else cp -r remotion/node_modules "$WS/node_modules"; fi
cp "$IN/clip.mp4" "$WS/public/clip.mp4"; cp "$IN/clip.json" "$WS/clip.json"
cp config/goclip-edit-brief.md "$WS/BRIEF.md"
if [ "$MODE" != fix ] && [ -d remotion/goclip ]; then       # the owner's own: his second caption font and the two cards, ready to use
  cp -r remotion/goclip remotion/library "$WS/src/"; cp assets/fonts/captions/InstrumentSerif-Italic.woff2 "$WS/public/Serif.woff2"
  cp assets/fonts/captions/Poppins-ExtraBold.ttf "$WS/public/Cap.ttf"
  cp assets/fonts/captions/Bricolage-ExtraBold.woff2 "$WS/public/Bricolage.woff2"; cp assets/fonts/captions/ArchivoBlack.woff2 "$WS/public/Archivo.woff2"
  rm -f "$WS/src/goclip/looks.ts" "$WS/src/goclip/sheet.tsx"
  if [ -s "$IN/cards.mp4" ]; then cp "$IN/cards.mp4" "$WS/public/cards.mp4"; fi
  if grep -qE '"caption_font": *"(serif|pill|fill|poster|marker|plate)"' "$WS/clip.json"; then PYTHONPATH=src python3 -m golide_engine.goclip.pro_edit serif "$WS"; fi
fi
if [ "$MODE" = fix ]; then       # the edit's own project comes back; only what was asked is changed
  tar -xzf "$IN/project.tgz" -C "$WS" --no-same-owner
  cp config/goclip-fix-brief.md "$WS/FIX.md"; printf '\n%s\n' "$CHANGE" >> "$WS/FIX.md"
fi
for r in remotion video-shotcraft librosa manim pixelfx react-three-rapier; do cp -r ".cache/video-repos/$r" "$WS/repos/$r"; done
ln -s "$WS/repos/video-shotcraft" "$WS/.claude/skills/video-shotcraft"
ln -s "$WS/repos/pixelfx/skills/pixelfx" "$WS/.claude/skills/pixelfx"
