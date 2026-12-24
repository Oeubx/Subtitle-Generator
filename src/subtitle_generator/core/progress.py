"""Pure-Python stage progress payloads, smoothed ETA estimator, and time formatters."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class ProgressUpdate:
    """Structured progress update emitted by offline transcription & translation workers."""

    stage: str  # "downloading" | "loading" | "decoding" | "transcribing" | "translating" | "saving" | "done"
    fraction: float | None  # None = indeterminate moving pulse; 0.0..1.0 = determinate
    message: str
    processed: float = 0.0  # seconds of media (or cues) completed in current stage
    total: float = 0.0  # total seconds of media (or cues) in current stage
    cues_count: int = 0


@dataclass(frozen=True)
class ModelDownloadUpdate:
    """Structured byte-level progress payload for offline model downloads."""

    model_name: str
    downloaded_mb: float
    total_mb: float
    fraction: float | None  # None = connecting/indeterminate pulse; 0.0..1.0 = streaming
    message: str


@dataclass(frozen=True)
class EtaSnapshot:
    """Computed live timing metrics for UI display."""

    fraction: float
    elapsed_sec: float
    remaining_sec: float | None
    speed_x: float | None
    eta_clock: str


def format_duration_short(seconds: float) -> str:
    """Format seconds into compact human-readable text: '18s', '3m 12s', '1h 05m'."""
    total_s = max(0, int(round(seconds)))
    hours, rem = divmod(total_s, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}h {minutes:02d}m"
    if minutes > 0:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"


def format_media_clock(seconds: float) -> str:
    """Format media position as HH:MM:SS."""
    total_s = max(0, int(seconds))
    hours, rem = divmod(total_s, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def format_finish_clock(remaining_sec: float, *, now: datetime | None = None) -> str:
    """Return approximate local wall-clock completion time (e.g. '~10:54 PM')."""
    base = now or datetime.now()
    finish = base + timedelta(seconds=max(0.0, remaining_sec))
    hour = finish.hour % 12 or 12
    ampm = "AM" if finish.hour < 12 else "PM"
    return f"~{hour}:{finish.minute:02d} {ampm}"


class EtaEstimator:
    """Exponential moving average ETA estimator for smooth, realistic remaining-time predictions."""

    def __init__(self, *, alpha: float = 0.25, clock_fn=None) -> None:
        self._alpha = alpha
        self._clock = clock_fn or time.monotonic
        self._start_time: float = self._clock()
        self._stage_start: float = self._start_time
        self._last_time: float | None = None
        self._last_completed: float = 0.0
        self._ema_rate: float | None = None  # units (media seconds or cues) per wall second

    def reset_stage(self) -> None:
        """Reset rate tracking when entering a new timed stage (e.g. decoding -> transcribing)."""
        now = self._clock()
        self._stage_start = now
        self._last_time = None
        self._last_completed = 0.0
        self._ema_rate = None

    @property
    def elapsed_total(self) -> float:
        return max(0.0, self._clock() - self._start_time)

    def update(self, completed: float, total: float, *, now_dt: datetime | None = None) -> EtaSnapshot:
        """Update with latest completed/total units and return smoothed ETA snapshot."""
        now = self._clock()
        elapsed_total = max(0.0, now - self._start_time)
        elapsed_stage = max(0.001, now - self._stage_start)

        if total <= 0:
            return EtaSnapshot(
                fraction=0.0,
                elapsed_sec=elapsed_total,
                remaining_sec=None,
                speed_x=None,
                eta_clock="",
            )

        clamped = max(0.0, min(completed, total))
        fraction = clamped / total

        if self._last_time is not None and clamped > self._last_completed:
            dt = now - self._last_time
            if dt >= 0.05:
                inst_rate = (clamped - self._last_completed) / dt
                if self._ema_rate is None:
                    self._ema_rate = inst_rate
                else:
                    self._ema_rate = self._alpha * inst_rate + (1.0 - self._alpha) * self._ema_rate
                self._last_time = now
                self._last_completed = clamped
        elif clamped > 0:
            self._ema_rate = clamped / elapsed_stage
            self._last_time = now
            self._last_completed = clamped

        rate = self._ema_rate or (clamped / elapsed_stage if clamped > 0 else None)
        if rate is not None and rate > 1e-6:
            remaining = max(0.0, (total - clamped) / rate)
            eta_clock = format_finish_clock(remaining, now=now_dt)
        else:
            remaining = None
            eta_clock = ""

        return EtaSnapshot(
            fraction=fraction,
            elapsed_sec=elapsed_total,
            remaining_sec=remaining,
            speed_x=rate,
            eta_clock=eta_clock,
        )
