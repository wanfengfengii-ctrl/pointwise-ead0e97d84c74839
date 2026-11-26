import argparse
import json
import re
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

from editions.drafts import DraftCandidate, DraftCard, create_draft_schema, save_draft
from editions.fact_checks import FactClaim
from editions.release import release_lesson
from editions.snapshots import create_release_schema
from feedback.history import create_grade_schema
from practice.records import create_practice_schema
from specimens.catalog import create_specimen_schema
from specimens.measurements import build_measurement
from specimens.revisions import append_revision, create_revision_schema
from workbench import learner_pages, review_pages, teacher_pages
from workbench.navigation import PageResponse, entity_id, error_page
from workbench.storage import initialize_schema, open_database, read_transaction, seed_once, write_transaction


_SCHEMA = (
    create_specimen_schema, create_revision_schema, create_draft_schema,
    create_release_schema, create_practice_schema, create_grade_schema,
)
_ASSETS = Path(__file__).resolve().parent
_MAX_FORM_SIZE = 128 * 1024


def initialize_workbench(database):
    with closing(open_database(database)) as connection:
        initialize_schema(connection, _SCHEMA)


def _populate_demo(connection, data):
    revisions = {}
    for item in data['measurements']:
        specimen_id = item['specimen_id']
        measurement = build_measurement(item['inner_width'], item['insert_width'], item['lower'], item['upper'])
        revisions[specimen_id] = append_revision(connection, specimen_id, measurement).id
    candidates = [DraftCandidate(specimen_id, revision_id) for specimen_id, revision_id in revisions.items()]
    cards = [DraftCard(**card) for card in data['cards']]
    claims = [FactClaim(**claim) for claim in data['facts']]
    draft = save_draft(connection, data['lesson_id'], data['title'], candidates, cards, claims)
    release = release_lesson(connection, draft.lesson_id, draft.id)
    return {'lesson_id': draft.lesson_id, 'draft_id': draft.id, 'release_id': release.id, 'revisions': revisions}


def load_demo(database):
    initialize_workbench(database)
    with (_ASSETS.parent / 'samples' / 'classroom.json').open(encoding='utf-8') as source:
        data = json.load(source)
    with closing(open_database(database)) as connection:
        return seed_once(connection, 'classroom-v1', lambda db: _populate_demo(db, data))


def _fields(encoded):
    if re.search(r'%(?![0-9A-Fa-f]{2})', encoded):
        raise ValueError('字段编码无效。')
    result = {}
    for key, value in parse_qsl(encoded, keep_blank_values=True, encoding='utf-8', errors='strict'):
        if key in result:
            raise ValueError('字段重复。')
        result[key] = value
    return result


def _optional_id(query, name):
    return entity_id(query[name]) if name in query else None


def _route(connection, method, path, query, form):
    match method, path:
        case 'GET', []:
            return teacher_pages.show_teacher_home(connection)
        case 'GET', ['assets', 'style.css']:
            return PageResponse(200, (_ASSETS / 'style.css').read_text(encoding='utf-8'), 'text/css; charset=utf-8')
        case 'GET', ['specimens', 'new']:
            return teacher_pages.show_measurement_form(connection)
        case 'POST', ['specimens']:
            return teacher_pages.submit_measurement(connection, form)
        case 'GET', ['specimens', specimen_id, 'measurements']:
            return teacher_pages.show_measurement_form(connection, specimen_id)
        case 'POST', ['specimens', specimen_id, 'measurements']:
            return teacher_pages.submit_measurement(connection, form, specimen_id)
        case 'GET', ['lessons', 'new']:
            return teacher_pages.show_draft_form(connection)
        case 'POST', ['lessons']:
            return teacher_pages.submit_draft_form(connection, form)
        case 'GET', ['lessons', lesson_id, 'draft']:
            return teacher_pages.show_draft_form(connection, lesson_id, _optional_id(query, 'draft_id'))
        case 'POST', ['lessons', lesson_id, 'draft']:
            return teacher_pages.submit_draft_form(connection, form, lesson_id)
        case 'GET', ['lessons', lesson_id, 'proof']:
            return teacher_pages.show_lesson_proof(connection, lesson_id, _optional_id(query, 'draft_id'))
        case 'POST', ['lessons', lesson_id, 'release']:
            return teacher_pages.submit_release(connection, lesson_id, form)
        case 'GET', ['releases', release_id]:
            return teacher_pages.show_release(connection, entity_id(release_id))
        case 'GET', ['practice']:
            return teacher_pages.show_open_form(connection, _optional_id(query, 'release_id'))
        case 'POST', ['practice']:
            return teacher_pages.submit_open_practice(connection, form)
        case 'GET', ['practice', practice_id]:
            return learner_pages.show_practice(connection, entity_id(practice_id))
        case 'POST', ['practice', practice_id, 'hint']:
            return learner_pages.submit_hint_form(connection, entity_id(practice_id), form)
        case 'POST', ['practice', practice_id, 'answer']:
            return learner_pages.submit_answer_form(connection, entity_id(practice_id), form)
        case 'GET', ['reviews']:
            return review_pages.show_review(connection, entity_id(query.get('practice_id', '')))
        case 'GET', ['reviews', practice_id]:
            return review_pages.show_review(connection, entity_id(practice_id))
        case _:
            return error_page(404, '找不到该页面。')


