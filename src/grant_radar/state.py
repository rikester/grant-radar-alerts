from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class StateStore:
    """Tracks already-alerted opportunity IDs in work/state.json for daily deduplication."""

    def __init__(self, state_path: Path) -> None:
        self.state_path = state_path
        self._data: dict[str, Any] = {
            "version": 1,
            "updated_at": None,
            "seen_opportunities": {},
        }
        self._load()

    def _load(self) -> None:
        if not self.state_path.is_file():
            return
        try:
            with self.state_path.open("r", encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict) and isinstance(loaded.get("seen_opportunities"), dict):
                self._data = loaded
        except (OSError, json.JSONDecodeError):
            # Start fresh if state file is unreadable
            pass

    def is_seen(self, opportunity_id: str, niche_id: str) -> bool:
        entry = self._data["seen_opportunities"].get(opportunity_id)
        if not isinstance(entry, dict):
            return False
        niches = entry.get("niches", [])
        return niche_id in niches

    def mark_seen(
        self,
        opportunity_id: str,
        niche_id: str,
        *,
        title: str,
        source: str,
        fit_score: int,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        seen = self._data["seen_opportunities"]
        if opportunity_id not in seen or not isinstance(seen[opportunity_id], dict):
            seen[opportunity_id] = {
                "first_seen": now,
                "last_seen": now,
                "source": source,
                "title": title,
                "niches": [niche_id],
                "scores": {niche_id: fit_score},
            }
        else:
            entry = seen[opportunity_id]
            entry["last_seen"] = now
            niches = entry.setdefault("niches", [])
            if niche_id not in niches:
                niches.append(niche_id)
            scores = entry.setdefault("scores", {})
            scores[niche_id] = fit_score

    def total_tracked(self) -> int:
        return len(self._data["seen_opportunities"])

    def save(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self._data["updated_at"] = datetime.now(timezone.utc).isoformat()
        tmp_path = self.state_path.with_suffix(".json.tmp")
        with tmp_path.open("w", encoding="utf-8") as fh:
            json.dump(self._data, fh, indent=2, sort_keys=True)
        tmp_path.replace(self.state_path)
