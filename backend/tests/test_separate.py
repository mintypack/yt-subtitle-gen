import subprocess

import pytest

torch = pytest.importorskip("torch")

from app.services import separate  # noqa: E402


class FakeIsolator:
    """Stands in for the Inworld model: halves the signal and records the rate."""

    rates: list[int] = []
    fail = False

    def __init__(self, name, device="cpu"):
        pass

    def isolate(self, mix, sr, output_sample_rate=None):
        if FakeIsolator.fail:
            raise RuntimeError("model blew up")
        FakeIsolator.rates.append(sr)
        return mix * 0.5


@pytest.fixture
def fake_isolator(monkeypatch):
    from inworld import voice_isolation

    FakeIsolator.rates = []
    FakeIsolator.fail = False
    monkeypatch.setattr(voice_isolation, "VoiceIsolator", FakeIsolator)
    return FakeIsolator


@pytest.fixture
def failing_isolator(fake_isolator):
    fake_isolator.fail = True
    return fake_isolator


@pytest.fixture
def sine_m4a(tmp_path_factory):
    path = tmp_path_factory.mktemp("src") / "in.m4a"
    subprocess.run(
        ["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "lavfi",
         "-i", "sine=frequency=440:sample_rate=44100:duration=1", "-ac", "2", str(path)],
        check=True,
    )
    return path


def test_isolate_to_writes_the_cleaned_m4a(tmp_path, fake_isolator, sine_m4a):
    dest = tmp_path / "cache" / "abc.best.inworld.m4a"
    assert separate.isolate_to(sine_m4a, dest, device="cpu") == dest
    assert dest.stat().st_size > 0
    assert fake_isolator.rates == [48000]
    assert sorted(p.name for p in dest.parent.iterdir()) == [dest.name]


def test_a_failed_isolation_leaves_no_file(tmp_path, failing_isolator, sine_m4a):
    dest = tmp_path / "abc.best.inworld.m4a"
    with pytest.raises(RuntimeError):
        separate.isolate_to(sine_m4a, dest, device="cpu")
    assert list(tmp_path.glob("*.inworld*")) == []
    assert list(tmp_path.iterdir()) == []


def test_cleaned_cache_path_sits_beside_the_audio(tmp_path):
    assert separate.cleaned_cache_path(tmp_path, "abc", "es-dub") == tmp_path / "abc.es-dub.inworld.m4a"
    assert separate.cleaned_cache_path(tmp_path, "abc", None) == tmp_path / "abc.best.inworld.m4a"
