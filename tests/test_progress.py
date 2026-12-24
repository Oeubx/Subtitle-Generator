"""Unit tests for EtaEstimator and progress duration/clock formatters."""

from __future__ import annotations

from datetime import datetime

from subtitle_generator.core.progress import (
    EtaEstimator,
    format_duration_short,
    format_finish_clock,
    format_media_clock,
)


def test_duration_and_clock_formatters() -> None:
    assert format_duration_short(0) == "0s"
    assert format_duration_short(45) == "45s"
    assert format_duration_short(195) == "3m 15s"
    assert format_duration_short(3_900) == "1h 05m"

    assert format_media_clock(0) == "00:00:00"
    assert format_media_clock(3_723) == "01:02:03"

    base = datetime(2026, 12, 20, 22, 50, 0)
    assert format_finish_clock(300, now=base) == "~10:55 PM"


def test_eta_estimator_smooths_remaining_time() -> None:
    now = [100.0]
    est = EtaEstimator(clock_fn=lambda: now[0])

    # Before any progress
    s0 = est.update(0.0, 100.0)
    assert s0.fraction == 0.0
    assert s0.remaining_sec is None

    # After 5s wall time, 25s media processed -> 5x speed -> 15s remaining
    now[0] = 105.0
    s1 = est.update(25.0, 100.0, now_dt=datetime(2026, 12, 20, 22, 0, 0))
    assert abs(s1.fraction - 0.25) < 1e-6
    assert s1.speed_x is not None and abs(s1.speed_x - 5.0) < 0.01
    assert s1.remaining_sec is not None and abs(s1.remaining_sec - 15.0) < 0.5
    assert s1.eta_clock == "~10:00 PM"

    # Stage reset clears previous stage rate
    est.reset_stage()
    now[0] = 106.0
    s2 = est.update(10.0, 20.0)
    assert s2.speed_x is not None and abs(s2.speed_x - 10.0) < 0.1
