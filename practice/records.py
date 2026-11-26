from dataclasses import dataclass

from specimens.fit_rules import FitClass


class UnknownPractice(LookupError):
    pass


@dataclass(frozen=True)
class PracticeSession:
    id: int
    release_id: int
    specimen_id: str


@dataclass(frozen=True)
class HintReceipt:
    id: int
    practice_id: int
    card_id: str
    text: str


@dataclass(frozen=True)
class FirstAnswer:
    practice_id: int
    choice: FitClass


def create_practice_schema(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS practice_sessions (
            id INTEGER PRIMARY KEY,
            release_id INTEGER NOT NULL REFERENCES releases(id),
            specimen_id TEXT NOT NULL REFERENCES specimens(id)
        )
    ''')
    connection.execute('''
        CREATE TABLE IF NOT EXISTS hint_receipts (
            id INTEGER PRIMARY KEY,
            practice_id INTEGER NOT NULL REFERENCES practice_sessions(id),
            card_id TEXT NOT NULL,
            text TEXT NOT NULL
        )
    ''')
    connection.execute('''
        CREATE INDEX IF NOT EXISTS hint_receipt_order ON hint_receipts (practice_id, id)
    ''')
    connection.execute('''
        CREATE TABLE IF NOT EXISTS first_answers (
            practice_id INTEGER PRIMARY KEY REFERENCES practice_sessions(id),
            choice TEXT NOT NULL
        )
    ''')


def insert_session(connection, release_id, specimen_id):
    cursor = connection.execute('''
        INSERT INTO practice_sessions (release_id, specimen_id) VALUES (?, ?)
    ''', (release_id, specimen_id))
    return PracticeSession(cursor.lastrowid, release_id, specimen_id)


def get_session(connection, practice_id):
    row = connection.execute('SELECT * FROM practice_sessions WHERE id = ?', (practice_id,)).fetchone()
    return PracticeSession(row['id'], row['release_id'], row['specimen_id']) if row else None


def require_session(connection, practice_id):
    session = get_session(connection, practice_id)
    if session is None:
        raise UnknownPractice('找不到该练习。')
    return session


def append_hint_receipt(connection, practice_id, card_id, text):
    cursor = connection.execute('''
        INSERT INTO hint_receipts (practice_id, card_id, text) VALUES (?, ?, ?)
    ''', (practice_id, card_id, text))
    return HintReceipt(cursor.lastrowid, practice_id, card_id, text)


def list_hint_receipts(connection, practice_id):
    rows = connection.execute('''
        SELECT * FROM hint_receipts WHERE practice_id = ? ORDER BY id
    ''', (practice_id,))
    return tuple(HintReceipt(row['id'], row['practice_id'], row['card_id'], row['text']) for row in rows)


def first_receipt_for_card(history, card_id):
    return next((receipt for receipt in history if receipt.card_id == card_id), None)


def insert_first_answer(connection, practice_id, choice):
    connection.execute('INSERT INTO first_answers (practice_id, choice) VALUES (?, ?)', (practice_id, choice.value))
    return FirstAnswer(practice_id, choice)


def get_first_answer(connection, practice_id):
    row = connection.execute('SELECT choice FROM first_answers WHERE practice_id = ?', (practice_id,)).fetchone()
    return FirstAnswer(practice_id, FitClass(row['choice'])) if row else None
