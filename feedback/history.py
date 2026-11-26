from feedback.grading import GradeDecision
from specimens.fit_rules import FitClass


def create_grade_schema(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS grades (
            practice_id INTEGER PRIMARY KEY REFERENCES first_answers(practice_id),
            release_id INTEGER NOT NULL REFERENCES releases(id),
            revision_id INTEGER NOT NULL REFERENCES measurement_revisions(id),
            submitted TEXT NOT NULL,
            expected TEXT NOT NULL,
            correct INTEGER NOT NULL CHECK (correct IN (0, 1))
        )
    ''')


def store_grade(connection, practice_id, decision):
    connection.execute('''
        INSERT INTO grades (practice_id, release_id, revision_id, submitted, expected, correct)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (
        practice_id, decision.release_id, decision.revision_id,
        decision.submitted.value, decision.expected.value, int(decision.correct),
    ))
    return decision


def load_grade(connection, practice_id):
    row = connection.execute('SELECT * FROM grades WHERE practice_id = ?', (practice_id,)).fetchone()
    if row is None:
        return None
    return GradeDecision(
        row['release_id'], row['revision_id'], FitClass(row['submitted']),
        FitClass(row['expected']), bool(row['correct']),
    )
