from enum import StrEnum


class FitClass(StrEnum):
    BELOW = 'below'
    WITHIN = 'within'
    ABOVE = 'above'

    @property
    def label(self):
        return {
            FitClass.BELOW: '低于区间',
            FitClass.WITHIN: '区间内',
            FitClass.ABOVE: '高于区间',
        }[self]


def calculate_gap(inner_width, insert_width):
    return inner_width - insert_width


def classify_gap(gap, lower, upper):
    if gap < lower:
        return FitClass.BELOW
    if gap > upper:
        return FitClass.ABOVE
    return FitClass.WITHIN
