import json
import sqlite3
from contextlib import contextmanager


def open_database(path):
    connection = sqlite3.connect(path, isolation_level=None, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys = ON')
    return connection


@contextmanager
def _transaction(connection, begin):
    connection.execute(begin)
    try:
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise


def read_transaction(connection):
    return _transaction(connection, 'BEGIN')


def write_transaction(connection):
    return _transaction(connection, 'BEGIN IMMEDIATE')


def initialize_schema(connection, installers):
    with write_transaction(connection):
        for install in installers:
            install(connection)
        connection.execute('''
            CREATE TABLE IF NOT EXISTS demo_seeds (
                name TEXT PRIMARY KEY NOT NULL,
                result TEXT NOT NULL
            )
        ''')


def seed_once(connection, name, populate):
    with write_transaction(connection):
        row = connection.execute('SELECT result FROM demo_seeds WHERE name = ?', (name,)).fetchone()
        if row is not None:
            return False, json.loads(row['result'])
        result = populate(connection)
        connection.execute('INSERT INTO demo_seeds (name, result) VALUES (?, ?)', (
            name, json.dumps(result, ensure_ascii=False, sort_keys=True),
        ))
        return True, result
