import re

from specimens.measurements import InvalidMeasurement, build_measurement


MEASUREMENT_FIELDS = (
    ('inner_width', '内宽'), ('insert_width', '插片宽'),
    ('lower', '允许间隙下限'), ('upper', '允许间隙上限'),
)


def measurement_form_values(form):
    return {name: form.get(name, '') for name, _ in MEASUREMENT_FIELDS}


def parse_measurement_form(form):
    parsed = {}
    for name, label in MEASUREMENT_FIELDS:
        raw = form.get(name, '').strip()
        if not re.fullmatch(r'[+-]?[0-9]+', raw):
            raise InvalidMeasurement(f'{label}须填写整毫米。')
        try:
            parsed[name] = int(raw)
        except ValueError as error:
            raise InvalidMeasurement(f'{label}超出可读取的整数长度。') from error
    return build_measurement(**parsed)


def measurement_summary(revision):
    fit = revision.measurement
    return (
        f'内宽 {fit.inner_width} 毫米，插片宽 {fit.insert_width} 毫米，'
        f'允许区间 [{fit.lower}, {fit.upper}] 毫米，间隙 {fit.gap} 毫米，{fit.fit.label}。'
    )
