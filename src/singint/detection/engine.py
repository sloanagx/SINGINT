"""Integrated singing detection engine for SINGINT."""

from dataclasses import dataclass

from singint.detection.attribution import (
    ParticipantEvidence,
    all_fragments_contribute,
    select_eligible_participants,
)
from singint.detection.assembler import assemble_phrases
from singint.detection.catalog import ReferenceCatalog
from singint.detection.contextual_matcher import ContextualMatch
from singint.detection.distinctiveness import evaluate_distinctiveness
from singint.detection.evidence import (
    StandaloneEvidence,
    evaluate_standalone,
)
from singint.detection.models import ContextMessage
from singint.detection.policy import DetectionPolicy
from singint.detection.resolver import resolve_overlaps
from singint.detection.search import scored_candidates, search_catalog


@dataclass(frozen=True, slots=True)
class ContextualDetection:
    """Represent a qualifying contextual reference match."""

    contextual_match: ContextualMatch
    participants: tuple[ParticipantEvidence, ...]

    @property
    def is_collaborative(self) -> bool:
        """Determine whether multiple eligible authors contributed."""
        return len(self.participants) > 1


class DetectionEngine:
    """Coordinate reference searching and evidence evaluation."""

    def __init__(
        self,
        catalog: ReferenceCatalog,
        policy: DetectionPolicy | None = None,
    ) -> None:
        """Initialize the detection engine."""
        self.catalog = catalog
        self.policy = policy if policy is not None else DetectionPolicy()

    def detect_standalone(
        self,
        message: str,
    ) -> tuple[StandaloneEvidence, ...]:
        """Identify qualifying standalone singing evidence."""
        matches = search_catalog(
            message,
            self.catalog,
            minimum_score=self.policy.min_standalone_similarity,
        )

        detections: list[StandaloneEvidence] = []

        for match in matches:
            evidence = evaluate_standalone(
                message,
                match.candidate,
                self.policy,
            )

            if evidence.qualifies_as_standalone:
                detections.append(evidence)

        return tuple(detections)

    def detect_contextual(
        self,
        messages: tuple[ContextMessage, ...],
    ) -> tuple[ContextualDetection, ...]:
        """Identify qualifying evidence across consecutive messages."""
        if len(messages) < 2:
            return ()

        # Assemble once per message and preserve candidate order for tied scores.
        hits: list[tuple[int, ContextualMatch]] = []
        for phrase in assemble_phrases(messages, self.policy):
            for index, match in scored_candidates(
                phrase.text, self.catalog, self.policy.min_contextual_similarity
            ):
                hits.append((index, ContextualMatch(phrase, match)))
        hits.sort(key=lambda hit: (hit[0], -hit[1].match.score))

        validated_matches = tuple(
            match
            for _, match in hits
            if all_fragments_contribute(match, self.policy)
        )

        resolved = resolve_overlaps(
            validated_matches,
            self.policy,
        )

        detections: list[ContextualDetection] = []

        for match in resolved:
            distinctiveness = evaluate_distinctiveness(
                match.phrase.text,
                self.policy,
            )

            if not distinctiveness.meets_requirements:
                continue

            participants = select_eligible_participants(
                match,
                self.policy,
            )

            if not participants:
                continue

            detections.append(
                ContextualDetection(
                    contextual_match=match,
                    participants=participants,
                )
            )

        return tuple(detections)
