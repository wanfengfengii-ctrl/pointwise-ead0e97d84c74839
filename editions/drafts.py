import json
from dataclasses import asdict, dataclass

from editions.fact_checks import FactClaim


HINT_MODES = ('plain', 'blind')


@dataclass(frozen=True)
class DraftCandidate:
    specimen_id: str
    revision_id: int


@dataclass(frozen=True)
class DraftCard:
    id: str
    label: str


@dataclass(frozen=True)
class LessonDraft:
    id: int
    lesson_id: str
    title: str
    candidates: tuple[DraftCandidate, ...]
    cards: tuple[DraftCard, ...]
    claims: tuple[FactClaim, ...]
    hint_mode: str = 'plain'


def create_draft_schema(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS lesson_drafts (
            id INTEGER PRIMARY KEY,
            lesson_id TEXT NOT NULL,
            title TEXT NOT NULL,
            configuration TEXT NOT NULL
        )
    ''')
    connection.execute('''
        CREATE INDEX IF NOT EXISTS draft_by_lesson ON lesson_drafts (lesson_id, id DESC)
    ''')


def save_draft(connection, lesson_id, title, candidates, cards, claims, hint_mode='plain'):
    candidates, cards, claims = tuple(candidates), tuple(cards), tuple(claims)
    if hint_mode not in HINT_MODES:
        hint_mode = 'plain'
    configuration = json.dumps({
        'hint_mode': hint_mode,
        'candidates': [asdict(candidate) for candidate in candidates],
        'cards': [asdict(card) for card in cards],
        'claims': [asdict(claim) for claim in claims],
    }, ensure_ascii=False)
    cursor = connection.execute('''
        INSERT INTO lesson_drafts (lesson_id, title, configuration) VALUES (?, ?, ?)
    ''', (lesson_id, title, configuration))
    return LessonDraft(cursor.lastrowid, lesson_id, title, candidates, cards, claims, hint_mode)


def _read_draft(row):
    configuration = json.loads(row['configuration'])
    return LessonDraft(
        row['id'], row['lesson_id'], row['title'],
        tuple(DraftCandidate(**data) for data in configuration['candidates']),
        tuple(DraftCard(**data) for data in configuration['cards']),
        tuple(FactClaim(**data) for data in configuration['claims']),
        configuration.get('hint_mode', 'plain'),
    )


def get_draft(connection, lesson_id, draft_id):
    row = connection.execute('''
        SELECT * FROM lesson_drafts WHERE lesson_id = ? AND id = ?
    ''', (lesson_id, draft_id)).fetchone()
    return _read_draft(row) if row else None


def get_latest_draft(connection, lesson_id):
    row = connection.execute('''
        SELECT * FROM lesson_drafts WHERE lesson_id = ? ORDER BY id DESC LIMIT 1
    ''', (lesson_id,)).fetchone()
    return _read_draft(row) if row else None


def list_latest_drafts(connection):
    rows = connection.execute('''
        SELECT * FROM lesson_drafts
        WHERE id IN (SELECT MAX(id) FROM lesson_drafts GROUP BY lesson_id)
        ORDER BY lesson_id
    ''')
    return tuple(_read_draft(row) for row in rows)
