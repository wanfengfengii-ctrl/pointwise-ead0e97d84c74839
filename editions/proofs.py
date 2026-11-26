from dataclasses import dataclass

from editions.drafts import LessonDraft, get_draft, get_latest_draft
from editions.fact_checks import InvalidFact, VerifiedFact, verify_fact
from specimens.revisions import MeasurementRevision, get_revision


class UnknownDraft(LookupError):
    pass


class IncompleteDraft(ValueError):
    def __init__(self, draft_id, message):
        super().__init__(message)
        self.draft_id = draft_id


@dataclass(frozen=True)
class CandidateProof:
    revision: MeasurementRevision
    facts: tuple[VerifiedFact, ...]


@dataclass(frozen=True)
class LessonProof:
    draft: LessonDraft
    candidates: tuple[CandidateProof, ...]


def _index_claims(draft):
    specimen_ids = {candidate.specimen_id for candidate in draft.candidates}
    card_ids = {card.id for card in draft.cards}
    if not specimen_ids or not card_ids:
        raise IncompleteDraft(draft.id, '请配置至少一个候选试件和一张提示卡。')
    if len(specimen_ids) != len(draft.candidates) or len(card_ids) != len(draft.cards):
        raise IncompleteDraft(draft.id, '候选试件号及卡号在同一草稿中须各自唯一。')
    claims = {}
    for claim in draft.claims:
        key = (claim.specimen_id, claim.card_id)
        if claim.specimen_id not in specimen_ids or claim.card_id not in card_ids:
            raise IncompleteDraft(draft.id, f'试件 {claim.specimen_id} 的卡 {claim.card_id} 未在草稿中配置。')
        if key in claims:
            raise IncompleteDraft(draft.id, f'试件 {claim.specimen_id} 的卡 {claim.card_id} 有重复事实。')
        claims[key] = claim
    return claims


def _prove_candidate(connection, draft, candidate, claims):
    revision = get_revision(connection, candidate.revision_id)
    if revision is None or revision.specimen_id != candidate.specimen_id:
        raise IncompleteDraft(draft.id, f'试件 {candidate.specimen_id} 缺少归属于它的测量修订。')
    facts = []
    for card in draft.cards:
        claim = claims.get((candidate.specimen_id, card.id))
        if claim is None:
            raise IncompleteDraft(draft.id, f'试件 {candidate.specimen_id} 缺少卡 {card.id} 的事实。')
        try:
            facts.append(verify_fact(revision, claim))
        except InvalidFact as error:
            raise IncompleteDraft(draft.id, f'试件 {candidate.specimen_id} 的卡 {card.id}。{error}') from error
    return CandidateProof(revision, tuple(facts))


def build_proof(connection, lesson_id, draft_id=None):
    if draft_id is None:
        draft = get_latest_draft(connection, lesson_id)
    else:
        draft = get_draft(connection, lesson_id, draft_id)
    if draft is None:
        raise UnknownDraft('找不到该题目的草稿。')
    claims = _index_claims(draft)
    candidates = tuple(_prove_candidate(connection, draft, candidate, claims) for candidate in draft.candidates)
    return LessonProof(draft, candidates)
