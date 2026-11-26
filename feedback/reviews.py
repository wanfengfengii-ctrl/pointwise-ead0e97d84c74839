from dataclasses import dataclass

from editions.snapshots import ReleasedCandidate, ReleasedLesson, require_released_candidate
from feedback.grading import GradeDecision
from feedback.history import load_grade
from feedback.reasons import FitReason, build_fit_reason
from practice.records import FirstAnswer, HintReceipt, PracticeSession, get_first_answer, get_session, list_hint_receipts


class UnknownReview(LookupError):
    pass


@dataclass(frozen=True)
class ReviewRecord:
    session: PracticeSession
    release: ReleasedLesson
    candidate: ReleasedCandidate
    hints: tuple[HintReceipt, ...]
    answer: FirstAnswer | None
    decision: GradeDecision | None
    reason: FitReason | None


def read_review(connection, practice_id):
    session = get_session(connection, practice_id)
    if session is None:
        raise UnknownReview('找不到该练习的复盘记录。')
    release, candidate = require_released_candidate(connection, session.release_id, session.specimen_id)
    hints = list_hint_receipts(connection, session.id)
    answer = get_first_answer(connection, session.id)
    decision = load_grade(connection, session.id) if answer is not None else None
    if answer is not None and decision is None:
        raise RuntimeError('首次作答缺少判定。')
    reason = build_fit_reason(candidate) if decision is not None else None
    return ReviewRecord(session, release, candidate, hints, answer, decision, reason)
