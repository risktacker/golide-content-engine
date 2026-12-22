#!/usr/bin/env bash
# One run of the video editor (Claude Code) in the current folder. Owner 2026-12-22: "use claude plan then fall back on
# api if weekly usage is done". The caller gives ONE credential in the environment, so a run never sees the other one.
# usage: claude_edit.sh <model> <plan|api> <log.jsonl>      writes note= and limit= to $GITHUB_OUTPUT
# limit=weekly: the plan's weekly usage is finished (the only thing that may start the API run). The 5-hour limit, a
# timeout or a broken edit is not: those stop the job.
set -uo pipefail
model="$1"; payer="$2"; log="$3"; out="${GITHUB_OUTPUT:-/dev/stdout}"
timeout "${EDIT_SECONDS:-7800}" claude -p "Read BRIEF.md and make the edit it describes, start to finish. If PLAN.md, src/ or out/ already hold work from an earlier start, carry on from it instead of doing it again." \
  --model "$model" --output-format stream-json --verbose --permission-mode acceptEdits \
  --allowedTools "Bash,Read,Write,Edit,Glob,Grep,WebSearch,WebFetch,Skill,Agent" > "$log"
code=$?
events() { jq -cR 'fromjson? // empty' "$log"; }        # a line cut off by the timeout never breaks the reading
events | jq -c 'select(.type=="result") | {is_error, num_turns, duration_ms, total_cost_usd, usage, result: (.result // "" | .[0:1500])}' | tail -1
events | jq -c 'select(.type=="rate_limit_event")' | tail -2
ok=$(events | jq -rs 'map(select(.type=="result")) | last | if . == null then false else (.is_error | not) end')
limit=""
if [ "$ok" != true ] && [ "$payer" = plan ]; then
  limit=$(events | jq -rs '
    (map(select(.type=="rate_limit_event") | .rate_limit_info // {} | select(.status=="rejected")) | last | .rateLimitType // "") as $kind
    | (map(select(.type=="result")) | last | .result // "") as $said
    | if ($kind | startswith("seven_day")) or ($kind == "" and ($said | test("weekly limit"; "i"))) then "weekly" else "" end')
fi
note=$(events | jq -rs --arg m "$model" --arg p "$payer" 'map(select(.type=="result")) | last
  | if . == null then "the editor ran out of time" elif .is_error then (.result // "stopped early")
    else "Claude \($m) on \(if $p=="api" then "the API, $\(.total_cost_usd // 0 | .*100 | round / 100)" else "your plan" end), \((.duration_ms/60000)|round) min" end
  | gsub("[\\r\\n]+";" ") | .[0:280]')
{ echo "note=$note"; echo "limit=$limit"; } >> "$out"
[ "$limit" = weekly ] && { echo "::notice::The plan's weekly usage is finished: the edit carries on through the API"; exit 0; }
if [ "$code" != 0 ] || [ "$ok" != true ]; then
  echo "::error::Claude did not finish the edit: $note"; exit 1
fi
