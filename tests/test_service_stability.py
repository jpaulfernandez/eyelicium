from __future__ import annotations

import importlib
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import numpy as np
import pytest

# isort: off
# Runtime settings must load before channel_v4 imports LightGBM.
from thumbnail_signal.service import runtime as service_runtime
from thumbnail_signal.features import structural
from thumbnail_signal.service import channel_v4
# isort: on


def test_service_runtime_forces_native_ml_to_one_thread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for variable in service_runtime.ML_THREAD_LIMITS:
        monkeypatch.setenv(variable, "8")

    importlib.reload(service_runtime)

    assert all(
        os.environ[variable] == "1" for variable in service_runtime.ML_THREAD_LIMITS
    )


def test_profile_cache_key_unifies_handle_aliases() -> None:
    assert channel_v4._profile_cache_key("JessicaLeeSeul") == "@jessicaleeseul"
    assert channel_v4._profile_cache_key("@JessicaLeeSeul") == "@jessicaleeseul"


def test_concurrent_profile_misses_share_one_build(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started = threading.Event()
    release = threading.Event()
    calls: list[str] = []
    profile: dict[str, Any] = {"version": "test"}

    def fake_build(
        identifier: str,
        *,
        rubric_engine: object | None = None,
    ) -> dict[str, Any]:
        del rubric_engine
        calls.append(identifier)
        started.set()
        assert release.wait(timeout=2)
        return profile

    monkeypatch.setattr(channel_v4, "_build_channel_profile", fake_build)
    with channel_v4._cache_lock:
        channel_v4._cache.clear()
        channel_v4._scan_locks.clear()

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(channel_v4.analyse_channel_v4, "JessicaLeeSeul")
            assert started.wait(timeout=2)
            second = pool.submit(channel_v4.analyse_channel_v4, "@JessicaLeeSeul")
            release.set()

            assert first.result(timeout=2) is profile
            assert second.result(timeout=2) is profile
        assert calls == ["JessicaLeeSeul"]
    finally:
        with channel_v4._cache_lock:
            channel_v4._cache.clear()
            channel_v4._scan_locks.clear()


@pytest.mark.skipif(
    not structural.detectors_available(),
    reason="Frozen OpenCV detector artifacts are unavailable.",
)
def test_concurrent_face_measurements_do_not_share_forward_buffers() -> None:
    image = np.zeros(
        (structural.WORK_HEIGHT, structural.WORK_WIDTH, 3),
        dtype=np.uint8,
    )

    def measure(_index: int) -> dict[str, float]:
        return structural._face_features(image)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(measure, range(64)))

    assert len(results) == 64
    assert all(result["face_count"] == 0.0 for result in results)
