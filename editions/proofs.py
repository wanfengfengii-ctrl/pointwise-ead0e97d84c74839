from dataclasses import dataclass, replace
from functools import lru_cache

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
class CardProof:
    card_id: str
    facts: tuple[VerifiedFact, ...]


@dataclass(frozen=True)
class CandidateProof:
    revision: MeasurementRevision
    cards: tuple[CardProof, ...] = ()
    sends: tuple[VerifiedFact, ...] = ()


@dataclass(frozen=True)
class LessonProof:
    draft: LessonDraft
    candidates: tuple[CandidateProof, ...]

    @property
    def hint_mode(self):
        return self.draft.hint_mode


BLIND_PREFIX_ERROR = (
    '保留答案模式下，存在仅凭可见提示即可确定接合分类的候选前缀，请调整事实或候选取舍。'
)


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
        if draft.hint_mode != 'blind' and key in claims:
            raise IncompleteDraft(draft.id, f'试件 {claim.specimen_id} 的卡 {claim.card_id} 有重复事实。')
        claims.setdefault(key, []).append(claim)
    return claims


def _prove_candidate(draft, candidate, claims):
    entries = []
    for card in draft.cards:
        group = claims.get((candidate.revision.specimen_id, card.id))
        if not group:
            raise IncompleteDraft(
                draft.id, f'试件 {candidate.revision.specimen_id} 缺少卡 {card.id} 的事实。')
        if draft.hint_mode != 'blind' and len(group) != 1:
            raise IncompleteDraft(
                draft.id, f'试件 {candidate.revision.specimen_id} 的卡 {card.id} 有重复事实。')
        facts, texts = [], set()
        for claim in group:
            try:
                fact = verify_fact(candidate.revision, claim)
            except InvalidFact as error:
                raise IncompleteDraft(
                    draft.id, f'试件 {candidate.revision.specimen_id} 的卡 {card.id}。{error}') from error
            if fact.text not in texts:
                texts.add(fact.text)
                facts.append(fact)
        entries.append(CardProof(card.id, tuple(facts)))
    return CandidateProof(candidate.revision, tuple(entries), ())


def _choose_sends(draft, candidates):
    """Choose one true hint per candidate and card so every visible prefix stays ambiguous.

    Candidates answer a prefix identically only when each card emits the same text for
    both.  A version is publishable exactly when the candidates split into blocks that
    share one verified text on every card and cover at least two fit classes.  Merging
    two such blocks preserves common texts and cannot reduce a class count, so finding
    such a partition is sufficient and necessary.  Checks cover every call order: a
    prefix is a set of cards, and all orders sharing that set see the same prefix.
    """
    card_ids = [card.id for card in draft.cards]
    fits = [candidate.revision.measurement.fit for candidate in candidates]
    texts = {(index, card.card_id): card.facts
             for index, candidate in enumerate(candidates) for card in candidate.cards}
    count = len(candidates)
    if count > 12:
        raise IncompleteDraft(draft.id, '保留答案模式一次最多核对 12 个候选试件。')

    @lru_cache(maxsize=None)
    def common(mask):
        members = [index for index in range(count) if mask & (1 << index)]
        if len({fits[index] for index in members}) < 2:
            return None
        chosen = []
        for card_id in card_ids:
            for fact in texts[members[0], card_id]:
                if all(any(other.text == fact.text for other in texts[member, card_id])
                       for member in members):
                    chosen.append(fact)
                    break
            else:
                return None
        return tuple(chosen)

    @lru_cache(maxsize=None)
    def cover(mask):
        if mask == 0:
            return ()
        lowest = mask & -mask
        rest = mask ^ lowest
        subset = rest
        while True:
            block = subset | lowest
            chosen = common(block)
            if chosen is not None:
                tail = cover(mask ^ block)
                if tail is not None:
                    return ((block, chosen),) + tail
            if subset == 0:
                break
            subset = (subset - 1) & rest
        return None

    solution = cover((1 << count) - 1)
    if solution is None:
        raise IncompleteDraft(draft.id, BLIND_PREFIX_ERROR)
    sends = [()] * count
    for block, chosen in solution:
        for index in range(count):
            if block & (1 << index):
                sends[index] = chosen
    return tuple(sends)


def build_proof(connection, lesson_id, draft_id=None):
    if draft_id is None:
        draft = get_latest_draft(connection, lesson_id)
    else:
        draft = get_draft(connection, lesson_id, draft_id)
    if draft is None:
        raise UnknownDraft('找不到该题目的草稿。')
    claims = _index_claims(draft)
    candidates = []
    for entry in draft.candidates:
        revision = get_revision(connection, entry.revision_id)
        if revision is None or revision.specimen_id != entry.specimen_id:
            raise IncompleteDraft(draft.id, f'试件 {entry.specimen_id} 缺少归属于它的测量修订。')
        proven = _prove_candidate(draft, CandidateProof(revision), claims)
        candidates.append(replace(proven, revision=revision))
    if draft.hint_mode == 'blind':
        sends = _choose_sends(draft, candidates)
    else:
        sends = tuple(tuple(card.facts[0] for card in candidate.cards) for candidate in candidates)
    return LessonProof(draft, tuple(replace(candidate, sends=chosen)
                                    for candidate, chosen in zip(candidates, sends)))
