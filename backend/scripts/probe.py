#!/usr/bin/env python
"""
Manual probe for the transcription pipeline.

Runs the services directly, with no database, job queue or web UI, so the
settings that matter for noisy audio can be tweaked and the results compared by
hand. Everything lands in one folder as playable audio and readable subtitles.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
load_dotenv(BACKEND_DIR / ".env")

from app.services import separate, subtitles, transcription, translation, youtube  # noqa: E402
from app.services.llm import LLMClient  # noqa: E402

EPILOG = """\
what it writes into the output folder:
  <id>.m4a            the audio track as downloaded from YouTube
  vocals.wav          the same audio with Demucs removing music and effects
  original.srt        subtitles transcribed from the downloaded audio
  vocals.srt          subtitles transcribed from the isolated vocals
  original.<lang>.srt translations of each, when translation is on
  run.json            every setting used, plus how long each step took

examples:
  # defaults: download, isolate vocals, transcribe both, translate to English
  uv run scripts/probe.py https://youtu.be/dQw4w9WgXcQ

  # does forcing the language beat Whisper detecting it from a musical intro?
  uv run scripts/probe.py <url> --out data/probe/forced
  uv run scripts/probe.py <url> --out data/probe/auto --lang auto

  # transcription only, no OpenRouter spend, slower but cleaner separation
  uv run scripts/probe.py <url> --no-translate --demucs-model htdemucs_ft

  # re-run the ASR against a different model, keeping the downloaded audio
  uv run scripts/probe.py <url> --model medium --no-translate

notes:
  The audio and the vocals stem are reused across runs when the stream and the
  Demucs model still match, so tweaking an ASR flag does not re-download or
  re-separate. Pass --force to redo them anyway.

  OPENROUTER_API_KEY and HF_TOKEN are read from backend/.env.
