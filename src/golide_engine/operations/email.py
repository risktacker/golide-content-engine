"""Owner email alerts.

Sends the "record needed" email when a video script is ready (or when a
recording was rejected for its length). Transport today is Gmail SMTP with an
app password, run from GitHub Actions. When Studio moves to Cloudflare this
can switch to Cloudflare's email sending without changing the message.

Required environment (GitHub secrets):
    GOLIDE_SMTP_USER          the Gmail address that sends
    GOLIDE_SMTP_APP_PASSWORD  a Gmail app password (not the account password)
    GOLIDE_NOTIFY_EMAIL       where alerts go (defaults to GOLIDE_SMTP_USER)

If these are missing the alert is skipped and logged; production never fails
because an email could not be sent.
"""

from __future__ import annotations

import html
import os
import smtplib
from email.message import EmailMessage

from golide_engine.orchestration.recording import RECORDING_WINDOWS

STUDIO_URL = os.getenv("GOLIDE_STUDIO_BASE_URL", "https://studio.golidee.com").rstrip("/")


def _clock(seconds: float) -> str:
    whole = int(round(seconds))
    return f"{whole // 60}:{whole % 60:02d}"


def _views(n) -> str:
    n = float(n or 0)
    return f"{n / 1e6:.1f}M" if n >= 1e6 else (f"{n / 1e3:.0f}K" if n >= 1e3 else f"{n:.0f}")


def source_lines(model: dict | None, our_title: str = "", alternatives: list | None = None) -> list[str]:
    """The video we modelled, in plain words, so the owner checks it before recording
    (owner direction 2026-10-22: "which video did we model it from, and how much numbers?")."""
    if not model or not model.get("title"):
        return ["MODELLED ON: nothing. No trending video was found for this script; do not record it."]
    secs = int(model.get("duration_seconds") or 0)
    out = [
        f"MODELLED ON: {model['title']}",
        f"Channel: {model.get('channel', '')} ({_views(model.get('subscribers'))} subscribers)"
        + (f", length {_clock(secs)}" if secs else ""),
        f"Numbers: {_views(model.get('views'))} views in {float(model.get('hours_old') or 0):.0f} hours, "
        f"{_views(model.get('views_per_hour'))} views an hour, {float(model.get('breakout') or 0):.0f}x its channel's normal",
        f"Watch: {model.get('url', '')}",
    ]
    if our_title:
        out.append(f"Our title: {our_title}")
    for alt in (alternatives or [])[:2]:
        out.append(f"Also trending: {alt.get('title', '')} ({_views(alt.get('views'))} views, "
                   f"{_views(alt.get('views_per_hour'))}/hour) {alt.get('url', '')}")
    return out


def spoken_pass_line(report: dict | None) -> str:
    """What happened to the spoken rewrite (owner direction 2026-10-25: no more guessing)."""
    if not report:
        return ""
    status = report.get("status", "")
    if status == "story":
        return "Script: written as a story, the way the videos that work tell theirs, in your voice guide."
    if status == "applied":
        return "Humanizer pass: applied. AI tells were taken out, matched to how you talk."
    if status == "approved":
        return "Humanizer pass: replaced by the rewrite approved for you."
    reason = str(report.get("reason", "")).strip()
    word = {"discarded": "discarded", "unmatched": "not used", "failed": "failed"}.get(status, status)
    return f"Humanizer pass: {word}, so this is the first draft" + (f" ({reason})" if reason else "") + "."


