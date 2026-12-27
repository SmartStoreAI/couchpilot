#!/usr/bin/env -S uv run --quiet --script
# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
# /// script
# requires-python = "==3.11.*"
# dependencies = ["transcribe-cpp==0.6.0"]
# ///
"""Writes down the speech in a sound file, on this Mac, with Cohere Transcribe 2.0 Nano.
hear.py <file: raw 16 kHz mono 32-bit floats>  prints [[second, text]]

A program of its own, since the model needs a library that nothing else here does: uv fetches it the first time."""

import array
import fcntl
import hashlib
import json
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path

NAME = "cohere-transcribe-2.0-nano-Q4_K_M.gguf"
SUM = "96685bb54510d43e6cd7c729d02931a232466721cc4de3cec5d5d4f3438bcf81"
URL = (
    "https://huggingface.co/handy-computer/cohere-transcribe-2.0-nano-gguf/resolve/"
    f"e964315c3683c5c767418452ccce0819f455ac11/{NAME}"
)
# The voice island in Herdr uses the same model, so its copy will do.
THEIRS = Path.home() / ".herdr-voice/models" / NAME
OURS = Path(__file__).resolve().parent.parent.parent / "tools" / NAME

RATE = 16000
STEP = 320  # samples, 20 ms
LONGEST = 20  # seconds in one go
WIDE = r"[\u3000-\u30ff\u3400-\u9fff\uff00-\uffef]"  # writing without spaces
KANA = r"[\u3040-\u30ff]"
SENTENCE_ENDS = r"[.!?。！？…]\s*$"
MARKS = re.compile(r"[\s.,!?。、！？…·・]*")


def model() -> Path:
    """Where it is on this Mac; fetched once when it is nowhere (335 MB)."""
    if THEIRS.exists():
        return THEIRS
    OURS.parent.mkdir(exist_ok=True)
    with open(f"{OURS}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not OURS.exists():
            part = Path(f"{OURS}.part")
            fetch = ["/usr/bin/curl", "-fsSL", "--proto", "=https", "--retry", "2", "-C", "-"]
            subprocess.run([*fetch, "-o", part, URL], check=True)
            with open(part, "rb") as f:
                right = hashlib.file_digest(f, "sha256").hexdigest() == SUM
            if not right:
                part.unlink()
                sys.exit("the speech model that arrived is not the one it should be")
            part.rename(OURS)
    return OURS


def pieces(sound: array.array, longest: int = LONGEST) -> Iterator[tuple[int, int]]:
    """(start, end) in samples, cut at the quietest moment: in one long stretch it loses its way in the first song."""
    loud = [sum(map(abs, sound[i : i + STEP])) for i in range(0, len(sound), STEP)]
    calm = [sum(loud[max(0, i - 5) : i + 6]) for i in range(len(loud))]
    at, most = 0, longest * RATE // STEP
    while at < len(loud):
        if len(loud) - at <= most:
            end = len(loud)
        else:
            end = min(range(at + most // 2, at + most), key=calm.__getitem__)
        yield at * STEP, end * STEP
        at = end


def lines(text: str, words: Iterable[tuple[float, float, str]]) -> list[list]:
    """`text` cut into [start, text]: a new line at a pause, after a sentence, or after seven seconds.
    `words` is (start, end, word) and gives only the times: it leaves out some of the characters."""
    cuts: list[tuple[float, int]] = []  # when each line starts, and where in the text
    at = 0  # how far into the text the words have come
    last: float | None = None
    for start, end, word in words:
        found = text.find(word, at)
        if found < 0:
            continue
        marks = MARKS.match(text, at)
        if found > at and marks:
            at = marks.end()
        short = not cuts or at - cuts[-1][1] <= 7  # a few characters alone are rarely a line
        paused = last is None or start - last > (1.5 if short else 0.7)
        if paused or end - cuts[-1][0] > 7 or re.search(SENTENCE_ENDS, text[:at]):
            cuts.append((start, at if cuts else 0))
        at, last = found + len(word), end
    ends = [cut for _, cut in cuts[1:]] + [len(text)]
    spoken = [(start, text[cut:end].strip()) for (start, cut), end in zip(cuts, ends, strict=False)]
    return [[round(start, 1), line] for start, line in spoken if line]


def main() -> None:
    import transcribe_cpp as t

    t.set_log_callback(lambda *_: None)
    sound = array.array("f", Path(sys.argv[1]).read_bytes())
    session = t.Model(model()).session()
    language, out = None, []

    def write(part):
        try:
            return session.run(part, language=language, timestamps="word", transcript_style="clean")
        except t.OutputRepetition as e:
            return e.partial_result  # lost in music: what came before that
        except t.InputTooShort:
            return None

    for start, end in pieces(sound):
        said = write(sound[start:end])
        # It knows the language by itself, but gives Japanese and Chinese word by word only when told.
        if said and not language and re.search(WIDE, said.text):
            language = "ja" if re.search(KANA, said.text) else "zh"
            said = write(sound[start:end])
        if said:
            began = start / RATE
            words = [
                (began + w.t0_ms / 1000, began + w.t1_ms / 1000, w.text.strip())
                for w in said.words
                if w.text.strip()
            ]
            out += lines(said.text.strip(), words)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
