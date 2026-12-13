"""
Isolate the voice from audio with Inworld's voice isolation model.
"""
import gc
import os
import subprocess
import tempfile
from pathlib import Path

from app.services import youtube

ISOLATION_MODEL = "inworld"

# The model works in mono at this rate; decoding to it up front skips a resample.
_MODEL_RATE = 48000


def cleaned_cache_path(dest_dir: Path, video_id: str, audio_stream_id: str | None) -> Path:
    """Where the cleaned audio for one video and stream is kept, beside its audio."""
    audio = youtube.audio_cache_path(dest_dir, video_id, audio_stream_id)
    return audio.with_name(f"{audio.stem}.{ISOLATION_MODEL}.m4a")


def isolate_to(audio_path: Path, dest: Path, device: str = "cuda") -> Path:
    """Write the isolated voice of an audio file to dest as AAC in an m4a.

    The model is loaded and freed within this call, releasing its GPU memory
    before the caller loads the ASR model on the same device. dest appears only
    once it is complete.

    Args:
        audio_path: Any audio file ffmpeg can read.
        dest: The m4a file to write. Its folder is created if missing.
        device: Compute device, "cuda" or "cpu".

    Returns:
        dest.

    Raises:
        RuntimeError: ffmpeg could not decode the input or encode the output.
    """
    import soundfile as sf
    import torch
    from inworld import voice_isolation

    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    staging = dest.with_name(f".partial-{dest.name}")
    try:
        with tempfile.TemporaryDirectory(prefix="subgen-isolate-") as tmp:
            mix_wav = Path(tmp) / "mix.wav"
            voice_wav = Path(tmp) / "voice.wav"
            _ffmpeg(["-i", str(audio_path), "-ac", "1", "-ar", str(_MODEL_RATE), str(mix_wav)])

            isolator = voice_isolation.VoiceIsolator("inworld/voice-isolator", device=device)
            try:
                mix, sr = voice_isolation.load_audio(str(mix_wav))
                voice = isolator.isolate(mix, sr, output_sample_rate=sr)
                voice = torch.as_tensor(voice).float().cpu().numpy()
            finally:
                del isolator
                gc.collect()
                if torch.device(device).type == "cuda":
                    torch.cuda.empty_cache()

            sf.write(voice_wav, voice, sr)
            _ffmpeg(["-i", str(voice_wav), "-c:a", "aac", "-b:a", "128k", "-f", "mp4", str(staging)])
        os.replace(staging, dest)
    finally:
        staging.unlink(missing_ok=True)
    return dest


def _ffmpeg(args: list[str]) -> None:
    """Run ffmpeg quietly, raising with the end of its stderr on failure."""
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-y", "-loglevel", "error", *args],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr.strip()[-500:]}")
