"""Tests for RobotIR SimClock — Version 5."""
from __future__ import annotations
import time
import pytest
from robotir.runtime.clock import SimClock

class TestSimClock:
    def test_initial_sim_time_near_zero(self) -> None:
        c = SimClock()
        assert c.current_sim_time >= 0

    def test_pause_stops_time(self) -> None:
        c = SimClock()
        c.pause()
        t1 = c.current_sim_time
        time.sleep(0.05)
        t2 = c.current_sim_time
        assert abs(t1 - t2) < 0.01

    def test_resume_resumes_time(self) -> None:
        c = SimClock()
        c.pause()
        c.resume()
        time.sleep(0.05)
        assert c.current_sim_time > 0

    def test_reset_zeros_time(self) -> None:
        c = SimClock()
        time.sleep(0.05)
        c.reset()
        assert c.current_sim_time < 0.01

    def test_speed_2x(self) -> None:
        c = SimClock(speed=2.0)
        time.sleep(0.1)
        # Should be roughly 0.2s of sim time
        assert c.current_sim_time >= 0.15

    def test_speed_half(self) -> None:
        c = SimClock(speed=0.5)
        time.sleep(0.1)
        assert c.current_sim_time <= 0.08

    def test_set_speed_valid(self) -> None:
        c = SimClock()
        c.set_speed(2.0)
        assert c.speed == 2.0

    def test_set_speed_invalid_raises(self) -> None:
        c = SimClock()
        with pytest.raises(ValueError):
            c.set_speed(3.0)

    def test_advance(self) -> None:
        c = SimClock()
        c.pause()
        c.advance(5.0)
        assert c.current_sim_time >= 5.0

    def test_paused_flag(self) -> None:
        c = SimClock()
        assert not c.paused
        c.pause()
        assert c.paused
        c.resume()
        assert not c.paused
