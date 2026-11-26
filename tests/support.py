import unittest
from contextlib import closing
from dataclasses import dataclass
from functools import cached_property
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from workbench.application import build_server
from workbench.storage import open_database


@dataclass(frozen=True)
class Form:
    method: str
    action: str
    fields: dict[str, str]


class _Markup(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.forms = []
        self.values = {}
        self.links = []
        self.text = []
        self._form = None
        self._field = None

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == 'form':
            self._form = Form(attrs.get('method', 'get'), attrs.get('action', ''), {})
        if tag == 'input' and self._form is not None and attrs.get('type') == 'hidden':
            self._form.fields[attrs['name']] = attrs.get('value', '')
        if tag == 'a' and 'href' in attrs:
            self.links.append(attrs['href'])
        if 'id' in attrs and tag in {'dd', 'output', 'p'}:
            self._field = (tag, attrs['id'], [])

    def handle_data(self, data):
        if data.strip():
            self.text.append(data.strip())
        if self._field is not None:
            self._field[2].append(data)

    def handle_endtag(self, tag):
        if tag == 'form' and self._form is not None:
            self.forms.append(self._form)
            self._form = None
        if self._field is not None and tag == self._field[0]:
            _, name, parts = self._field
            self.values[name] = ''.join(parts).strip()
            self._field = None


@dataclass(frozen=True)
class Page:
    status: int
    body: str

    @cached_property
    def markup(self):
        parser = _Markup()
        parser.feed(self.body)
        parser.close()
        return parser

    @property
    def text(self):
        return ' '.join(self.markup.text)

    def value(self, element_id):
        return self.markup.values[element_id]

    def form(self, action, **matching_fields):
        for form in self.markup.forms:
            if form.method == 'post' and form.action == action and all(
                form.fields.get(name) == value for name, value in matching_fields.items()
            ):
                return form
        raise AssertionError(f'Missing POST form {action} {matching_fields} in {self.text}')


class Browser:
    def __init__(self, port):
        self.origin = f'http://127.0.0.1:{port}'

    def request(self, path, fields=None):
        data = None if fields is None else urlencode(fields).encode('ascii')
        request = Request(self.origin + path, data=data)
        try:
            response = urlopen(request, timeout=10)
        except HTTPError as error:
            response = error
        with response:
            return Page(response.status, response.read().decode('utf-8'))

    def get(self, path):
        return self.request(path)

    def submit(self, form, **fields):
        return self.request(form.action, {**form.fields, **fields})


def require_status(page, expected):
    if page.status != expected:
        raise AssertionError(f'Expected HTTP {expected}, got {page.status}: {page.text}')
    return page


class Classroom:
    def __init__(self, database):
        self.database = database

    def __enter__(self):
        self.server = build_server(self.database, port=0)
        self.browser = Browser(self.server.server_port)
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *exception):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def restart(self):
        self.__exit__()
        self.__enter__()

    def connect(self):
        return closing(open_database(self.database))

    def scalar(self, sql, *parameters):
        with self.connect() as connection:
            return connection.execute(sql, parameters).fetchone()[0]

    def measure(self, specimen_id, inner_width, insert_width, lower, upper):
        path = f'/specimens/{specimen_id}/measurements'
        form = self.browser.get(path).form(path)
        page = require_status(self.browser.submit(form, inner_width=inner_width, insert_width=insert_width,
                                                  lower=lower, upper=upper), 201)
        return int(page.value('revision-id'))

    def save_draft(self, lesson_id, candidates, cards, facts, *, form=None, title='接合辨识', hint_mode=None):
        if form is None:
            form = self.browser.get('/lessons/new').form('/lessons')
        candidate_lines = '\n'.join(f'{specimen_id} {revision_id}' for specimen_id, revision_id in candidates.items())
        extra = {} if hint_mode is None else {'hint_mode': hint_mode}
        response = self.browser.submit(form, lesson_id=lesson_id, title=title, candidates=candidate_lines,
                                       cards=cards, facts=facts, **extra)
        return int(require_status(response, 201).value('draft-id'))

    def release(self, lesson_id, draft_id):
        proof = require_status(self.browser.get(f'/lessons/{lesson_id}/proof?draft_id={draft_id}'), 200)
        response = self.browser.submit(proof.form(f'/lessons/{lesson_id}/release'))
        return int(require_status(response, 201).value('release-id'))

    def open(self, release_id, specimen_id):
        form = self.browser.get(f'/practice?release_id={release_id}').form('/practice')
        response = self.browser.submit(form, release_id=release_id, specimen_id=specimen_id)
        return int(require_status(response, 201).value('practice-id'))

    def prepare_pair(self):
        revisions = {'A': self.measure('A', 12, 10, 1, 2), 'B': self.measure('B', 15, 12, 1, 2)}
        draft = self.save_draft('joinery', revisions, 'gap 间隙事实\nwidth 内宽事实',
                                'A gap gap 2\nB gap gap 3\nA width inner_width 12\nB width inner_width 15')
        return self.release('joinery', draft), revisions

    def learner_page(self, practice_id):
        return require_status(self.browser.get(f'/practice/{practice_id}'), 200)

    def hint_form(self, practice_id, card_id):
        return self.learner_page(practice_id).form(f'/practice/{practice_id}/hint', card_id=card_id)

    def answer_form(self, practice_id):
        return self.learner_page(practice_id).form(f'/practice/{practice_id}/answer')

    def hint(self, practice_id, card_id):
        return require_status(self.browser.submit(self.hint_form(practice_id, card_id)), 200)

    def answer(self, practice_id, choice):
        return require_status(self.browser.submit(self.answer_form(practice_id), choice=choice), 200)

    def review(self, practice_id):
        return require_status(self.browser.get(f'/reviews/{practice_id}'), 200)


class WorkbenchTestCase(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.site = self.enterContext(Classroom(Path(directory) / 'workbench.sqlite3'))

    @property
    def browser(self):
        return self.site.browser
