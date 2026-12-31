#!/usr/bin/env bash
# What leaves the editor's folder: the finished video, its report, and the project itself so the edit can be changed later.
# usage: goclip_collect.sh <workspace> <done>
set -euo pipefail
WS="$1"; mkdir -p "$2"; DONE="$(cd "$2" && pwd)"; cd "$WS"
for r in repos/*/; do [ -z "$(git -C "$r" status --porcelain 2>/dev/null)" ] || echo "::warning::$r was changed by the editor"; done
test -s out/final.mp4
cp out/final.mp4 public/clip.mp4 "$DONE/"
cp out/report.json PLAN.md out/spans.json captions.json clip.json "$DONE/" 2>/dev/null || true
cp src/stage.json "$DONE/" 2>/dev/null || true
cp -r src "$DONE/src"
tar -czf "$DONE/project.tgz" --exclude=./node_modules --exclude=./repos --exclude=./out --exclude=./.claude \
  --exclude=./public/clip.mp4 --exclude=./clip.json --exclude=./BRIEF.md --exclude=./FIX.md --exclude=./PROBLEMS.txt \
  --exclude='./package*.json' .
