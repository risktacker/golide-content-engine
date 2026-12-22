from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.parse import quote
from urllib.error import HTTPError
from urllib.request import Request, urlopen


Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]

# Studio sits behind Cloudflare, whose Browser Integrity Check rejects the
# default "Python-urllib" user agent with 403 before the Worker ever runs.
USER_AGENT = "GOLIDE-Engine/2.0 (+https://studio.golidee.com)"


def _transport(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json", **headers}
    request = Request(url, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=30) as response:
            return int(response.status), response.read()
    except HTTPError as error:
        # Hand the status back to the caller so it can report a clear reason.
        return int(error.code), error.read() or b""


class StudioBridge:
    """Two-layer bridge: Sites access token plus repository-bound GitHub OIDC."""

    def __init__(
        self,
        base_url: str,
        *,
        audience: str = "golide-studio-engine",
        transport: Transport = _transport,
        token_provider: Callable[[], str] | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.audience = audience
        self.transport = transport
        self.token_provider = token_provider or self._actions_oidc_token

    def _actions_oidc_token(self) -> str:
        request_url = os.getenv("ACTIONS_ID_TOKEN_REQUEST_URL")
        request_token = os.getenv("ACTIONS_ID_TOKEN_REQUEST_TOKEN")
        if not request_url or not request_token:
            raise RuntimeError("GitHub Actions OIDC environment is unavailable")
        separator = "&" if "?" in request_url else "?"
        url = f"{request_url}{separator}audience={quote(self.audience)}"
        status, body = self.transport(
            "GET", url, {"Authorization": f"Bearer {request_token}"}, None
        )
        if status != 200:
            raise RuntimeError(f"GitHub OIDC token request failed with HTTP {status}")
        value = json.loads(body.decode("utf-8")).get("value")
        if not value:
            raise RuntimeError("GitHub OIDC token response was empty")
        return str(value)

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> tuple[int, bytes]:
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Authorization": f"Bearer {self.token_provider()}"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        return self.transport(method, f"{self.base_url}{path}", headers, body)

    def claim_next(self, now: datetime | None = None) -> dict[str, Any] | None:
        now = now or datetime.now(timezone.utc)
        status, body = self._request(
            "GET", f"/api/engine/next?now={quote(now.isoformat())}"
        )
        if status == 204:
            return None
        if status != 200:
            raise RuntimeError(f"Studio next-job request failed with HTTP {status}")
        payload = json.loads(body.decode("utf-8"))
        if not payload.get("jobId") or not isinstance(payload.get("spec"), dict):
            raise RuntimeError("Studio returned an invalid production job")
        payload["spec"]["_studio_job_id"] = payload["jobId"]
        return payload

    def link_slots(self) -> list[dict[str, Any]]:
        """Slots still waiting for the owner's link (owner 2026-11-22: the engine shows its pick on them)."""
        status, body = self._request("GET", "/api/engine/link-slots")
        if status != 200:
            raise RuntimeError(f"Studio link-slots request failed with HTTP {status}")
        return list(json.loads(body.decode("utf-8") or "{}").get("slots") or [])

    def suggest(self, job_id: str, pick: dict[str, Any]) -> bool:
        status, _ = self._request("POST", f"/api/engine/jobs/{quote(job_id, safe='')}/suggest", pick)
        return status == 200

    def transcript(self, video: str) -> str:
        """A video's spoken words read by the Studio's own Worker (owner 2026-11-22: free, no paid service)."""
        status, body = self._request("GET", f"/api/engine/transcript?v={quote(video, safe='')}")
        if status != 200:
            return ""
        data = json.loads(body.decode("utf-8") or "{}")
        print(json.dumps({"status": "studio_transcript", "ok": data.get("ok"), "route": data.get("route"),
                          "words": data.get("words"), "tried": data.get("tried"), "notes": data.get("notes")}))
        return str(data.get("text") or "") if data.get("ok") else ""

    def job_status(self, job_id: str) -> dict[str, Any] | None:
        """Studio's status for a job (2026-11-06): {"status": ..., "archived": bool}, None if unknown."""
        status, body = self._request("GET", f"/api/engine/jobs/{quote(job_id, safe='')}/status")
        if status == 404:
            return None
        if status != 200:
            raise RuntimeError(f"Studio job status request failed with HTTP {status}")
        return json.loads(body.decode("utf-8"))

    def automation_sections(self) -> dict[str, bool]:
        """The owner's per-section switches in Studio (2026-11-17): static, shorts, long, cover. A section Studio
        does not report is on (the master Start/Pause gate is checked by the workflow before the engine runs)."""
        status, body = self._request("GET", "/api/engine/automation/status")
        if status != 200:
            raise RuntimeError(f"Studio automation status failed with HTTP {status}")
        sections = json.loads(body.decode("utf-8")).get("sections") or {}
        return {key: bool(sections.get(key, True)) for key in ("shorts", "long")}

    def register(self, spec: dict[str, Any]) -> None:
        job_id = str(spec["id"])
        status, _ = self._request(
            "POST", "/api/engine/jobs/register", {"jobId": job_id, "spec": spec}
        )
        if status not in {200, 201}:
            raise RuntimeError(f"Studio job registration failed with HTTP {status}")

    def stickman_wishes(self, title: str, items: list[dict[str, str]]) -> None:
        """What a Stickman storyboard asked for that the library cannot draw yet (owner 2026-11-21)."""
        status, _ = self._request("POST", "/api/engine/stickman/wishes", {"title": title, "items": items})
        if status != 200:
            raise RuntimeError(f"Studio stickman wishes failed with HTTP {status}")

    def sync_analytics(self, payload: dict[str, Any]) -> None:
        status, _ = self._request("POST", "/api/engine/analytics", payload)
        if status != 200:
            raise RuntimeError(f"Studio analytics sync failed with HTTP {status}")

    def report(
        self,
        job_id: str,
        *,
        status: str,
        stage: str,
        actual_cost_usd: float = 0,
        openai_cost_usd: float = 0,
        anthropic_cost_usd: float = 0,
        models: list[dict[str, Any]] | None = None,
        elevenlabs_cost_usd: float = 0,
        elevenlabs_characters: int = 0,
        run_url: str | None = None,
        release_url: str | None = None,
        error: str | None = None,
        title: str | None = None,
        script: str | None = None,
        selected_topic: str | None = None,
        clear_voice: bool = False,
        made_with: dict[str, Any] | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "status": status,
            "stage": stage,
            "actualCostUsd": actual_cost_usd,
            "providerUsage": {
                "openAiCostUsd": openai_cost_usd,
                "anthropicCostUsd": anthropic_cost_usd,
                "models": models or [],
                "elevenLabsCostUsd": elevenlabs_cost_usd,
                "elevenLabsCharacters": elevenlabs_characters,
            },
        }
        if run_url:
            payload["runUrl"] = run_url
        if release_url:
            payload["releaseUrl"] = release_url
        if error:
            payload["error"] = error[:2000]
        if title:
            payload["title"] = title[:300]
        if script:
            payload["script"] = script[:20000]
        if selected_topic:
            payload["selectedTopic"] = selected_topic[:1000]
        if clear_voice:
            payload["clearVoice"] = True
        if made_with:
            payload["madeWith"] = made_with      # owner 2026-11-25: what the engine really used, shown on the card
        response_status, _ = self._request(
            "POST", f"/api/engine/jobs/{quote(job_id)}/status", payload
        )
        if response_status != 200:
            raise RuntimeError(f"Studio status update failed with HTTP {response_status}")

    def connection_expiry(self) -> list[dict[str, Any]]:
        status, body = self._request("GET", "/api/engine/connections/expiry")
        if status != 200:
            raise RuntimeError(f"Studio connection expiry request failed with HTTP {status}")
        return list(json.loads(body.decode("utf-8")).get("connections", []))

    def keyed_credentials(self) -> dict[str, str]:
        """Keys the owner saved on Studio's Connections page (TikTok, Whop forum, Telegram, ...), by env name."""
        status, body = self._request("GET", "/api/engine/keyed-credentials")
        if status != 200:
            raise RuntimeError(f"Studio keyed credential request failed with HTTP {status}")
        values = json.loads(body.decode("utf-8")).get("values") or {}
        return {str(k): str(v) for k, v in values.items() if str(v).strip()}

    def social_credentials(self, platform: str) -> dict[str, Any]:
        platform = platform.strip().lower()
        status, body = self._request(
            "GET", f"/api/engine/social-credentials?platform={quote(platform)}"
        )
        if status != 200:
            raise RuntimeError(
                f"Studio {platform} credential request failed with HTTP {status}"
            )
        payload = json.loads(body.decode("utf-8"))
        if str(payload.get("platform") or "").strip().lower() != platform:
            raise RuntimeError("Studio returned credentials for the wrong provider")
        return payload

    def x_access_token(self) -> str:
        status, body = self._request("GET", "/api/engine/x/access-token")
        if status != 200:
            raise RuntimeError(f"Studio X token request failed with HTTP {status}")
        payload = json.loads(body.decode("utf-8"))
        token = str(payload.get("access_token") or "").strip()
        if not token:
            raise RuntimeError("Studio returned an empty X access token")
        return token

    def create_content(self, payload: dict[str, Any]) -> dict[str, Any]:
        status, body = self._request("POST", "/api/engine/posts", payload)
        if status not in {200, 201}:
            raise RuntimeError(f"Studio content creation failed with HTTP {status}: {body.decode('utf-8', 'replace')[:300]}")
        return json.loads(body.decode("utf-8"))

    def content_exists(self, content_id: str) -> bool:
        status, body = self._request(
            "GET", f"/api/engine/posts/{quote(content_id)}"
        )
        if status != 200:
            raise RuntimeError(f"Studio content lookup failed with HTTP {status}")
        return bool(json.loads(body.decode("utf-8")).get("exists"))

    def static_month_count(self, month: str) -> int:
        status, body = self._request(
            "GET", f"/api/engine/static-count?month={quote(month)}"
        )
        if status != 200:
            raise RuntimeError(f"Studio static count failed with HTTP {status}")
        return int(json.loads(body.decode("utf-8")).get("count", 0))

    def recent_posts(self, days: int = 21) -> list[dict[str, Any]]:
        status, body = self._request("GET", f"/api/engine/recent-posts?days={int(days)}")
        if status != 200:
            raise RuntimeError(f"Studio recent posts failed with HTTP {status}")
        return list(json.loads(body.decode("utf-8")).get("posts", []))

    def register_media(self, records: list[dict[str, Any]]) -> None:
        status, _ = self._request(
            "POST", "/api/engine/media/register", {"records": records}
        )
        if status != 200:
            raise RuntimeError(f"Studio media registration failed with HTTP {status}")

    def claim_due_social(self, now: datetime | None = None) -> dict[str, Any] | None:
        now = now or datetime.now(timezone.utc)
        status, body = self._request(
            "GET", f"/api/engine/social/next?now={quote(now.isoformat())}"
        )
        if status == 204:
            return None
        if status != 200:
            raise RuntimeError(f"Studio social claim failed with HTTP {status}")
        return json.loads(body.decode("utf-8"))

    def report_social_variant(
        self,
        post_id: str,
        variant_id: str,
        *,
        status: str,
        remote_id: str | None = None,
        url: str | None = None,
        error: str | None = None,
    ) -> dict[str, Any]:
        response_status, body = self._request(
            "POST",
            f"/api/engine/social/{quote(post_id)}/variants/{quote(variant_id)}",
            {
                "status": status,
                "remote_id": remote_id,
                "url": url,
                "error": error,
            },
        )
        if response_status != 200:
            raise RuntimeError(
                f"Studio social result update failed with HTTP {response_status}"
            )
        return json.loads(body.decode("utf-8"))

    def mark_media_deleted(self, refs: list[str]) -> None:
        status, _ = self._request(
            "POST", "/api/engine/media/deleted", {"media_refs": refs}
        )
        if status != 200:
            raise RuntimeError(f"Studio media cleanup sync failed with HTTP {status}")
