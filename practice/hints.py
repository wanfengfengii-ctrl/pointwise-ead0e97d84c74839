from dataclasses import dataclass

from editions.snapshots import ReleasedCard, find_card, require_released_candidate
from practice.records import HintReceipt, PracticeSession, append_hint_receipt, list_hint_receipts, require_session


class UnknownHint(LookupError):
    pass


@dataclass(frozen=True)
class HintResult:
    session: PracticeSession
    card: ReleasedCard
    receipt: HintReceipt
    history: tuple[HintReceipt, ...]


def receive_hint(connection, practice_id, card_id):
    session = require_session(connection, practice_id)
    _, candidate = require_released_candidate(connection, session.release_id, session.specimen_id)
    card = find_card(candidate, card_id)
    if card is None:
        raise UnknownHint('这份发行版没有该提示卡。')
    receipt = append_hint_receipt(connection, session.id, card.id, card.text)
    return HintResult(session, card, receipt, list_hint_receipts(connection, session.id))
