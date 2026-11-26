from dataclasses import dataclass


FACT_LABELS = {
    'inner_width': '内宽', 'insert_width': '插片宽', 'lower': '允许间隙下限',
    'upper': '允许间隙上限', 'gap': '间隙',
}


class InvalidFact(ValueError):
    pass


@dataclass(frozen=True)
class FactClaim:
    specimen_id: str
    card_id: str
    field: str
    value: int


@dataclass(frozen=True)
class VerifiedFact:
    card_id: str
    field: str
    value: int
    text: str


def verify_fact(revision, claim):
    if revision.specimen_id != claim.specimen_id:
        raise InvalidFact('事实与所选试件修订不属于同一试件。')
    label = FACT_LABELS.get(claim.field)
    if label is None or type(claim.value) is not int:
        raise InvalidFact('提示须选用支持的测量字段和整毫米值。')
    actual = getattr(revision.measurement, claim.field)
    if claim.value != actual:
        raise InvalidFact(f'{label}标为 {claim.value} 毫米，所选测量修订为 {actual} 毫米。')
    return VerifiedFact(claim.card_id, claim.field, actual, f'{label}为 {actual} 毫米')
