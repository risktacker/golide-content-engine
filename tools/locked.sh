#!/usr/bin/env bash
# The repository is public, so anyone signed in to GitHub can download what one job hands to the next. A client's clip goes locked:
#   LOCK=<a secret both jobs have> tools/locked.sh lock <folder>   -> <folder>.locked/box
#   LOCK=...                       tools/locked.sh open <folder>   <- <folder>.locked/box
set -euo pipefail
[ -n "${LOCK:-}" ] || { echo "::error::no key to lock the files with"; exit 1; }
export PASS; PASS=$(printf '%s' "goclip:${GITHUB_RUN_ID:-0}:$LOCK" | sha256sum | cut -d' ' -f1)
case "$1" in
  lock) mkdir -p "$2.locked"; tar -C "$2" -cf - . | openssl enc -aes-256-cbc -pbkdf2 -salt -pass env:PASS -out "$2.locked/box" ;;
  open) mkdir -p "$2"; openssl enc -d -aes-256-cbc -pbkdf2 -pass env:PASS -in "$2.locked/box" | tar -C "$2" -xf - ; rm -rf "$2.locked" ;;
esac
