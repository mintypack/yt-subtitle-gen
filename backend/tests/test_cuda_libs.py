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


def test_preload_cuda_libs_leaves_nvblas_alone():
    # NVBLAS intercepts CPU BLAS calls and routes them to the GPU. Loading it
    # globally makes numpy and torch fail with cublasXtSgemm errors.
    names = [path.rsplit("/", 1)[-1] for path in transcription.preload_cuda_libs()]

    assert not any(name.startswith("libnvblas") for name in names)


def test_preload_cuda_libs_loads_cublas_and_cudnn():
    names = [path.rsplit("/", 1)[-1] for path in transcription.preload_cuda_libs()]

    assert any(name.startswith("libcublas.") for name in names)
    assert any(name.startswith("libcudnn.") for name in names)