def build_record_needed(
    *,
    job_id: str,
    title: str,
    format_name: str,
    script: str,
    rejection: str = "",
    model: dict | None = None,
    alternatives: list | None = None,
    spoken_pass: dict | None = None,
) -> EmailMessage:
    low, high = RECORDING_WINDOWS.get(format_name, RECORDING_WINDOWS["short"])
    label = "Short" if format_name == "short" else "Long video"
    window = f"{_clock(low)} to {_clock(high)}"
    link = f"{STUDIO_URL}/#job-{job_id}"
    subject_prefix = "Re-record" if rejection else "Record today"
    message = EmailMessage()
    message["Subject"] = f"{subject_prefix}: [{label}] {title}"[:180]

    lines = [script.strip()]
    sources = source_lines(model, title, alternatives) if model is not None else []
    note = spoken_pass_line(spoken_pass)
    if note:
        sources = sources + [note]
    plain = (
        (f"Your last upload was rejected: {rejection}\n\n" if rejection else "")
        + ("\n".join(sources) + "\n\n" if sources else "")
        + f"{label} script ready. Record it in your own voice, {window}.\n\n"
        + "\n".join(lines)
        + f"\n\nUpload your recording: {link}\n"
    )
    message.set_content(plain)

    def _row(row: str) -> str:
        text = row.strip()
        if text.startswith("[") and text.endswith("]"):  # chapter heading, not read aloud
            return (f'<p style="margin:18px 0 6px;color:#9a6f12;font-size:12px;letter-spacing:2px;font-weight:600">'
                    f'{html.escape(text[1:-1])}</p>')
        return f'<p style="margin:0 0 10px;font-size:17px;line-height:1.55;color:#1b1d22">{html.escape(text)}</p>'

    script_html = "".join(_row(row) for row in script.strip().splitlines() if row.strip())
    if "\n[" in "\n" + script:
        script_html = ('<p style="margin:0 0 14px;color:#5f6470;font-size:14px">Gold headings are not read aloud. '
                       'Pause briefly at each one.</p>' + script_html)
    source_html = ""
    if sources:
        def _src(row: str) -> str:
            text = html.escape(row)
            if row.startswith(("Watch: ", "Also trending: ")) and "http" in row:
                url = row[row.index("http"):].split()[0]
                text = text.replace(html.escape(url), f'<a href="{html.escape(url)}" style="color:#9a6f12">{html.escape(url)}</a>')
            weight = "600" if row.startswith(("MODELLED ON", "Our title")) else "400"
            return f'<p style="margin:0 0 6px;font-size:14px;line-height:1.5;color:#1b1d22;font-weight:{weight}">{text}</p>'
        source_html = ('<div style="background:#f6f1e3;border-radius:10px;padding:14px 16px;margin:0 0 20px">'
                       + "".join(_src(r) for r in sources) + "</div>")
    rejected_html = (
        f'<p style="color:#b4413b;margin:0 0 16px">Your last upload was rejected: {html.escape(rejection)}</p>'
        if rejection else ""
    )
    message.add_alternative(
        _frame(f"""<div style="color:#1b1d22;font-family:inherit">
  <p style="color:#9a6f12;letter-spacing:2px;font-size:12px;margin:0 0 8px;font-weight:600">{label.upper()} &middot; RECORD {window}</p>
  <h2 style="margin:0 0 16px;font-weight:600;color:#1b1d22;font-size:22px;line-height:1.3">{html.escape(title)}</h2>
  {rejected_html}
  {source_html}
  <div style="border-left:3px solid #e9c46a;padding:2px 0 2px 18px;margin:0 0 24px">{script_html}</div>
  <a href="{link}" style="display:inline-block;background:#e9c46a;color:#1a1407;padding:13px 24px;border-radius:10px;font-weight:600;text-decoration:none">Upload recording</a>
</div>"""),
        subtype="html",
    )
    return message


def build_nothing_to_model(*, job_id: str, format_name: str, reason: str) -> EmailMessage:
    """No trending video cleared the bar, so no script today (no news fallback, 2026-10-22)."""
    label = "Short" if format_name == "short" else "Long video"
    message = EmailMessage()
    message["Subject"] = f"No {label.lower()} today: nothing trending to model"
    message.set_content(
        f"No script today for the {label.lower()} ({job_id}).\n\n{reason}.\n\n"
        "The engine only makes a video when it can model one that is taking numbers right now, "
        "so nothing was made and nothing was spent on a script. The next scheduled run tries again.\n"
    )
    message.add_alternative(_alert(f"No {label.lower()} today.", [f"{reason}.", "The engine only makes a video when it can model one that people are watching now. Nothing was made and nothing was spent on a script. The next scheduled run tries again."], "Open Studio", STUDIO_URL), subtype="html")
    return message


def send_nothing_to_model(**kwargs) -> bool:
    return _send(build_nothing_to_model(**kwargs))


def build_reconnect_reminder(*, platform: str, days_left: int, account: str = "") -> EmailMessage:
    name = {"linkedin": "LinkedIn"}.get(platform, platform.title())
    link = f"{STUDIO_URL}/#connections"
    when = "today" if days_left == 0 else ("tomorrow" if days_left == 1 else f"in {days_left} days")
    message = EmailMessage()
    if days_left < 0:
        message["Subject"] = f"Reconnect {name}: access has expired, posts are stopped"
        intro = (f"{name}{' (' + account + ')' if account else ''} access has expired, so {name} "
                 f"posts are not going out until you reconnect.\n\n")
    else:
        message["Subject"] = f"Reconnect {name}: access expires {when}"
        intro = (f"{name}{' (' + account + ')' if account else ''} only allows 60-day access, "
                 f"and it runs out {when}. After that, {name} posts stop until you reconnect.\n\n")
    message.set_content(
        intro +
        f"Takes 20 seconds: open Studio, Connections, Reconnect {name}, Allow.\n\n{link}\n"
    )
    message.add_alternative(_alert(f"Reconnect {name}.", [intro.strip(), f"It takes 20 seconds: open Connections, press Reconnect {name}, then Allow."], f"Reconnect {name}", link), subtype="html")
    return message


