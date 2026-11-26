from dataclasses import dataclass

from editions.snapshots import require_released_candidate
from feedback.grading import GradeDecision, grade_answer
from feedback.history import load_grade, store_grade
from feedback.reasons import FitReason, build_fit_reason
from practice.records import FirstAnswer, PracticeSession, get_first_answer, insert_first_answer, require_session
from specimens.fit_rules import FitClass


class InvalidAnswer(ValueError):
    pass


@dataclass(frozen=True)
class AnswerResult:
    session: PracticeSession
    answer: FirstAnswer
    decision: GradeDecision
    reason: FitReason


def read_answer_result(connection, session):
    answer = get_first_answer(connection, session.id)
    if answer is None:
        return None
    decision = load_grade(connection, session.id)
    if decision is None:
        raise RuntimeError('首次作答缺少判定。')
    _, candidate = require_released_candidate(connection, session.release_id, session.specimen_id)
    return AnswerResult(session, answer, decision, build_fit_reason(candidate))


def submit_answer(connection, practice_id, choice):
    session = require_session(connection, practice_id)
    try:
        choice = FitClass(choice)
    except ValueError as error:
        raise InvalidAnswer('请选择低于区间、区间内或高于区间。') from error
    existing = read_answer_result(connection, session)
    if existing is not None:
        return existing
    release, candidate = require_released_candidate(connection, session.release_id, session.specimen_id)
    decision = grade_answer(release, candidate, choice)
    answer = insert_first_answer(connection, session.id, choice)
    store_grade(connection, session.id, decision)
    return AnswerResult(session, answer, decision, build_fit_reason(candidate))
