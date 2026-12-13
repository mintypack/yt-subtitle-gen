from app.services.subtitles import Segment
from scripts.score_timing import score


def cue(start, end, text="x"):
    return Segment(start, end, text)


def test_identical_tracks_have_no_offset():
    ref = [cue(1.0, 2.0), cue(3.0, 4.5)]
    result = score(ref, ref)
    assert result.start_median_s == 0
    assert result.end_median_s == 0
    assert result.orphans == 0
    assert result.cues == 2


def test_a_shifted_cue_reports_its_start_offset():
    ref = [cue(1.0, 3.0)]
    result = score([cue(2.0, 4.0)], ref)
    assert result.start_median_s == 1.0
    assert result.end_median_s == 1.0


def test_a_cue_overlapping_nothing_is_an_orphan():
    ref = [cue(1.0, 2.0)]
    result = score([cue(1.0, 2.0), cue(10.0, 11.0)], ref)
    assert result.orphans == 1


def test_long_cues_are_counted():
    result = score([cue(0.0, 5.0), cue(6.0, 7.0)], [cue(0.0, 1.0), cue(6.0, 7.0)])
    assert result.over_4s == 1
    assert result.longest_s == 5.0
