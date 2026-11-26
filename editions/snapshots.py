import json
from dataclasses import asdict, dataclass, replace

from specimens.fit_rules import FitClass
from specimens.measurements import Measurement


@dataclass(frozen=True)
class ReleasedCard:
    id: str
    label: str
    field: str
    value: int
    text: str


@dataclass(frozen=True)
class ReleasedCandidate:
    specimen_id: str
    revision_id: int
    measurement: Measurement
    cards: tuple[ReleasedCard, ...]


@dataclass(frozen=True)
class ReleasedLesson:
    id: int
    lesson_id: str
    draft_id: int
    title: str
    candidates: tuple[ReleasedCandidate, ...]
    hint_mode: str = 'plain'


def create_release_schema(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS releases (
            id INTEGER PRIMARY KEY,
            lesson_id TEXT NOT NULL,
            draft_id INTEGER NOT NULL REFERENCES lesson_drafts(id),
            title TEXT NOT NULL,
            candidates TEXT NOT NULL,
            hint_mode TEXT NOT NULL DEFAULT 'plain'
        )
    ''')
    columns = {row['name'] for row in connection.execute('PRAGMA table_info(releases)')}
    if 'hint_mode' not in columns:
        connection.execute("ALTER TABLE releases ADD COLUMN hint_mode TEXT NOT NULL DEFAULT 'plain'")


def save_release_snapshot(connection, snapshot):
    cards = json.dumps([asdict(candidate) for candidate in snapshot.candidates], ensure_ascii=False)
    cursor = connection.execute('''
        INSERT INTO releases (lesson_id, draft_id, title, candidates, hint_mode) VALUES (?, ?, ?, ?, ?)
    ''', (snapshot.lesson_id, snapshot.draft_id, snapshot.title, cards, snapshot.hint_mode))
    return replace(snapshot, id=cursor.lastrowid)


def _read_release(row):
    candidates = []
    for data in json.loads(row['candidates']):
        measurement = data['measurement']
        measurement['fit'] = FitClass(measurement['fit'])
        candidates.append(ReleasedCandidate(
            specimen_id=data['specimen_id'], revision_id=data['revision_id'],
            measurement=Measurement(**measurement),
            cards=tuple(ReleasedCard(**card) for card in data['cards']),
        ))
    try:
        hint_mode = row['hint_mode']
    except (IndexError, KeyError):
        hint_mode = 'plain'
    return ReleasedLesson(row['id'], row['lesson_id'], row['draft_id'], row['title'],
                          tuple(candidates), hint_mode or 'plain')


def get_release(connection, release_id):
    row = connection.execute('SELECT * FROM releases WHERE id = ?', (release_id,)).fetchone()
    return _read_release(row) if row else None


def list_release_choices(connection):
    rows = connection.execute('SELECT id, title FROM releases ORDER BY id DESC')
    return tuple((row['id'], row['title']) for row in rows)


def find_candidate(release, specimen_id):
    return next((candidate for candidate in release.candidates if candidate.specimen_id == specimen_id), None)


def find_card(candidate, card_id):
    return next((card for card in candidate.cards if card.id == card_id), None)


def require_released_candidate(connection, release_id, specimen_id):
    release = get_release(connection, release_id)
    if release is None:
        raise RuntimeError('已登记练习缺少原发行。')
    candidate = find_candidate(release, specimen_id)
    if candidate is None:
        raise RuntimeError('已登记练习缺少原发行中的实际候选。')
    return release, candidate