def build_rebuild_preview(*, title: str, preview_url: str, production_id: str) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = f"Preview ready: {title}"[:180]
    message.set_content(
        f"The rebuilt video for \"{title}\" is ready. Nothing has been published yet.\n\n"
        f"Watch it (link works for 48 hours):\n{preview_url}\n\n"
        "If it is good, tell Claude to publish it. It will go to YouTube as a new video and to "
        "Instagram and Facebook as Reels. Delete the old YouTube video yourself afterwards.\n\n"
        f"Job: {production_id}\n"
    )
    message.add_alternative(
        _frame(f"""<div style="color:#1b1d22;font-family:inherit">
  <p style="color:#9a6f12;letter-spacing:2px;font-size:12px;margin:0 0 8px;font-weight:600">PREVIEW &middot; NOT PUBLISHED YET</p>
  <h2 style="margin:0 0 16px;font-weight:600;color:#1b1d22;font-size:22px;line-height:1.3">{html.escape(title)}</h2>
  <p style="margin:0 0 24px;line-height:1.6;color:#1b1d22">Watch it with sound. If it is good, tell Claude to publish it to YouTube, Instagram and Facebook.</p>
  <a href="{html.escape(preview_url)}" style="display:inline-block;background:#e9c46a;color:#1a1407;padding:13px 24px;border-radius:10px;font-weight:600;text-decoration:none">Watch preview</a>
  <p style="color:#5f6470;font-size:12px;margin:24px 0 0">Link works for 48 hours. Job {html.escape(production_id)}</p>
</div>"""),
        subtype="html",
    )
    return message


def send_rebuild_preview(**kwargs) -> bool:
    return _send(build_rebuild_preview(**kwargs))


def build_video_ready(*, title: str, video_url: str, production_id: str) -> EmailMessage:
    """2026-11-04: a video the owner chose to post nowhere himself; here is the file."""
    message = EmailMessage()
    message["Subject"] = f"Your video is ready: {title}"[:180]
    message.set_content(
        f"\"{title}\" is built. You chose not to post it anywhere automatically, so nothing was published.\n\n"
        f"Download it (link works for 72 hours):\n{video_url}\n\nJob: {production_id}\n"
    )
    message.add_alternative(
        _frame(f"""<div style="color:#1b1d22;font-family:inherit">
  <p style="color:#9a6f12;letter-spacing:2px;font-size:12px;margin:0 0 8px;font-weight:600">VIDEO READY &middot; NOT POSTED</p>
  <h2 style="margin:0 0 16px;font-weight:600;color:#1b1d22;font-size:22px;line-height:1.3">{html.escape(title)}</h2>
  <p style="margin:0 0 24px;line-height:1.6;color:#1b1d22">You chose not to post it anywhere automatically. Download it and post it yourself.</p>
  <a href="{html.escape(video_url)}" style="display:inline-block;background:#e9c46a;color:#1a1407;padding:13px 24px;border-radius:10px;font-weight:600;text-decoration:none">Download the video</a>
  <p style="color:#5f6470;font-size:12px;margin:24px 0 0">Link works for 72 hours. Job {html.escape(production_id)}</p>
</div>"""),
        subtype="html",
    )
    return message


def send_video_ready(**kwargs) -> bool:
    return _send(build_video_ready(**kwargs))


def _alert(title: str, lines: list[str], label: str, link: str) -> str:
    """A short alert in the GOLIDE look: a line that says it, why, and the one button (owner 2026-12-28: none leaves as bare text)."""
    words = "".join(f'<p style="margin:0 0 16px">{html.escape(line)}</p>' for line in lines)
    return _frame(
        f'<h1 style="margin:0 0 12px;font-size:23px;line-height:1.3;letter-spacing:-.2px;font-weight:500;color:#16181d">{html.escape(title)}</h1>{words}'
        '<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:6px 0 0"><tr><td bgcolor="#e9c46a" style="background:#e9c46a;border-radius:10px">'
        f'<a href="{html.escape(link)}" style="display:inline-block;padding:14px 22px;font-size:15px;line-height:1;font-weight:600;color:#1a1407;text-decoration:none">{html.escape(label)}</a></td></tr></table>'
    )