"""


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="probe.py",
        description=(
            "Download a YouTube video's audio, optionally isolate the vocals with "
            "Demucs, transcribe either or both, and translate the result. For "
            "trying transcription settings by hand before they go into the backend."
        ),
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("url", help="YouTube watch, shorts, embed or youtu.be link")
    parser.add_argument(
        "--out",
        type=Path,
        help="output folder (default: data/probe/<video id>)",
    )
    parser.add_argument(
        "--stream",
        help="audio stream id from the video, e.g. ja-dub (default: the original track)",
    )
    parser.add_argument(
        "--lang",
        help=(
            "language spoken in the audio (default: the selected track's language). "
            "Pass 'auto' to let Whisper detect it instead."
        ),
    )
    parser.add_argument(
        "--sub",
        choices=("both", "original", "vocals", "none"),
        default="both",
        help="which audio to transcribe (default: both)",
    )
    parser.add_argument(
        "--translate",
        metavar="LANG",
        default="en",
        help="language to translate the subtitles into (default: en)",
    )
    parser.add_argument(
        "--no-translate",
        action="store_true",
        help="skip translation, so the run costs nothing at OpenRouter",
    )
    parser.add_argument(
        "--translate-model",
        default="google/gemini-3.5-flash-lite",
        help="OpenRouter model id used for translation",
    )
    parser.add_argument("--model", default="large-v3", help="faster-whisper model (default: large-v3)")
    parser.add_argument("--device", default="cuda", help="cuda or cpu (default: cuda)")
    parser.add_argument(
        "--compute-type",
        default="float16",
        help="CTranslate2 precision, e.g. float16 or int8 (default: float16)",
    )
    parser.add_argument(
        "--demucs-model",
        default="htdemucs",
        help="Demucs model; htdemucs_ft is slower and cleaner (default: htdemucs)",
    )
    parser.add_argument(
        "--diarize",
        action="store_true",
        help="label speakers with pyannote, needs HF_TOKEN",
    )
    parser.add_argument("--chunk-size", type=int, default=5,
                        help="longest audio, in seconds, Whisper hears as one segment (default: 5)")
    parser.add_argument("--max-word-s", type=float, default=1.0,
                        help="longest a single aligned word may last; 0 turns the cap off (default: 1.0)")
    parser.add_argument(
        "--no-align",
        action="store_true",
        help="skip wav2vec2 forced alignment and keep Whisper's coarser timings",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="re-download the audio and re-run Demucs instead of reusing them",
    )
    return parser.parse_args(argv)


def pick_stream(meta, wanted: str | None):
    """Choose the audio stream to download, defaulting to the original track."""
    streams = meta.audio_streams
    if wanted:
        for stream in streams:
            if stream.id == wanted:
                return stream
        available = ", ".join(s.id for s in streams) or "none"
        raise SystemExit(f"No audio stream {wanted!r}. Available: {available}")
    return next((s for s in streams if s.original), streams[0] if streams else None)


def resolve_lang(chosen: str | None, stream, meta) -> str | None:
    """Work out which language to hand the ASR model.

    An explicit --lang wins, then the language of the track being transcribed,
    then the language YouTube reports for the video. None means auto-detect.
    """
    if chosen:
        return None if chosen == "auto" else chosen
    from_stream = youtube.lang_from_stream_id(stream.id) if stream else None
    return from_stream or meta.detected_source_lang


def load_run(out_dir: Path) -> dict:
    """Read what the previous run in this folder did, for reuse decisions."""
    path = out_dir / "run.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        return {}


def get_audio(args, out_dir: Path, stream, previous: dict, timings: dict) -> Path:
    """Download the audio track, or reuse the one already in the folder."""
    stream_id = stream.id if stream else None
    cached = previous.get("audio_file")
    if not args.force and cached and previous.get("stream") == stream_id:
        path = out_dir / cached
        if path.exists():
            print(f"Reusing {path.name}")
            return path

    print(f"Downloading audio ({stream_id or 'best available'})")
    started = time.monotonic()
    path = youtube.download_audio(args.url, out_dir, stream_id)
    timings["download"] = round(time.monotonic() - started, 1)
    return path


def get_vocals(args, out_dir: Path, audio_path: Path, previous: dict, timings: dict) -> Path:
    """Isolate the vocal stem, or reuse the one already in the folder.

    Demucs is called here rather than through transcribe(isolate_vocals=True)
    because that path writes to a temporary file and deletes it, which leaves
    nothing to listen to and re-runs the separation for every variant.
    """
    path = out_dir / "vocals.wav"
    reusable = previous.get("demucs_model") == args.demucs_model
    if not args.force and reusable and path.exists():
        print(f"Reusing {path.name}")
        return path

    print(f"Isolating vocals with Demucs ({args.demucs_model})")
    started = time.monotonic()
    separate.isolate_vocals(
        audio_path,
        device=args.device,
        model_name=args.demucs_model,
        out_path=path,
        progress=True,
    )
    timings["demucs"] = round(time.monotonic() - started, 1)
    return path


def run_asr(args, audio_path: Path, lang: str | None, timings: dict, name: str):
    """Transcribe one audio file and report which language was used."""
    spoken = lang or "auto-detect"
    print(f"Transcribing {name} audio with {args.model} (language: {spoken})")
    started = time.monotonic()
    segments, detected = transcription.transcribe(
        audio_path,
        model_size=args.model,
        device=args.device,
        compute_type=args.compute_type,
        diarize=args.diarize,
        language=lang,
        # Demucs already ran above, so never let transcribe() run it again.
        isolate_vocals=False,
        word_alignment=not args.no_align,
        chunk_size=args.chunk_size,
        max_word_s=args.max_word_s,
        on_step=lambda step: print(f"  {step}"),
    )
    timings[f"asr_{name}"] = round(time.monotonic() - started, 1)
    return segments, detected


async def run_translation(args, texts: list[str], source_lang: str | None) -> list[str]:
    """Translate the cue lines through OpenRouter."""
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        raise SystemExit("OPENROUTER_API_KEY is not set in backend/.env.")

    client = LLMClient(provider="openrouter", api_key=api_key)
    total = len(texts)
    return await translation.translate(
        client,
        args.translate_model,
        texts,
        target_lang=args.translate,
        source_lang=source_lang,
        on_progress=lambda done, _total: print(f"  translated {done}/{total}"),
    )


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)

    print(f"Inspecting {args.url}")
    meta = youtube.inspect(args.url)
    stream = pick_stream(meta, args.stream)
    lang = resolve_lang(args.lang, stream, meta)
    print(f"{meta.title} ({meta.video_id})")

    out_dir = args.out or BACKEND_DIR / "data" / "probe" / meta.video_id
    out_dir.mkdir(parents=True, exist_ok=True)
    previous = load_run(out_dir)
    timings: dict[str, float] = {}

    audio_path = get_audio(args, out_dir, stream, previous, timings)

    wants_vocals = args.sub in ("both", "vocals")
    vocals_path = (
        get_vocals(args, out_dir, audio_path, previous, timings) if wants_vocals else None
    )

    sources = []
    if args.sub in ("both", "original"):
        sources.append(("original", audio_path))
    if vocals_path is not None:
        sources.append(("vocals", vocals_path))

    written: list[str] = []
    detected_langs: dict[str, str] = {}
    for name, path in sources:
        segments, detected = run_asr(args, path, lang, timings, name)
        detected_langs[name] = detected

        srt_path = out_dir / f"{name}.srt"
        subtitles.write_srt(segments, srt_path)
        written.append(srt_path.name)

        if args.no_translate:
            continue

        print(f"Translating {name} into {args.translate} with {args.translate_model}")
        started = time.monotonic()
        texts = [s.text for s in segments]
        translated = asyncio.run(run_translation(args, texts, lang or detected))
        timings[f"translate_{name}"] = round(time.monotonic() - started, 1)

        rendered = [
            subtitles.Segment(s.start, s.end, text, s.speaker)
            for s, text in zip(segments, translated)
        ]
        target_path = out_dir / f"{name}.{args.translate}.srt"
        subtitles.write_srt(rendered, target_path)
        written.append(target_path.name)

    (out_dir / "run.json").write_text(
        json.dumps(
            {
                "url": args.url,
                "video_id": meta.video_id,
                "title": meta.title,
                "stream": stream.id if stream else None,
                "audio_file": audio_path.name,
                "language": lang,
                "detected_language": detected_langs,
                "sub": args.sub,
                "model": args.model,
                "device": args.device,
                "compute_type": args.compute_type,
                "word_alignment": not args.no_align,
                "chunk_size": args.chunk_size,
                "max_word_s": args.max_word_s,
                "diarize": args.diarize,
                "demucs_model": args.demucs_model if wants_vocals else None,
                "translate": None if args.no_translate else args.translate,
                "translate_model": None if args.no_translate else args.translate_model,
                "seconds": timings,
            },
            indent=2,
        )
    )

    print(f"\nWrote to {out_dir}")
    for name in written:
        print(f"  {name}")
    print(f"  seconds: {timings}")


if __name__ == "__main__":
    main()
