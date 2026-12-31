"""Reference catalog searching for SINGINT."""

from rapidfuzz import fuzz, process

from singint.detection.catalog import ReferenceCatalog
from singint.detection.models import MatchResult
from singint.detection.normalizer import normalize_text


def scored_candidates(message: str, catalog: ReferenceCatalog, minimum_score: float):
    """Yield catalog positions and scores in input order using RapidFuzz."""
    query = normalize_text(message)
    if not query:
        return
    for _, score, index in process.extract_iter(
        query, catalog.normalized, scorer=fuzz.ratio, score_cutoff=minimum_score
    ):
        yield index, MatchResult(catalog.candidates[index], score)


def search_catalog(
    message: str,
    catalog: ReferenceCatalog,
    minimum_score: float = 0.0,
) -> tuple[MatchResult, ...]:
    """Return qualifying reference matches in descending score order."""
    if not 0.0 <= minimum_score <= 100.0:
        raise ValueError(
            "Minimum search score must be between 0 and 100."
        )

    results = [
        result
        for _, result in scored_candidates(message, catalog, minimum_score)
        if result.score > 0
    ]
    results.sort(key=lambda result: result.score, reverse=True)
    return tuple(results)
