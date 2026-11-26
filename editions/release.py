from editions.proofs import build_proof
from editions.snapshots import ReleasedCandidate, ReleasedCard, ReleasedLesson, save_release_snapshot


def build_release_snapshot(proof):
    labels = {card.id: card.label for card in proof.draft.cards}
    candidates = tuple(
        ReleasedCandidate(
            specimen_id=candidate.revision.specimen_id,
            revision_id=candidate.revision.id,
            measurement=candidate.revision.measurement,
            cards=tuple(
                ReleasedCard(fact.card_id, labels[fact.card_id], fact.field, fact.value, fact.text)
                for fact in candidate.sends
            ),
        )
        for candidate in proof.candidates
    )
    return ReleasedLesson(0, proof.draft.lesson_id, proof.draft.id, proof.draft.title, candidates,
                          proof.draft.hint_mode)


def release_lesson(connection, lesson_id, draft_id):
    proof = build_proof(connection, lesson_id, draft_id)
    return save_release_snapshot(connection, build_release_snapshot(proof))