def _frame(inner: str) -> str:
    """The GOLIDE email look, the same as Studio's (worker/mail.js brandShell): wordmark, white card, who writes, dark footer.
    Tables and bgcolor so every mail app keeps it."""
    font = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="color-scheme" content="light"><meta name="supported-color-schemes" content="light">'
        '<style>@media (max-width:620px){.gp{padding-left:22px!important;padding-right:22px!important}.go{padding:0!important}'
        '.gc{border-radius:0!important;border-left:0!important;border-right:0!important}}</style></head>'
        f'<body style="margin:0;padding:0;background:#f1f0ec;font-family:{font}" bgcolor="#f1f0ec">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#f1f0ec" style="background:#f1f0ec"><tr><td class="go" align="center" style="padding:32px 12px">'
        f'<table role="presentation" class="gc" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:600px;border-radius:16px;overflow:hidden;border:1px solid #e8e6df;font-family:{font}">'
        '<tr><td class="gp" bgcolor="#ffffff" style="background:#ffffff;padding:28px 40px 0"><a href="https://golidee.com" style="text-decoration:none">'
        '<img src="https://golidee.com/email/wordmark-dark.png" height="22" alt="GOLIDE" style="display:block;border:0;height:22px;width:auto;font-size:18px;font-weight:600;letter-spacing:4px;color:#16181d"></a></td></tr>'
        f'<tr><td class="gp" bgcolor="#ffffff" style="background:#ffffff;padding:30px 40px 38px;font-size:16px;line-height:1.6;color:#16181d">{inner}'
        '<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:30px 0 0"><tr>'
        '<td valign="top" width="44" style="padding-right:14px"><img src="https://golidee.com/brand/favicon.png" width="44" height="44" alt="" style="display:block;border:0;border-radius:11px"></td>'
        '<td valign="middle" style="font-size:14px;line-height:1.5;color:#5f6470"><strong style="font-size:15px;font-weight:600;color:#16181d">GOLIDE Studio</strong><br>'
        '<a href="https://studio.golidee.com" style="color:#8a6410;text-decoration:none">studio.golidee.com</a></td></tr></table></td></tr>'
        '<tr><td class="gp" bgcolor="#fbf6e9" style="background:#fbf6e9;border-top:1px solid #ece2c8;padding:20px 40px;font-size:12px;line-height:1.6;color:#6b6552">GOLIDE, Lusaka, Zambia</td></tr>'
        '</table></td></tr></table></body></html>'
    )


GOLIDE_FROM = "GOLIDE Studio <hello@golidee.com>"


def _send_resend(message: EmailMessage, key: str, to: str) -> bool:
    """Send from GOLIDE <hello@golidee.com> through Resend."""
    import json
    import urllib.request

    text = html_body = ""
    for part in message.walk():
        if part.get_content_type() == "text/plain" and not text:
            text = part.get_content()
        elif part.get_content_type() == "text/html" and not html_body:
            html_body = part.get_content()
    payload = {"from": GOLIDE_FROM, "to": [to], "subject": str(message["Subject"]), "text": text}
    files = []
    for part in message.iter_attachments():
        import base64
        files.append({"filename": part.get_filename() or "file",
                      "content": base64.b64encode(part.get_content()).decode("ascii")})
    if files:
        payload["attachments"] = files
    if html_body:
        payload["html"] = html_body
    request = urllib.request.Request(
        "https://api.resend.com/emails", data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return 200 <= response.status < 300
    except Exception as exc:  # an email must never break production
        print(f'{{"status": "email_failed", "via": "resend", "error": {str(exc)!r}}}')
        return False


def _send(message: EmailMessage) -> bool:
    resend_key = os.getenv("RESEND_API_KEY", "").strip()
    notify = os.getenv("GOLIDE_NOTIFY_EMAIL", "").strip() or os.getenv("GOLIDE_SMTP_USER", "").strip()
    if resend_key and notify:
        if _send_resend(message, resend_key, notify):
            return True
    user = os.getenv("GOLIDE_SMTP_USER", "").strip()
    password = os.getenv("GOLIDE_SMTP_APP_PASSWORD", "").strip()
    to = os.getenv("GOLIDE_NOTIFY_EMAIL", "").strip() or user
    if not user or not password or not to:
        print('{"status": "email_skipped", "reason": "SMTP secrets are not configured"}')
        return False
    message["From"] = f"GOLIDE Studio <{user}>"
    message["To"] = to
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as smtp:
            smtp.login(user, password)
            smtp.send_message(message)
    except Exception as exc:  # an email must never break production
        print(f'{{"status": "email_failed", "error": {str(exc)!r}}}')
        return False
    return True


def send_record_needed(**kwargs) -> bool:
    return _send(build_record_needed(**kwargs))


def send_reconnect_reminder(**kwargs) -> bool:
    return _send(build_reconnect_reminder(**kwargs))
