"""Reference catalog searching for SINGINT."""

from singint.detection.catalog import ReferenceCatalog
from singint.detection.matcher import match_candidate
from singint.detection.models import MatchResult
from singint.detection.normalizer import normalize_text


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

    if not normalize_text(message):
        return ()

    results: list[MatchResult] = []

    for candidate in catalog.candidates:
        result = match_candidate(message, candidate)

        if result.score > 0.0 and result.score >= minimum_score:
            results.append(result)

    results.sort(
        key=lambda result: result.score,
        reverse=True,
    )

    return tuple(results)