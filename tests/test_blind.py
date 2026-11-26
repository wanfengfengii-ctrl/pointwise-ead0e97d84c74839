from itertools import permutations

from tests.support import WorkbenchTestCase, require_status

MEASUREMENTS = {'A': (12, 10, 1, 2), 'B': (12, 9, 1, 2), 'C': (15, 9, 2, 6), 'D': (15, 10, 2, 4)}


def _facts(rows):
    return '\n'.join(' '.join(map(str, row)) for row in rows)


SAFE_FACTS = (
    ('A', 'contact', 'insert_width', 10), ('B', 'contact', 'insert_width', 9),
    ('C', 'contact', 'insert_width', 9), ('D', 'contact', 'insert_width', 10),
    ('A', 'contact', 'inner_width', 12), ('B', 'contact', 'inner_width', 12),
    ('C', 'contact', 'inner_width', 15), ('D', 'contact', 'inner_width', 15),
    ('A', 'insert', 'lower', 1), ('B', 'insert', 'lower', 1),
    ('C', 'insert', 'lower', 2), ('D', 'insert', 'lower', 2),
)


class TestBlindHints(WorkbenchTestCase):
    def measure_all(self):
        return {key: self.site.measure(key, *sizes) for key, sizes in MEASUREMENTS.items()}

    def save_blind(self, lesson, revisions, facts, cards='contact 接触卡\ninsert 试插卡'):
        return self.site.save_draft(lesson, revisions, cards, _facts(facts), hint_mode='blind')

    def assert_rejected(self, lesson, draft):
        proof = self.browser.get(f'/lessons/{lesson}/proof?draft_id={draft}')
        self.assertEqual(proof.status, 422)
        self.assertIn('不可发行', proof.text)
        self.assertEqual(self.browser.request(f'/lessons/{lesson}/release', {'draft_id': draft}).status, 422)
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM releases'), 0)

    def test_blind_release_and_mode(self):
        revisions = self.measure_all()
        draft = self.save_blind('safe-join', revisions, SAFE_FACTS)
        proof = require_status(self.browser.get(f'/lessons/safe-join/proof?draft_id={draft}'), 200)
        self.assertEqual(proof.value('hint-mode'), '保留答案')
        self.assertIn('备选', proof.text)
        release = self.site.release('safe-join', draft)
        receipt = require_status(self.browser.get(f'/releases/{release}'), 200)
        self.assertEqual(receipt.value('hint-mode'), '保留答案')

    def test_removing_contact_inner_width_rejects(self):
        revisions = self.measure_all()
        removed = [row for row in SAFE_FACTS if row[1:3] != ('contact', 'inner_width')]
        draft = self.save_blind('unsafe-join', revisions, removed)
        self.assert_rejected('unsafe-join', draft)
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM lesson_drafts'), 1)

    def test_shared_mate_rejects(self):
        revisions = {key: self.site.measure(key, *MEASUREMENTS[key]) for key in ('A', 'B', 'D')}
        contested = [
            ('A', 'contact', 'insert_width', 10), ('A', 'contact', 'inner_width', 12),
            ('B', 'contact', 'inner_width', 12), ('D', 'contact', 'insert_width', 10),
        ]
        draft = self.save_blind('shared-mate', revisions, contested, cards='contact 接触卡')
        self.assert_rejected('shared-mate', draft)

    def test_plain_duplicate_fact_still_rejected(self):
        revisions = {'A': self.site.measure('A', 12, 10, 1, 2)}
        draft = self.site.save_draft('plain-dup', revisions, 'contact 接触卡',
                                     'A contact insert_width 10\nA contact inner_width 12')
        proof = self.browser.get(f'/lessons/plain-dup/proof?draft_id={draft}')
        self.assertEqual(proof.status, 422)
        self.assertIn('有重复事实', proof.text)

    def test_blind_practice_hides_and_replays_first_text(self):
        revisions = self.measure_all()
        draft = self.save_blind('safe-join', revisions, SAFE_FACTS)
        release = self.site.release('safe-join', draft)
        practice = self.site.open(release, 'A')
        path = f'/practice/{practice}'
        first_tab = self.site.learner_page(practice)
        second_tab = self.site.learner_page(practice)
        self.assertNotIn('id="specimen-id"', first_tab.body)
        self.assertNotIn('id="expected-fit"', first_tab.body)
        self.assertEqual(first_tab.value('answer-state'), '待答')
        contact = first_tab.form(path + '/hint', card_id='contact')
        insert = second_tab.form(path + '/hint', card_id='insert')
        page = require_status(self.browser.submit(contact), 200)
        self.assertEqual(page.value('hint-text'), '内宽为 12 毫米')
        self.assertNotIn('data-card="contact"', page.body.replace('data-card="contact"', ''))
        replay = require_status(self.browser.submit(contact), 200)
        self.assertEqual(replay.value('hint-text'), '内宽为 12 毫米')
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM hint_receipts'), 1)
        self.assertEqual(replay.text.count('contact · 内宽为 12 毫米'), 1)
        second = require_status(self.browser.submit(insert), 200)
        self.assertEqual(second.value('hint-text'), '允许间隙下限为 1 毫米')
        self.assertNotIn('id="expected-fit"', second.body)
        self.assertEqual(second.value('answer-state'), '待答')

    def test_blind_order_variants_stay_ambiguous(self):
        revisions = self.measure_all()
        draft = self.save_blind('safe-join', revisions, SAFE_FACTS)
        release = self.site.release('safe-join', draft)
        traces = {}
        for order in permutations(('contact', 'insert')):
            for specimen in revisions:
                practice = self.site.open(release, specimen)
                page = self.site.learner_page(practice)
                history = []
                for card in order:
                    form = page.form(f'/practice/{practice}/hint', card_id=card)
                    page = require_status(self.browser.submit(form), 200)
                    history.append((card, page.value('hint-text')))
                traces[specimen] = tuple(history)
            for length in (1, 2):
                fits = {'A': 'within', 'B': 'above', 'C': 'within', 'D': 'above'}
                buckets = {}
                for specimen, history in traces.items():
                    buckets.setdefault(history[:length], set()).add(fits[specimen])
                for bucket in buckets.values():
                    self.assertGreaterEqual(len(bucket), 2)

    def test_late_undrawn_card_after_answer(self):
        revisions = self.measure_all()
        draft = self.save_blind('safe-join', revisions, SAFE_FACTS)
        release = self.site.release('safe-join', draft)
        practice = self.site.open(release, 'A')
        late = self.site.hint_form(practice, 'insert')
        answer = self.site.answer(practice, 'within')
        self.assertEqual(answer.value('correct'), '正确')
        self.assertEqual(answer.value('specimen-id'), 'A')
        self.assertEqual(self.browser.submit(late).status, 409)
        reopened = self.site.learner_page(practice)
        self.assertEqual(reopened.value('first-answer'), '区间内')
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM hint_receipts'), 0)
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM first_answers'), 1)
        reviewed = self.site.review(practice)
        self.assertEqual(reviewed.value('correct'), '正确')
        self.assertIn('尚未领卡', reviewed.text)

    def test_review_and_new_release_keep_original(self):
        revisions = self.measure_all()
        draft = self.save_blind('safe-join', revisions, SAFE_FACTS)
        release = self.site.release('safe-join', draft)
        practice = self.site.open(release, 'A')
        self.site.hint(practice, 'contact')
        self.site.hint(practice, 'insert')
        answer = self.site.answer(practice, 'above')
        self.assertEqual(answer.value('correct'), '错误')
        self.assertEqual(answer.value('expected-fit'), '区间内')
        changed = self.site.measure('A', 13, 10, 1, 2)
        newer = self.site.save_draft('safe-join', {'A': changed}, 'gap 间隙', 'A gap gap 3')
        self.site.release('safe-join', newer)
        self.site.restart()
        report = self.site.review(practice)
        self.assertEqual(report.value('release-id'), str(release))
        self.assertEqual(report.value('revision-id'), str(revisions['A']))
        self.assertEqual(report.value('first-answer'), '高于区间')
        self.assertEqual(report.value('correct'), '错误')
        self.assertIn('contact · 内宽为 12 毫米', report.text)
        self.assertIn('insert · 允许间隙下限为 1 毫米', report.text)

    def test_unknown_hint_still_404(self):
        revisions = self.measure_all()
        draft = self.save_blind('safe-join', revisions, SAFE_FACTS)
        release = self.site.release('safe-join', draft)
        practice = self.site.open(release, 'A')
        hint = self.site.hint_form(practice, 'contact')
        self.site.hint(practice, 'contact')
        attempted = self.browser.submit(hint, card_id='missing')
        self.assertEqual(attempted.status, 404)
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM hint_receipts'), 1)
