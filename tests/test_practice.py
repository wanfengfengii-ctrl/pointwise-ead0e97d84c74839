from feedback.history import load_grade
from practice.records import get_first_answer, list_hint_receipts
from tests.support import WorkbenchTestCase


class TestPractice(WorkbenchTestCase):
    def setUp(self):
        super().setUp()
        self.release, self.revisions = self.site.prepare_pair()

    def history(self, practice_id):
        with self.site.connect() as connection:
            return [(row.card_id, row.text) for row in list_hint_receipts(connection, practice_id)]

    def test_fact_hint(self):
        practice = self.site.open(self.release, 'B')
        initial = self.site.learner_page(practice)
        self.assertEqual(initial.value('release-id'), str(self.release))
        form = initial.form(f'/practice/{practice}/hint', card_id='gap')
        page = self.browser.submit(form)
        self.assertEqual(page.status, 200)
        self.assertEqual(page.value('hint-text'), '间隙为 3 毫米')
        self.assertIn('data-value="3"', page.body)
        self.assertIn('gap · 间隙为 3 毫米', page.text)
        self.assertNotIn('id="specimen-id"', page.body)
        self.assertNotIn('id="expected-fit"', page.body)
        self.assertEqual(self.history(practice), [('gap', '间隙为 3 毫米')])

    def test_receipt_order(self):
        practice = self.site.open(self.release, 'A')
        page = self.site.learner_page(practice)
        width = page.form(f'/practice/{practice}/hint', card_id='width')
        gap = page.form(f'/practice/{practice}/hint', card_id='gap')
        self.assertEqual(self.browser.submit(width).value('hint-text'), '内宽为 12 毫米')
        self.assertEqual(self.browser.submit(gap).value('hint-text'), '间隙为 2 毫米')
        self.site.answer(practice, 'within')
        result = self.browser.submit(width)
        self.assertEqual(result.status, 200)
        self.assertEqual(result.value('hint-text'), '内宽为 12 毫米')
        self.assertEqual(result.value('first-answer'), '区间内')
        self.assertEqual(self.history(practice), [
            ('width', '内宽为 12 毫米'), ('gap', '间隙为 2 毫米'), ('width', '内宽为 12 毫米'),
        ])
        self.assertEqual(result.text.count('width · 内宽为 12 毫米'), 2)

    def test_open_candidate_scope(self):
        self.site.measure('C', 12, 10, 1, 2)
        form = self.browser.get(f'/practice?release_id={self.release}').form('/practice')
        rejected = self.browser.submit(form, release_id=self.release, specimen_id='C')
        self.assertEqual(rejected.status, 422)
        self.assertNotIn('id="learner-link"', rejected.body)
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM practice_sessions'), 0)
        accepted = self.browser.submit(form, release_id=self.release, specimen_id='B')
        self.assertEqual(accepted.status, 201)
        practice = int(accepted.value('practice-id'))
        self.assertEqual(self.site.hint(practice, 'gap').value('hint-text'), '间隙为 3 毫米')

    def test_unknown_release(self):
        form = self.browser.get('/practice').form('/practice')
        result = self.browser.submit(form, release_id=90000, specimen_id='A')
        self.assertEqual(result.status, 404)
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM practice_sessions'), 0)

    def test_unknown_card(self):
        practice = self.site.open(self.release, 'A')
        form = self.site.hint_form(practice, 'gap')
        self.assertEqual(self.browser.submit(form).status, 200)
        attempted = self.browser.submit(form, card_id='missing')
        self.assertEqual(attempted.status, 404)
        self.assertEqual(self.history(practice), [('gap', '间隙为 2 毫米')])
        reopened = self.site.learner_page(practice)
        self.assertEqual(reopened.text.count('gap · 间隙为 2 毫米'), 1)
        self.assertNotIn('data-card="missing"', reopened.body)

    def test_unknown_practice(self):
        practice = self.site.open(self.release, 'A')
        self.site.hint(practice, 'gap')
        self.assertEqual(self.browser.get('/practice/90000').status, 404)
        self.assertEqual(self.browser.request('/practice/90000/hint', {'card_id': 'gap'}).status, 404)
        self.assertEqual(self.browser.request('/practice/90000/answer', {'choice': 'within'}).status, 404)
        self.assertEqual(self.history(practice), [('gap', '间隙为 2 毫米')])
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM hint_receipts'), 1)

    def test_original_grading(self):
        practice = self.site.open(self.release, 'A')
        result = self.site.answer(practice, 'above')
        self.assertEqual(result.value('first-answer'), '高于区间')
        self.assertEqual(result.value('expected-fit'), '区间内')
        self.assertEqual(result.value('correct'), '错误')
        self.assertEqual(result.value('revision-id'), str(self.revisions['A']))
        self.assertIn('内宽 12 毫米 − 插片宽 10 毫米 = 间隙 2 毫米', result.value('fit-reason'))
        self.assertIn('允许区间 [1, 2] 毫米，间隙等于上界', result.value('fit-reason'))
        with self.site.connect() as connection:
            self.assertEqual(get_first_answer(connection, practice).choice.value, 'above')
            self.assertFalse(load_grade(connection, practice).correct)

    def test_invalid_answer(self):
        practice = self.site.open(self.release, 'A')
        form = self.site.answer_form(practice)
        result = self.browser.submit(form, choice='unknown')
        self.assertEqual(result.status, 422)
        self.assertEqual(result.value('answer-state'), '待答')
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM first_answers'), 0)
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM grades'), 0)
        accepted = self.browser.submit(result.form(f'/practice/{practice}/answer'), choice='within')
        self.assertEqual(accepted.value('correct'), '正确')
        self.assertEqual(self.browser.submit(form, choice='unknown').status, 422)
        self.assertEqual(self.site.scalar('SELECT choice FROM first_answers'), 'within')

    def test_correct_answer(self):
        practice = self.site.open(self.release, 'B')
        result = self.site.answer(practice, 'above')
        self.assertEqual(result.value('correct'), '正确')
        self.assertEqual(result.value('expected-fit'), '高于区间')
        self.assertEqual(result.value('revision-id'), str(self.revisions['B']))
        self.assertIn('间隙 3 毫米。允许区间 [1, 2] 毫米，间隙高于上限', result.value('fit-reason'))

    def test_answer_replay(self):
        practice = self.site.open(self.release, 'A')
        first_tab = self.site.answer_form(practice)
        old_tab = self.site.answer_form(practice)
        first = self.browser.submit(first_tab, choice='within')
        replay = self.browser.submit(old_tab, choice='above')
        self.assertEqual(first.status, 200)
        self.assertEqual(replay.status, 200)
        for key in ('first-answer', 'correct', 'expected-fit', 'revision-id', 'fit-reason'):
            self.assertEqual(replay.value(key), first.value(key))
        self.assertEqual(replay.value('first-answer'), '区间内')
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM first_answers'), 1)
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM grades'), 1)
        self.assertEqual(self.site.scalar('SELECT submitted FROM grades'), 'within')

    def test_rollback_both(self):
        practice = self.site.open(self.release, 'A')
        form = self.site.answer_form(practice)
        with self.site.connect() as connection:
            connection.execute('''
                CREATE TRIGGER prevent_grade_insert BEFORE INSERT ON grades
                BEGIN SELECT RAISE(ABORT, 'grade write rejected by SQLite'); END
            ''')
        failed = self.browser.submit(form, choice='above')
        self.assertEqual(failed.status, 500)
        self.assertNotIn('id="expected-fit"', failed.body)
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM first_answers'), 0)
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM grades'), 0)
        self.assertEqual(self.site.learner_page(practice).value('answer-state'), '待答')
        with self.site.connect() as connection:
            connection.execute('DROP TRIGGER prevent_grade_insert')
        retry = self.browser.submit(form, choice='within')
        self.assertEqual(retry.status, 200)
        self.assertEqual(retry.value('first-answer'), '区间内')
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM first_answers'), 1)
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM grades'), 1)
