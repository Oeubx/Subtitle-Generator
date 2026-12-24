"""Persistent application settings, folder references, and recent subtitle history."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def get_app_data_dir() -> Path:
    """Return the platform-appropriate local application data directory."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "SubtitleGenerator"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "SubtitleGenerator"
    xdg = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(xdg) / "SubtitleGenerator"


@dataclass
class RecentSubtitleEntry:
    """Metadata for a previously generated or opened subtitle file."""

    path: str
    mode: str = "movie"  # "movie" (.srt) | "editor" (.ass)
    language: str = "English"
    cue_count: int = 0
    video_path: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        if not self.updated_at:
            self.updated_at = datetime.now(timezone.utc).isoformat()

    @property
    def filename(self) -> str:
        return Path(self.path).name

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RecentSubtitleEntry:
        return cls(
            path=str(data.get("path", "")),
            mode=str(data.get("mode", "movie")),
            language=str(data.get("language", "English")),
            cue_count=int(data.get("cue_count", 0)),
            video_path=str(data.get("video_path", "")),
            updated_at=str(data.get("updated_at", "")),
        )


@dataclass
class AppSettings:
    """User preferences persisted locally as JSON."""

    video_source_dir: str = ""
    srt_output_dir: str = ""
    save_next_to_video: bool = True
    theme: str = "light"  # "light" | "dark"
    default_subtitle_mode: str = "movie"  # "movie" | "editor"
    default_save_mode: str = "single"  # "single" | "multiple"
    default_quality: str = "balanced"  # "fast" | "balanced" | "best" | "ultra" | "max"
    default_cpu_usage: str = "medium"  # "low" | "medium" | "high"
    live_transcript_enabled: bool = True
    glossary_terms: list[str] = field(default_factory=list)
    replacement_rules: list[dict[str, Any]] = field(default_factory=list)
    custom_fonts: list[str] = field(default_factory=list)
    saved_style_presets: dict[str, dict[str, Any]] = field(default_factory=dict)
    recent_subtitles: list[RecentSubtitleEntry] = field(default_factory=list)
    first_run_completed: bool = False
    initial_model: str = ""
    initial_model_setup_completed: bool = False

    def is_folders_configured(self) -> bool:
        """Return True when the user has configured at least one working folder or completed setup."""
        return self.first_run_completed or bool(self.video_source_dir or self.srt_output_dir)

    def add_recent(
        self,
        path: Path | str,
        *,
        mode: str = "movie",
        language: str = "English",
        cue_count: int = 0,
        video_path: Path | str | None = None,
        max_items: int = 100,
    ) -> RecentSubtitleEntry:
        """Insert or move a subtitle file to the top of the recent history."""
        norm_path = str(Path(path).resolve())
        norm_video = str(Path(video_path).resolve()) if video_path else ""
        entry = RecentSubtitleEntry(
            path=norm_path,
            mode=mode,
            language=language,
            cue_count=cue_count,
            video_path=norm_video,
            updated_at=datetime.now(timezone.utc).isoformat(),
        )
        self.recent_subtitles = [
            item for item in self.recent_subtitles if _norm_cmp(item.path) != _norm_cmp(norm_path)
        ]
        self.recent_subtitles.insert(0, entry)
        if len(self.recent_subtitles) > max_items:
            self.recent_subtitles = self.recent_subtitles[:max_items]
        return entry

    def remove_recent(self, path: Path | str) -> bool:
        """Remove a subtitle entry from the recent history by path."""
        target = _norm_cmp(str(Path(path).resolve()))
        before = len(self.recent_subtitles)
        self.recent_subtitles = [
            item for item in self.recent_subtitles if _norm_cmp(item.path) != target
        ]
        return len(self.recent_subtitles) != before

    def get_latest_recents(self, limit: int = 3) -> list[RecentSubtitleEntry]:
        """Return up to the latest N recent subtitle entries (default 3 for Home view)."""
        return self.recent_subtitles[: max(0, limit)]

    def to_dict(self) -> dict[str, Any]:
        return {
            "video_source_dir": self.video_source_dir,
            "srt_output_dir": self.srt_output_dir,
            "save_next_to_video": self.save_next_to_video,
            "theme": self.theme,
            "default_subtitle_mode": self.default_subtitle_mode,
            "default_save_mode": self.default_save_mode,
            "default_quality": self.default_quality,
            "default_cpu_usage": self.default_cpu_usage,
            "live_transcript_enabled": self.live_transcript_enabled,
            "glossary_terms": list(self.glossary_terms),
            "replacement_rules": [dict(r) for r in self.replacement_rules],
            "custom_fonts": list(self.custom_fonts),
            "saved_style_presets": dict(self.saved_style_presets),
            "recent_subtitles": [entry.to_dict() for entry in self.recent_subtitles],
            "first_run_completed": self.first_run_completed,
            "initial_model": self.initial_model,
            "initial_model_setup_completed": self.initial_model_setup_completed,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppSettings:
        theme = str(data.get("theme", "light"))
        if theme not in ("light", "dark"):
            theme = "light"
        mode = str(data.get("default_subtitle_mode", "movie"))
        if mode not in ("movie", "editor"):
            mode = "movie"
        save_mode = str(data.get("default_save_mode", "single"))
        if save_mode not in ("single", "multiple"):
            save_mode = "single"
        quality = str(data.get("default_quality", "balanced"))
        if quality not in ("tiny", "base", "fast", "balanced", "best", "ultra", "max"):
            quality = "balanced"
        cpu_usage = str(data.get("default_cpu_usage", "medium")).strip().lower()
        if cpu_usage not in ("low", "medium", "high"):
            cpu_usage = "medium"
        live_enabled = bool(data.get("live_transcript_enabled", True))

        recents_raw = data.get("recent_subtitles", [])
        recents = [
            RecentSubtitleEntry.from_dict(item)
            for item in recents_raw
            if isinstance(item, dict) and item.get("path")
        ]
        return cls(
            video_source_dir=str(data.get("video_source_dir", "")),
            srt_output_dir=str(data.get("srt_output_dir", "")),
            save_next_to_video=bool(data.get("save_next_to_video", True)),
            theme=theme,
            default_subtitle_mode=mode,
            default_save_mode=save_mode,
            default_quality=quality,
            default_cpu_usage=cpu_usage,
            live_transcript_enabled=live_enabled,
            glossary_terms=[str(t).strip() for t in data.get("glossary_terms", []) if str(t).strip()],
            replacement_rules=[
                dict(r)
                for r in data.get("replacement_rules", [])
                if isinstance(r, dict) and str(r.get("find", "")).strip()
            ],
            custom_fonts=[str(p) for p in data.get("custom_fonts", []) if p],
            saved_style_presets=dict(data.get("saved_style_presets", {})),
            recent_subtitles=recents,
            first_run_completed=bool(data.get("first_run_completed", False)),
            initial_model=str(data.get("initial_model", "")).strip().lower(),
            initial_model_setup_completed=bool(data.get("initial_model_setup_completed", False)),
        )


def _norm_cmp(path_str: str) -> str:
    return os.path.normcase(os.path.normpath(path_str))


class SettingsStore:
    """Loads and saves AppSettings to a local JSON file."""

    def __init__(self, config_path: Path | None = None) -> None:
        self.config_path = config_path or (get_app_data_dir() / "settings.json")

    def load(self) -> AppSettings:
        if not self.config_path.exists():
            return AppSettings()
        try:
            raw = self.config_path.read_text(encoding="utf-8")
            data = json.loads(raw)
            if isinstance(data, dict):
                return AppSettings.from_dict(data)
        except (OSError, json.JSONDecodeError, ValueError):
            pass
        return AppSettings()

    def save(self, settings: AppSettings) -> Path:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(settings.to_dict(), indent=2, ensure_ascii=False)
        self.config_path.write_text(payload, encoding="utf-8")
        return self.config_path
