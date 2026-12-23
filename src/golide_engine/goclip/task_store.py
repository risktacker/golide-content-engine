"""The storage a GoClip customer's job sees inside our container (owner 2026-12-23).

The container never holds the storage keys. Each file goes through Studio with the job's own token, which opens that
job's files and nothing else, and stops working when the job ends."""
from __future__ import annotations

import os
import subprocess
from urllib.parse import quote


class TaskStore:
    def __init__(self) -> None:
        self.base = os.getenv("GOLIDE_STUDIO_BASE_URL", "https://studio.golidee.com").rstrip("/")
        self.token = os.environ["GOCLIP_TASK_TOKEN"].strip()

    def _presign(self, _method: str, key: str, _expires_seconds: int = 0, **_more) -> str:
        return f"{self.base}/api/runner/file?key={quote(key, safe='')}&t={self.token}"

    def delete(self, ref: str) -> None:
        key = ref.removeprefix("r2://")
        subprocess.run(["curl", "-sSf", "-X", "DELETE", self._presign("DELETE", key)], check=True, capture_output=True)
