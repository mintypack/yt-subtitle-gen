"""
Generate SRT subtitles from timed segments.
"""
from dataclasses import dataclass
from pathlib import Path
from typing import List


@dataclass
class Segment:
    start: float  # seconds
    end: float  # seconds
    text: str
    speaker: str | None = None  # e.g. "SPEAKER_00" from diarization, or None


def format_timestamp(seconds: float, ms_sep: str = ",") -> str:
    """Format seconds as a subtitle timestamp: HH:MM:SS,mmm.

    Args:
        seconds: Time offset in seconds; negative values are clamped to zero.
        ms_sep: Separator before the milliseconds. SRT uses a comma, VTT a dot.

    Returns:
        The timestamp string, e.g. "01:23:45,678".
    """
    if seconds < 0:
        seconds = 0.0
    ms = round(seconds * 1000)
    hours, ms = divmod(ms, 3_600_000)
    minutes, ms = divmod(ms, 60_000)
    secs, ms = divmod(ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{ms_sep}{ms:03d}"


def format_speaker(speaker: str) -> str:
    """Turn a diarization label like "SPEAKER_00" into "Speaker 1".

    Args:
        speaker: A diarization label such as "SPEAKER_00".

    Returns:
        A human-readable label like "Speaker 1", or the input unchanged if it
        is not a recognised "SPEAKER_NN" label.
    """
    if speaker and speaker.startswith("SPEAKER_"):
        try:
            return f"Speaker {int(speaker.split('_')[1]) + 1}"
        except ValueError:
            pass
    return speaker


def cue_text(seg: Segment) -> str:
    """Cue wording, prefixed with the speaker when one is set."""
    text = seg.text.strip()
    speaker = getattr(seg, "speaker", None)
    if speaker:
        return f"[{format_speaker(speaker)}] {text}"
    return text


def to_srt(segments: List[Segment]) -> str:
    """Render timed segments as an SRT document.

    Accepts any objects exposing start, end (seconds) and text. If a segment
    has a non-empty speaker attribute, the line is prefixed with the speaker.

    Args:
        segments: Timed segments to render, numbered in order starting at 1.

    Returns:
        The full SRT document as a single string.
    """
    blocks = []
    for index, seg in enumerate(segments, start=1):
        start = format_timestamp(seg.start)
        end = format_timestamp(seg.end)
        blocks.append(f"{index}\n{start} --> {end}\n{cue_text(seg)}\n")
    return "\n".join(blocks)


def write_srt(segments: List[Segment], path: str | Path) -> None:
    """Write segments to an SRT file (UTF-8).

    Args:
        segments: Timed segments to render.
        path: Destination file path (str or os.PathLike).
    """
    Path(path).write_text(to_srt(segments), encoding="utf-8")


def to_vtt(segments: List[Segment]) -> str:
    """Render timed segments as a WebVTT document.

    Args:
        segments: Timed segments to render, numbered in order starting at 1.

    Returns:
        The full WebVTT document as a single string.
    """
    blocks = ["WEBVTT\n"]
    for index, seg in enumerate(segments, start=1):
        start = format_timestamp(seg.start, ms_sep=".")
        end = format_timestamp(seg.end, ms_sep=".")
        blocks.append(f"{index}\n{start} --> {end}\n{cue_text(seg)}\n")
    return "\n".join(blocks)


def to_txt(segments: List[Segment]) -> str:
    """Render segments as plain text, one cue per line and no timings.

    Args:
        segments: Timed segments to render.

    Returns:
        The transcript as a single string, each line ending with a newline.
    """
    return "".join(f"{cue_text(seg)}\n" for seg in segments)


RENDERERS = {"srt": to_srt, "vtt": to_vtt, "txt": to_txt}


def render(segments: List[Segment], fmt: str) -> str:
    """Render segments in the named format.

    Args:
        segments: Timed segments to render.
        fmt: One of "srt", "vtt" or "txt".

    Returns:
        The rendered document.

    Raises:
        ValueError: If fmt is not a supported format.
    """
    try:
        return RENDERERS[fmt](segments)
    except KeyError:
        raise ValueError(f"Unsupported subtitle format: {fmt}") from None
