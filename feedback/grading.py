from dataclasses import dataclass

from specimens.fit_rules import FitClass


@dataclass(frozen=True)
class GradeDecision:
    release_id: int
    revision_id: int
    submitted: FitClass
    expected: FitClass
    correct: bool


def grade_answer(release, candidate, submitted):
    expected = candidate.measurement.fit
    return GradeDecision(release.id, candidate.revision_id, submitted, expected, submitted == expected)
