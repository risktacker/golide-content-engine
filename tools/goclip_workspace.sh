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
if [ "$MODE" != fix ] && [ -d remotion/goclip ]; then       # the owner's own: the shared screen, ready to use, and the lines of the captions the engine lays over
  cp -r remotion/goclip remotion/library "$WS/src/"; rm -f "$WS/src/library/bake.tsx" "$WS/src/library/styles.tsx" "$WS/src/library/captions.tsx" "$WS/src/library/Library.tsx" "$WS/src/library/index.ts" "$WS/src/library/stills.mjs"
  if [ -s "$IN/wide.mp4" ]; then      # the uncropped picture, and who talks where in it
    cp "$IN/wide.mp4" "$WS/public/wide.mp4"; jq '.camera' "$IN/clip.json" > "$WS/src/camera.json"; jq 'del(.camera)' "$IN/clip.json" > "$WS/clip.json"
    echo '{"turns": [{"from": 0, "mode": "share"}]}' > "$WS/src/stage.json"
  else rm -rf "$WS/src/goclip"; fi
fi
if [ "$MODE" != fix ] || [ -s "$IN/caps.json" ]; then PYTHONPATH=src python3 -m golide_engine.goclip.pro_edit lines "$WS"; fi
if [ "$MODE" = fix ]; then       # the edit's own project comes back; only what was asked is changed
  tar -xzf "$IN/project.tgz" -C "$WS" --no-same-owner
  cp config/goclip-fix-brief.md "$WS/FIX.md"; printf '\n%s\n' "$CHANGE" >> "$WS/FIX.md"
  if [ -s "$IN/caps.json" ]; then printf '\nThis edit has no captions in it: the engine lays them over afterwards. Draw none, and write out/spans.json again (BRIEF.md, rule 5).\n' >> "$WS/FIX.md"; fi
fi
for r in remotion video-shotcraft librosa manim pixelfx react-three-rapier; do cp -r ".cache/video-repos/$r" "$WS/repos/$r"; done
ln -s "$WS/repos/video-shotcraft" "$WS/.claude/skills/video-shotcraft"
ln -s "$WS/repos/pixelfx/skills/pixelfx" "$WS/.claude/skills/pixelfx"
