#!/usr/bin/env python
"""
Score the timing of a subtitle track against a manual YouTube caption track.

Each generated cue is matched to the manual cue it overlaps most, and the
offsets of its start and end are summarised. Cue length statistics show lines
that stay on screen too long.

example:
  uv run python scripts/score_timing.py data/probe/0ZeYU3wL7Eg/original.srt \\
      https://www.youtube.com/watch?v=0ZeYU3wL7Eg --lang ja
"""

from __future__ import annotations

import argparse
import re
import statistics
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.services.subtitles import Segment  # noqa: E402

_TIMING = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")


@dataclass
class TimingScore:
    cues: int
    median_s: float
    over_4s: int
    longest_s: float
    start_median_s: float
    start_p90_abs_s: float
    end_median_s: float
    end_p90_abs_s: float
    orphans: int


def _p90_abs(values: list[float]) -> float:
    ordered = sorted(abs(v) for v in values)
    return ordered[min(len(ordered) - 1, int(0.9 * len(ordered)))] if ordered else 0.0


def score(hyp: list[Segment], ref: list[Segment]) -> TimingScore:
    """Compare a generated track with a reference track; offsets are hyp minus ref."""
    starts: list[float] = []
    ends: list[float] = []
    orphans = 0
    for cue in hyp:
        best = max(ref, key=lambda r: min(cue.end, r.end) - max(cue.start, r.start), default=None)
        if best is None or min(cue.end, best.end) - max(cue.start, best.start) <= 0:
            orphans += 1
            continue
        starts.append(cue.start - best.start)
        ends.append(cue.end - best.end)

    durations = [cue.end - cue.start for cue in hyp]
    return TimingScore(
        cues=len(hyp),
        median_s=round(statistics.median(durations), 2) if durations else 0.0,
        over_4s=sum(d > 4 for d in durations),
        longest_s=round(max(durations), 2) if durations else 0.0,
        start_median_s=round(statistics.median(starts), 2) if starts else 0.0,
        start_p90_abs_s=round(_p90_abs(starts), 2),
        end_median_s=round(statistics.median(ends), 2) if ends else 0.0,
        end_p90_abs_s=round(_p90_abs(ends), 2),
        orphans=orphans,
    )


def read_srt(path: str | Path) -> list[Segment]:
    """Read an SRT file into segments."""
    cues = []
    for block in Path(path).read_text(encoding="utf-8").strip().split("\n\n"):
        lines = block.strip().splitlines()
        match = next((_TIMING.search(line) for line in lines if _TIMING.search(line)), None)
        if not match:
            continue
        h1, m1, s1, ms1, h2, m2, s2, ms2 = (int(g) for g in match.groups())
        text_lines = lines[lines.index(match.string) + 1:]
        cues.append(Segment(h1 * 3600 + m1 * 60 + s1 + ms1 / 1000,
                            h2 * 3600 + m2 * 60 + s2 + ms2 / 1000,
                            " ".join(text_lines)))
    return cues


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("srt", help="the generated subtitle file")
    parser.add_argument("url", help="the YouTube video whose manual captions are the reference")
    parser.add_argument("--lang", default="ja", help="language of the manual track (default: ja)")
    args = parser.parse_args()

    from app.services import youtube

    ref = youtube.fetch_captions(args.url, args.lang, "manual")
    hyp = read_srt(args.srt)
    print(f"reference: {len(ref)} cues, median {statistics.median(c.end - c.start for c in ref):.2f}s")
    for key, value in asdict(score(hyp, ref)).items():
        print(f"  {key}: {value}")


if __name__ == "__main__":
    main()
