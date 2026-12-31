"""Offline checks of catalog search speed and standalone detection accuracy."""

import argparse
from math import ceil
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter

from singint.detection.catalog import ReferenceCatalog, load_catalog
from singint.detection.engine import DetectionEngine
from singint.detection.matcher import match_candidate
from singint.detection.models import LyricCandidate, Song
from singint.detection.search import search_catalog


NEGATIVES = (
    "What are we doing tomorrow?",
    "I don't know what happened.",
    "Let me know what you think.",
    "Anyone want to play a game?",
    "Can you send the file again?",
    "The server is back online now",
    "I'll be there in twenty minutes",
    "Go go go go go",
    "🎤🎶",
    "Silver lanterns",
)


def synthetic(size: int) -> ReferenceCatalog:
    """Generate deterministic, unrelated load without sourcing real lyrics."""
    rng = Random(182)
    words = "amber birch comet dune elm fern grove hill ivy jet kite lake mint pine".split()
    song = Song("Synthetic load", "Benchmark", "synthetic")
    candidates = tuple(
        LyricCandidate(song, " ".join(rng.choices(words, k=7)), index)
        for index in range(size)
    )
    return ReferenceCatalog(1, (song,), candidates)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--catalog", type=Path)
    group.add_argument("--synthetic", type=int, metavar="LINES")
    args = parser.parse_args()
    if args.synthetic is not None and args.synthetic < 1:
        parser.error("Specify at least one line.")
    catalog = load_catalog(args.catalog) if args.catalog else synthetic(args.synthetic)
    engine = DetectionEngine(catalog)
    references = catalog.candidates
    samples = references[::max(1, len(references) // 10)][:10]
    positives = sum(
        any(hit.match.candidate == item for hit in engine.detect_standalone(item.text))
        for item in samples
    )
    false_hits = sum(bool(engine.detect_standalone(text)) for text in NEGATIVES)
    timings = []
    for query in (*NEGATIVES[:-2], *(item.text for item in samples)):
        start = perf_counter()
        actual = search_catalog(query, catalog, 80)
        timings.append(1000 * (perf_counter() - start))
        expected = [match_candidate(query, item) for item in references]
        expected = sorted((m for m in expected if m.score >= 80), key=lambda m: -m.score)
        if tuple(expected) != actual:
            raise RuntimeError("Search differed from exhaustive matching.")
    p95 = sorted(timings)[ceil(len(timings) * 0.95) - 1]
    print(f"{len(references)} references | {len(timings)} searches verified against exhaustive matching")
    print(f"Search median {median(timings):.3f} ms | p95 {p95:.3f} ms")
    print(f"Standalone reference hits {positives}/{len(samples)} | negative triggers {false_hits}/{len(NEGATIVES)}")


if __name__ == "__main__":
    main()
