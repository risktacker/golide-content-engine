# ScrubiMail: 20 s launch film

**Flagship:** check an address before you send (it catches `gmial.com` and offers the fix), then send from the same account and watch it get delivered.

**World:** a small online shop, "Fern & Clay" (invented). Its order emails bounce. Customer: Ama Mensah (the site's own example name).

**Brand (from the real site/app):** light app theme; brand greens #065f46 / #047857 / #10b981, app accent #2ed8a3, ink #0b1215; Epilogue headings, Inter UI, JetBrains Mono; 10px radius; real logo SVG; app labels copied from the app bundle (sidebar, "Email validation", "Include full breakdown", "Validate", "Compose Email", "Email queued for delivery.", statuses). Tone: plain, short.

## Story (beats from scenes.json)
| s | what happens |
|---|---|
| 0.0–2.1 | Pain, close: the shop's inbox. "Undelivered mail returned to sender" notices slam in one on another: throwaway address, dead domain, and the typo `gmial.com` (0.54, 1.07, 1.61). |
| 2.1–4.3 | Camera punches into the typo notice. Line: "Your order emails are bouncing." Cursor selects the address, copies it. |
| 3.8–4.29 | Camera travels, landing on the drums to ScrubiMail's Validate page. |
| 4.8–6.4 | Paste, tick "Include full breakdown", click Validate, "Checking…". |
| 7.0 | **Invalid · possible_typo**. Camera pushes to `suggestions: ["ama.mensah@gmail.com"]`. |
| 8.6–10.2 | Select "gmial", type "gmail", click Validate. |
| 10.7 | **Valid · mailbox_exists**. |
| 11.8–14.5 | Same account: sidebar "Send Email", paste address, type subject, Send. "Email queued for delivery." |
| 15.0–16.1 | History tab: queued, sending, **delivered**. |
| 16.1–17.1 | "Caught before you send." The three bounced addresses come back, each with its real verdict: possible_typo, disposable, no_dns_entries. |
| 17.1–20 | Logo, "Verify every address. Then send to it.", scrubimail.com, "Free plan · no card needed". Holds. |

**Read as the founder:** typo caught, throwaway and dead domains flagged, same account sends, delivery tracked, free plan. **As a stranger:** emails bounce; this checks the address, shows the fix, sends it, it arrives.

## Cards
- `list-stack-press`: bounce notices stacking with weight (pain).
- `crash-zoom-punch` (impact version): punch into the typo.
- `cursor-flyover`: one continuous camera led by a cursor across real controls.
- `logo-shrink-wordmark-lockup`: the closing lockup (mark first, then wordmark slides in).

## Honesty
No score or timing figures (2-digit numbers are not in facts). Verdict names, sub_status values and the suggestion field are from the API docs; the breakdown JSON is what the app prints when the box is ticked.
