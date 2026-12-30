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
if [ "$MODE" != fix ] && [ -d remotion/goclip ]; then       # the owner's own: the two cards, ready to use, and the lines of the captions the engine lays over
  cp -r remotion/goclip remotion/library "$WS/src/"; rm -f "$WS/src/library/bake.tsx" "$WS/src/library/styles.tsx" "$WS/src/library/captions.tsx" "$WS/src/library/Library.tsx" "$WS/src/library/index.ts" "$WS/src/library/stills.mjs"
  if [ -s "$IN/cards.mp4" ]; then cp "$IN/cards.mp4" "$WS/public/cards.mp4"; fi
fi
if [ "$MODE" != fix ] || [ -s "$IN/caps.json" ]; then PYTHONPATH=src python3 -m golide_engine.goclip.pro_edit lines "$WS"; fi
if [ "$MODE" = fix ]; then       # the edit's own project comes back; only what was asked is changed
  tar -xzf "$IN/project.tgz" -C "$WS" --no-same-owner
  cp config/goclip-fix-brief.md "$WS/FIX.md"; printf '\n%s\n' "$CHANGE" >> "$WS/FIX.md"
  if [ -s "$IN/caps.json" ]; then printf '\nThis edit has no captions in it: the engine lays them over afterwards. Draw none, keep y=1150 to 1420 free, and write out/spans.json again (BRIEF.md, rule 5).\n' >> "$WS/FIX.md"; fi
fi
for r in remotion video-shotcraft librosa manim pixelfx react-three-rapier; do cp -r ".cache/video-repos/$r" "$WS/repos/$r"; done
ln -s "$WS/repos/video-shotcraft" "$WS/.claude/skills/video-shotcraft"
ln -s "$WS/repos/pixelfx/skills/pixelfx" "$WS/.claude/skills/pixelfx"
