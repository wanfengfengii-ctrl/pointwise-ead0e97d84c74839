from dataclasses import dataclass

from editions.snapshots import ReleasedCard, find_card, require_released_candidate
from practice.records import (
    HintReceipt, PracticeSession, append_hint_receipt, first_receipt_for_card, get_first_answer,
    list_hint_receipts, require_session,
)


class UnknownHint(LookupError):
    pass


class CardClosed(LookupError):
    """A blind practice refuses an undrawn card once the first answer is fixed."""


@dataclass(frozen=True)
class HintResult:
    session: PracticeSession
    card: ReleasedCard
    receipt: HintReceipt
    history: tuple[HintReceipt, ...]


def receive_hint(connection, practice_id, card_id):
    session = require_session(connection, practice_id)
    release, candidate = require_released_candidate(connection, session.release_id, session.specimen_id)
    card = find_card(candidate, card_id)
    if card is None:
        raise UnknownHint('这份发行版没有该提示卡。')
    if release.hint_mode == 'blind':
        return _receive_blind_hint(connection, session, card)
    receipt = append_hint_receipt(connection, session.id, card.id, card.text)
    return HintResult(session, card, receipt, list_hint_receipts(connection, session.id))


def _receive_blind_hint(connection, session, card):
    history = list_hint_receipts(connection, session.id)
    first = first_receipt_for_card(history, card.id)
    if first is not None:
        return HintResult(session, card, first, history)
    if get_first_answer(connection, session.id) is not None:
        raise CardClosed('首次作答之后不再实发尚未领取的卡。')
    receipt = append_hint_receipt(connection, session.id, card.id, card.text)
    return HintResult(session, card, receipt, list_hint_receipts(connection, session.id))
