"""
LLM translation, plus the optional proofread and review passes.

Lines are sent in numbered batches and the model answers with a JSON object
keyed by those numbers. Numbering keeps every reply lined up with its cue, so
a model that drops or merges lines cannot shift the whole subtitle track. Any
line the model leaves out keeps its original wording.
"""

import json
from collections.abc import Callable

from app.services.llm import LLMError

Progress = Callable[[int, int], None]

_JSON_RULE = (
    "Answer with a single JSON object whose keys are the i values you were given "
    "and whose values are the rewritten strings. No other text, no code fence, "
    "one entry per input item."
)


def _batches(values: list, batch_size: int) -> list[list[tuple[int, object]]]:
    """Split values into indexed batches, keeping the original positions."""
    size = max(1, batch_size)
    indexed = list(enumerate(values))
    return [indexed[i : i + size] for i in range(0, len(indexed), size)]


def _payload_item(index: int, value) -> dict:
    """Wrap one value as a numbered payload entry."""
    if isinstance(value, dict):
        return {"i": index, **value}
    return {"i": index, "t": value}


def _parse_reply(raw: str, expected: list[int]) -> dict[int, str]:
    """Read the model's JSON object, keeping only the indices we asked for.

    Returns an empty mapping when the reply is not usable, which leaves the
    caller's original lines in place.
    """
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text[3:]
        if "\n" in text:
            text = text.split("\n", 1)[1]
        text = text.rstrip()
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()

    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return {}
    if not isinstance(data, dict):
        return {}

    wanted = set(expected)
    out: dict[int, str] = {}
    for key, value in data.items():
        try:
            index = int(key)
        except (TypeError, ValueError):
            continue
        if index in wanted and value is not None:
            out[index] = str(value)
    return out


async def _map_lines(
    client,
    model: str,
    values: list,
    fallback: list[str],
    system: str,
    instruction: str,
    temperature: float,
    batch_size: int,
    on_progress: Progress | None,
) -> list[str]:
    """Run every batch through the model and merge the answers into fallback.

    Batches run one after another so progress is reported in order and the
    provider is not hit with a burst of parallel requests.
    """
    if not values:
        return []

    result = list(fallback)
    total = len(values)
    done = 0

    for batch in _batches(values, batch_size):
        payload = [_payload_item(index, value) for index, value in batch]
        messages = [
            {"role": "system", "content": system},
            {
                "role": "user",
                "content": f"{instruction}\n\n{json.dumps(payload, ensure_ascii=False)}",
            },
        ]
        try:
            raw = await client.chat(model, messages, temperature=temperature)
        except LLMError:
            # A failed batch leaves those lines as they were.
            raw = ""

        for index, text in _parse_reply(raw, [i for i, _ in batch]).items():
            result[index] = text

        done += len(batch)
        if on_progress:
            on_progress(done, total)

    return result


async def translate(
    client,
    model: str,
    texts: list[str],
    target_lang: str,
    source_lang: str | None = None,
    temperature: float = 0.3,
    batch_size: int = 40,
    on_progress: Progress | None = None,
) -> list[str]:
    """Translate subtitle lines, returning one line per input.

    Args:
        client: An LLMClient.
        model: Provider model id.
        texts: Source lines in cue order.
        target_lang: Language code to translate into.
        source_lang: Language code of the input, or None if unknown.
        temperature: Sampling temperature.
        batch_size: How many lines go in one request.
        on_progress: Called with (done, total) after each batch.

    Returns:
        The translated lines, aligned one to one with texts. Lines the model
        did not return keep their source wording.
    """
    source = f"from {source_lang} " if source_lang and source_lang != "auto" else ""
    system = (
        f"You are a subtitle translator. Translate each line {source}into {target_lang}. "
        "Keep the meaning, tone and register. Keep each line about as short as the "
        "original so it still fits on screen. Do not merge or split lines, and do not "
        "add commentary. " + _JSON_RULE
    )
    instruction = "Translate the t field of every item."
    return await _map_lines(
        client, model, texts, texts, system, instruction, temperature, batch_size, on_progress
    )


async def proofread(
    client,
    model: str,
    texts: list[str],
    language: str,
    temperature: float = 0.0,
    batch_size: int = 40,
    on_progress: Progress | None = None,
) -> list[str]:
    """Clean up speech recognition mistakes without changing the wording.

    This is the verify step. It fixes misheard words, spelling and punctuation
    in the source language and leaves everything else alone.

    Args:
        client: An LLMClient.
        model: Provider model id.
        texts: Transcribed lines in cue order.
        language: Language code of the transcript.
        temperature: Sampling temperature.
        batch_size: How many lines go in one request.
        on_progress: Called with (done, total) after each batch.

    Returns:
        The corrected lines, aligned one to one with texts.
    """
    system = (
        f"You are proofreading a {language} speech to text transcript. Fix misheard "
        "words, spelling, casing and punctuation using the surrounding lines as "
        "context. Do not translate, paraphrase, merge, split or delete lines. Return "
        "a line unchanged when nothing is wrong with it. " + _JSON_RULE
    )
    instruction = "Correct the t field of every item."
    return await _map_lines(
        client, model, texts, texts, system, instruction, temperature, batch_size, on_progress
    )


async def review(
    client,
    model: str,
    sources: list[str],
    drafts: list[str],
    target_lang: str,
    temperature: float = 0.0,
    batch_size: int = 40,
    on_progress: Progress | None = None,
) -> list[str]:
    """Second pass over a translation, with the source line alongside each draft.

    Args:
        client: An LLMClient.
        model: Provider model id.
        sources: Source lines in cue order.
        drafts: First pass translations, same order and length as sources.
        target_lang: Language code the drafts are written in.
        temperature: Sampling temperature.
        batch_size: How many lines go in one request.
        on_progress: Called with (done, total) after each batch.

    Returns:
        The revised lines, aligned one to one with drafts.

    Raises:
        ValueError: sources and drafts are different lengths.
    """
    if len(sources) != len(drafts):
        raise ValueError("sources and drafts must be the same length")

    system = (
        f"You are reviewing subtitle translations into {target_lang}. Each item has "
        "the source line s and a draft translation t. Fix mistranslations, awkward "
        "phrasing and inconsistent terminology. Keep the draft when it is already "
        "good. Do not merge or split lines. " + _JSON_RULE
    )
    instruction = "Return the improved translation for every item."
    values = [{"s": s, "t": t} for s, t in zip(sources, drafts, strict=True)]
    return await _map_lines(
        client, model, values, drafts, system, instruction, temperature, batch_size, on_progress
    )
