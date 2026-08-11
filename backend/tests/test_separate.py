import pytest

torch = pytest.importorskip("torch")

from app.services import separate  # noqa: E402


class FakeModel:
    audio_channels = 2
    samplerate = 44100
    sources = ["drums", "bass", "other", "vocals"]

    def cpu(self):
        return self

    def eval(self):
        return self


@pytest.fixture
def fake_demucs(monkeypatch):
    """Replace demucs so the test runs without a model download or a GPU."""
    import demucs.apply
    import demucs.audio
    import demucs.pretrained
    import demucs.separate

    monkeypatch.setattr(demucs.pretrained, "get_model", lambda name: FakeModel())
    monkeypatch.setattr(demucs.separate, "load_track", lambda path, ch, sr: torch.rand(2, 1000))
    # isolate_vocals calls this inside torch.inference_mode(), so whatever it
    # returns is an inference tensor, exactly like the real apply_model.
    monkeypatch.setattr(demucs.apply, "apply_model", lambda *a, **kw: torch.rand(1, 4, 2, 1000))

    written = {}
    monkeypatch.setattr(
        demucs.audio,
        "save_audio",
        lambda tensor, path, samplerate: written.update(path=path, shape=tuple(tensor.shape)),
    )
    return written


def test_isolate_vocals_writes_the_vocal_stem(tmp_path, fake_demucs):
    out_path = tmp_path / "out.wav"

    result = separate.isolate_vocals(tmp_path / "in.wav", device="cpu", out_path=out_path)

    assert result == out_path
    assert fake_demucs["path"] == out_path
    assert fake_demucs["shape"] == (2, 1000)


def test_isolate_vocals_makes_a_temp_file_when_no_path_is_given(tmp_path, fake_demucs):
    result = separate.isolate_vocals(tmp_path / "in.wav", device="cpu")

    assert result.name.endswith(".vocals.wav")
    result.unlink(missing_ok=True)
