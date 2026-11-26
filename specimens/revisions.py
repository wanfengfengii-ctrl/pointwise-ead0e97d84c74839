from dataclasses import dataclass

from specimens.catalog import ensure_specimen
from specimens.fit_rules import FitClass
from specimens.measurements import Measurement


@dataclass(frozen=True)
class MeasurementRevision:
    id: int
    specimen_id: str
    measurement: Measurement


def create_revision_schema(connection):
    # TEXT preserves exact signed millimetres across SQLite's integer boundary.
    connection.execute('''
        CREATE TABLE IF NOT EXISTS measurement_revisions (
            id INTEGER PRIMARY KEY,
            specimen_id TEXT NOT NULL REFERENCES specimens(id),
            inner_width TEXT NOT NULL,
            insert_width TEXT NOT NULL,
            lower TEXT NOT NULL,
            upper TEXT NOT NULL,
            gap TEXT NOT NULL,
            fit TEXT NOT NULL
        )
    ''')
    connection.execute('''
        CREATE INDEX IF NOT EXISTS measurement_by_specimen
        ON measurement_revisions (specimen_id, id DESC)
    ''')


def append_revision(connection, specimen_id, measurement):
    ensure_specimen(connection, specimen_id)
    row = connection.execute('''
        INSERT INTO measurement_revisions (specimen_id, inner_width, insert_width, lower, upper, gap, fit)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (
        specimen_id, str(measurement.inner_width), str(measurement.insert_width),
        str(measurement.lower), str(measurement.upper), str(measurement.gap), measurement.fit.value,
    ))
    return MeasurementRevision(row.lastrowid, specimen_id, measurement)


def _read_revision(row):
    return MeasurementRevision(row['id'], row['specimen_id'], Measurement(
        inner_width=int(row['inner_width']), insert_width=int(row['insert_width']),
        lower=int(row['lower']), upper=int(row['upper']), gap=int(row['gap']),
        fit=FitClass(row['fit']),
    ))


def get_revision(connection, revision_id):
    row = connection.execute('SELECT * FROM measurement_revisions WHERE id = ?', (revision_id,)).fetchone()
    return _read_revision(row) if row else None


def get_latest_revision(connection, specimen_id):
    row = connection.execute('''
        SELECT * FROM measurement_revisions WHERE specimen_id = ? ORDER BY id DESC LIMIT 1
    ''', (specimen_id,)).fetchone()
    return _read_revision(row) if row else None


def list_revisions(connection, specimen_id):
    rows = connection.execute('''
        SELECT * FROM measurement_revisions WHERE specimen_id = ? ORDER BY id DESC
    ''', (specimen_id,))
    return tuple(_read_revision(row) for row in rows)
