from dataclasses import dataclass

from specimens.fit_rules import FitClass, calculate_gap, classify_gap


class InvalidMeasurement(ValueError):
    pass


@dataclass(frozen=True)
class Measurement:
    inner_width: int
    insert_width: int
    lower: int
    upper: int
    gap: int
    fit: FitClass


def build_measurement(inner_width, insert_width, lower, upper):
    dimensions = (inner_width, insert_width, lower, upper)
    if any(type(value) is not int for value in dimensions):
        raise InvalidMeasurement('内宽、插片宽和区间端点都须填写整毫米。')
    if inner_width <= 0 or insert_width <= 0:
        raise InvalidMeasurement('内宽和插片宽须为正整数。')
    if lower > upper:
        raise InvalidMeasurement('允许间隙下限不能高于上限。')
    gap = calculate_gap(inner_width, insert_width)
    return Measurement(inner_width, insert_width, lower, upper, gap, classify_gap(gap, lower, upper))
