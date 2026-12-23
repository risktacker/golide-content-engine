"""One edit of a CUSTOMER's clip, run on Claude's Agent SDK with our API key (owner 2026-12-23, GoClip as a service).

Anthropic does not let a paid product run on a personal Claude plan, so this file refuses to start with a plan token.
The owner's own clips never come here: they stay on his plan (tools/claude_edit.sh).
usage (in the editor's folder): goclip_agent.py <edit|fix> <note file>
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

EDIT = ("Read BRIEF.md and make the edit it describes, start to finish. If PLAN.md, src/ or out/ already hold work from an "
        "earlier start, carry on from it instead of doing it again.")
FIX = ("Read FIX.md and BRIEF.md. This folder holds a finished edit. Make exactly the changes FIX.md asks for, leave "
       "everything else as it is, and render the whole clip again.")


def money(usd: float | None) -> str:
    return f"${round(float(usd or 0), 2):g}"


async def edit(mode: str) -> tuple[bool, str]:
    from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query
    options = ClaudeAgentOptions(
        cwd=os.getcwd(),
        model=os.getenv("GOCLIP_MODEL", "sonnet"),
        permission_mode="acceptEdits",
        allowed_tools=["Bash", "Read", "Write", "Edit", "Glob", "Grep", "WebSearch", "WebFetch", "Skill", "Agent"],
        setting_sources=["project"],                                  # the repos' own skills, nothing else
        max_budget_usd=float(os.getenv("GOCLIP_EDIT_MAX_USD", "3")),  # one edit can never cost more than this
        env={"BASH_DEFAULT_TIMEOUT_MS": "1200000", "BASH_MAX_TIMEOUT_MS": "2400000"},
    )
    last = None
    async for message in query(prompt=FIX if mode == "fix" else EDIT, options=options):
        if isinstance(message, ResultMessage):
            last = message
    if last is None:
        return False, "the editor stopped early"
    if last.is_error or last.subtype != "success":
        why = "it reached its budget" if "budget" in last.subtype else " ".join((last.result or last.subtype).split())[:200]
        return False, f"{why} (the API, {money(last.total_cost_usd)})"
    return True, f"Claude on the API, {money(last.total_cost_usd)}, {round(last.duration_ms / 60000)} min"


def main() -> None:
    mode, note = sys.argv[1], Path(sys.argv[2])
    if os.getenv("CLAUDE_CODE_OAUTH_TOKEN") or not os.getenv("ANTHROPIC_API_KEY"):
        note.write_text("the editor has no API key", encoding="utf-8")
        raise SystemExit("a customer's edit runs on ANTHROPIC_API_KEY only, never on a Claude plan")
    try:
        ok, said = asyncio.run(asyncio.wait_for(edit(mode), timeout=float(os.getenv("EDIT_SECONDS", "7800"))))
    except asyncio.TimeoutError:
        ok, said = False, "the editor ran out of time"
    note.write_text(said, encoding="utf-8")
    print(said, flush=True)
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