def dispatch_request(connection, method, target, form=None):
    try:
        url = urlsplit(target)
        if not url.path.startswith('/') or url.netloc or url.scheme:
            return error_page(400, '请求路径无效。')
        path = [] if url.path == '/' else [unquote(segment, errors='strict') for segment in url.path[1:].split('/')]
        query = _fields(url.query)
    except (ValueError, UnicodeError):
        return error_page(400, '请求路径或查询字段无效。')
    transaction = write_transaction if method == 'POST' else read_transaction
    with transaction(connection):
        response = _route(connection, method, path, query, {} if form is None else form)
    return response


def build_server(database, host='127.0.0.1', port=8000):
    initialize_workbench(database)

    class Handler(BaseHTTPRequestHandler):
        def _send(self, response):
            body = response.body.encode('utf-8')
            self.send_response(response.status)
            self.send_header('Content-Type', response.content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def _page(self, method, form=None):
            learner = self.path.startswith('/practice/')
            try:
                with closing(open_database(database)) as connection:
                    response = dispatch_request(connection, method, self.path, form)
            except (sqlite3.Error, RuntimeError) as error:
                self.log_error('Workbench operation failed (%s)', type(error).__name__)
                response = error_page(500, '本次办理未完成，请重试。', teacher=not learner)
            self._send(response)

        def do_GET(self):
            self._page('GET')

        def do_POST(self):
            learner = self.path.startswith('/practice/')
            if self.headers.get_content_type() != 'application/x-www-form-urlencoded':
                self._send(error_page(415, '请使用工作台表单提交。', teacher=not learner))
                return
            length = self.headers.get('Content-Length', '')
            if not length.isascii() or not length.isdecimal() or len(length) > 12:
                self._send(error_page(400, '表单长度无效。', teacher=not learner))
                return
            size = int(length)
            if size > _MAX_FORM_SIZE:
                self._send(error_page(413, '表单超过可接收长度。', teacher=not learner))
                return
            try:
                payload = self.rfile.read(size)
                if len(payload) != size:
                    raise ValueError('表单未传完整。')
                form = _fields(payload.decode('utf-8'))
            except (ValueError, UnicodeError):
                self._send(error_page(400, '表单编码、长度或字段无效。', teacher=not learner))
                return
            self._page('POST', form)

        def log_request(self, code='-', size='-'):
            pass

    return ThreadingHTTPServer((host, port), Handler)


def main(argv=None):
    parser = argparse.ArgumentParser(description='社区木作接合辨识练习台')
    commands = parser.add_subparsers(dest='command', required=True)
    serve = commands.add_parser('serve', help='启动本机工作台')
    serve.add_argument('--db', required=True, type=Path)
    serve.add_argument('--port', type=int, default=8000)
    seed = commands.add_parser('init-demo', help='一次性初始化课堂样例')
    seed.add_argument('--db', required=True, type=Path)
    args = parser.parse_args(argv)
    if args.command == 'init-demo':
        created, result = load_demo(args.db)
        print(json.dumps({'created': created, **result}, ensure_ascii=False, sort_keys=True))
        return 0
    with build_server(args.db, port=args.port) as server:
        print(f'教师工作台 http://127.0.0.1:{server.server_port}/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return 0
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
