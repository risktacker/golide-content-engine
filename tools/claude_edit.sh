#!/usr/bin/env bash
# One run of the video editor (Claude Code) in the current folder. Owner 2026-12-22: "use claude plan then fall back on
# api if weekly usage is done". The caller gives ONE credential in the environment, so a run never sees the other one.
# usage: claude_edit.sh <model> <plan|api> <log.jsonl>      writes note= and limit= to $GITHUB_OUTPUT
# limit=weekly: the plan's weekly usage is finished (the only thing that may start the API run). At the 5-hour limit the
# run waits for the reset and carries on (once); a timeout or a broken edit stops the job.
# CHECK (optional): a command run after each finished edit; while it fails its words go to PROBLEMS.txt and the editor
# is asked to fix exactly those, up to 2 times.
set -uo pipefail
model="$1"; payer="$2"; log="$3"; out="${GITHUB_OUTPUT:-/dev/stdout}"
deadline=$(( $(date +%s) + ${EDIT_SECONDS:-7800} )); minutes=0; usd=0; prompt="${EDIT_PROMPT:-Read BRIEF.md and make the edit it describes, start to finish. If PLAN.md, src/ or out/ already hold work from an earlier start, carry on from it instead of doing it again.}"
events() { jq -cR 'fromjson? // empty' "$log"; }        # a line cut off by the timeout never breaks the reading
finish() { { echo "note=$1"; echo "limit=$2"; } >> "$out"; }
waited=0; round=0
while [ "$round" -le 2 ]; do
  left=$(( deadline - $(date +%s) )); [ "$left" -gt 60 ] || { finish "the editor ran out of time" ""; echo "::error::out of time"; exit 1; }
  timeout "$left" claude -p "$prompt" --model "$model" --output-format stream-json --verbose --permission-mode acceptEdits \
    --allowedTools "Bash,Read,Write,Edit,Glob,Grep,WebSearch,WebFetch,Skill,Agent" > "$log"
  code=$?
  events | jq -c 'select(.type=="result") | {is_error, num_turns, duration_ms, total_cost_usd, usage, result: (.result // "" | .[0:1500])}' | tail -1
  events | jq -c 'select(.type=="rate_limit_event")' | tail -2
  ok=$(events | jq -rs 'map(select(.type=="result")) | last | if . == null then false else (.is_error | not) end')
  # KEEP_AT_TIMEOUT=1: work that is finished and passes its check when the time is up is used, not thrown away
  if [ "$code" = 124 ] && [ "${KEEP_AT_TIMEOUT:-}" = 1 ] && [ -n "${CHECK:-}" ] && bash -c "$CHECK"; then
    finish "Claude $model on your $payer, stopped at the time limit with a film that passes" ""; exit 0
  fi
  if [ "$ok" != true ] || [ "$code" != 0 ]; then
    limit=""
    [ "$payer" = plan ] && limit=$(events | jq -rs '
      (map(select(.type=="rate_limit_event") | .rate_limit_info // {} | select(.status=="rejected")) | last | .rateLimitType // "") as $kind
      | (map(select(.type=="result")) | last | .result // "") as $said
      | if ($kind | startswith("seven_day")) or ($kind == "" and ($said | test("weekly limit"; "i"))) then "weekly" else "" end')
    # the 5-hour limit: wait for its reset, then carry on from the work already in the folder
    reset=$(events | jq -rs 'map(select(.type=="rate_limit_event") | .rate_limit_info // {} | select(.status=="rejected" and .rateLimitType=="five_hour")) | last | .resetsAt // 0')
    pause=$(( reset - $(date +%s) + 90 ))
    if [ "$payer" = plan ] && [ "$waited" = 0 ] && [ "$reset" -gt 0 ] && [ "$pause" -le "${MAX_WAIT:-10800}" ]; then
      [ "$pause" -gt 0 ] || pause=5
      echo "::notice::The plan's 5-hour limit is reached: waiting $((pause / 60)) min for the reset, then carrying on"
      sleep "$pause"; waited=1; deadline=$(( deadline + pause )); continue
    fi
    note=$(events | jq -rs 'map(select(.type=="result")) | last | if . == null then "the editor ran out of time" else (.result // "stopped early") end
      | gsub("[\\r\\n]+";" ") | .[0:280]')
    # a run that failed on the API still cost something: the real amount is said
    [ "$payer" = api ] && note="$note (the API, $(events | jq -rs --argjson u "$usd" 'map(select(.type=="result")) | last | "$\((($u + (.total_cost_usd // 0)) * 100 | round) / 100)"'))"
    finish "$note" "$limit"
    [ "$limit" = weekly ] && { echo "::notice::The plan's weekly usage is finished: the edit carries on through the API"; exit 0; }
    echo "::error::Claude did not finish the edit: $note"; exit 1
  fi
  minutes=$(events | jq -rs --argjson m "$minutes" 'map(select(.type=="result")) | last | $m + (.duration_ms // 0) / 60000')
  usd=$(events | jq -rs --argjson u "$usd" 'map(select(.type=="result")) | last | $u + (.total_cost_usd // 0)')
  [ -z "${CHECK:-}" ] && break
  if bash -c "$CHECK" > PROBLEMS.txt 2>&1; then cat PROBLEMS.txt; rm -f PROBLEMS.txt; break; fi
  cat PROBLEMS.txt
  [ "$round" = 2 ] && { finish "the finished edit did not pass its check" ""; echo "::error::The edit still fails its check"; exit 1; }
  prompt="Your edit was checked and PROBLEMS.txt lists what is wrong. Read BRIEF.md and PROBLEMS.txt, fix exactly those things, render those parts again and run the check yourself until it passes. Leave what is right alone."
  round=$((round + 1))
done
finish "$(jq -rn --arg m "$model" --arg p "$payer" --argjson t "$minutes" --argjson u "$usd" \
  '"Claude \($m) on \(if $p=="api" then "the API, $\($u * 100 | round / 100)" else "your plan" end), \($t | round) min"')" ""
