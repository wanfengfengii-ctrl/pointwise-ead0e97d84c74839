import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Specimen:
    id: str


class InvalidSpecimen(ValueError):
    pass


def valid_code(value):
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', value) is not None


def create_specimen_schema(connection):
    connection.execute('CREATE TABLE IF NOT EXISTS specimens (id TEXT PRIMARY KEY NOT NULL)')


def ensure_specimen(connection, specimen_id):
    if not valid_code(specimen_id):
        raise InvalidSpecimen('试件号须以字母或数字开头，仅可含字母、数字、下划线和短横线。')
    connection.execute('INSERT INTO specimens (id) VALUES (?) ON CONFLICT (id) DO NOTHING', (specimen_id,))
    return Specimen(specimen_id)


def get_specimen(connection, specimen_id):
    row = connection.execute('SELECT id FROM specimens WHERE id = ?', (specimen_id,)).fetchone()
    return Specimen(row['id']) if row else None


def list_specimens(connection):
    rows = connection.execute('SELECT id FROM specimens ORDER BY id')
    return tuple(Specimen(row['id']) for row in rows)
