from app.services import transcription


def test_preload_cuda_libs_is_safe_to_call_twice():
    first = transcription.preload_cuda_libs()
    second = transcription.preload_cuda_libs()

    assert isinstance(first, list)
    # The second call is a no-op and reports the same libraries.
    assert first == second


def test_preload_cuda_libs_does_not_restart_the_process(monkeypatch):
    calls = []
    monkeypatch.setattr(transcription.os, "execv", lambda *a: calls.append(a))

    transcription.preload_cuda_libs.cache_clear()
    transcription.preload_cuda_libs()

    assert calls == []
