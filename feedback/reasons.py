from dataclasses import dataclass

from specimens.fit_rules import FitClass
from specimens.measurements import Measurement


@dataclass(frozen=True)
class FitReason:
    revision_id: int
    measurement: Measurement
    relation: str


def build_fit_reason(candidate):
    measurement = candidate.measurement
    if measurement.fit is FitClass.BELOW:
        relation = '低于下限'
    elif measurement.fit is FitClass.ABOVE:
        relation = '高于上限'
    elif measurement.gap == measurement.lower == measurement.upper:
        relation = '等于重合的上下界'
    elif measurement.gap == measurement.lower:
        relation = '等于下界'
    elif measurement.gap == measurement.upper:
        relation = '等于上界'
    else:
        relation = '位于上下界之间'
    return FitReason(candidate.revision_id, measurement, relation)


def format_fit_reason(reason):
    measurement = reason.measurement
    return (
        f'内宽 {measurement.inner_width} 毫米 − 插片宽 {measurement.insert_width} 毫米 '
        f'= 间隙 {measurement.gap} 毫米。允许区间 [{measurement.lower}, {measurement.upper}] 毫米，'
        f'间隙{reason.relation}，结论为{measurement.fit.label}。'
    )
