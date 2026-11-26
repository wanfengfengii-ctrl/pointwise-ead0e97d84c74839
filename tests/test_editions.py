from editions.snapshots import find_candidate, find_card, get_release
from tests.support import WorkbenchTestCase


class TestEditions(WorkbenchTestCase):
    def test_false_hint(self):
        revision = self.site.measure('A', 12, 10, 1, 2)
        bad = self.site.save_draft('fit', {'A': revision}, 'gap 间隙', 'A gap gap 3')
        proof = self.browser.get(f'/lessons/fit/proof?draft_id={bad}')
        self.assertEqual(proof.status, 422)
        self.assertIn('标为 3 毫米，所选测量修订为 2 毫米', proof.text)
        self.assertIn(f'/lessons/fit/draft?draft_id={bad}', proof.markup.links)
        attempt = self.browser.request('/lessons/fit/release', {'draft_id': bad})
        self.assertEqual(attempt.status, 422)
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM releases'), 0)
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM lesson_drafts'), 1)

    def test_correct_and_release(self):
        revision = self.site.measure('A', 12, 10, 1, 2)
        bad = self.site.save_draft('fit', {'A': revision}, 'gap 间隙', 'A gap gap 3')
        rejected = self.browser.get(f'/lessons/fit/proof?draft_id={bad}')
        edit_url = f'/lessons/fit/draft?draft_id={bad}'
        self.assertIn(edit_url, rejected.markup.links)
        editor = self.browser.get(edit_url)
        self.assertIn('A gap gap 3', editor.text)
        corrected = self.site.save_draft('fit', {'A': revision}, 'gap 间隙', 'A gap gap 2',
                                         form=editor.form('/lessons/fit/draft'))
        self.assertNotEqual(bad, corrected)
        release = self.site.release('fit', corrected)
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM releases'), 1)
        self.assertEqual(self.browser.get(f'/releases/{release}').value('draft-id'), str(corrected))
        self.assertEqual(self.browser.get(f'/lessons/fit/proof?draft_id={bad}').status, 422)

    def test_proof_revision_pin(self):
        original = self.site.measure('A', 12, 10, 1, 2)
        draft = self.site.save_draft('fit', {'A': original}, 'gap 间隙', 'A gap gap 2')
        proof = self.browser.get('/lessons/fit/proof')
        old_form = proof.form('/lessons/fit/release')
        self.assertEqual(old_form.fields['draft_id'], str(draft))
        newer = self.site.measure('A', 13, 10, 1, 2)
        update = self.browser.get('/lessons/fit/draft').form('/lessons/fit/draft')
        new_draft = self.site.save_draft('fit', {'A': newer}, 'gap 间隙', 'A gap gap 3', form=update)
        self.assertEqual(self.browser.get('/lessons/fit/proof').value('draft-id'), str(new_draft))
        receipt = self.browser.submit(old_form)
        self.assertEqual(receipt.status, 201)
        self.assertEqual(receipt.value('draft-id'), str(draft))
        with self.site.connect() as connection:
            release = get_release(connection, int(receipt.value('release-id')))
            candidate = find_candidate(release, 'A')
            self.assertEqual(candidate.revision_id, original)
            self.assertEqual((candidate.measurement.gap, candidate.measurement.fit.value), (2, 'within'))
            self.assertEqual(find_card(candidate, 'gap').text, '间隙为 2 毫米')

    def test_unknown_draft(self):
        revision = self.site.measure('A', 12, 10, 1, 2)
        draft = self.site.save_draft('fit', {'A': revision}, 'gap 间隙', 'A gap gap 2')
        checks = ('/lessons/missing/proof', '/lessons/fit/proof?draft_id=99999',
                  f'/lessons/other/proof?draft_id={draft}', '/releases/90000')
        for path in checks:
            with self.subTest(path=path):
                self.assertEqual(self.browser.get(path).status, 404)
        self.assertEqual(self.browser.request('/lessons/other/release', {'draft_id': draft}).status, 404)
        self.assertEqual(self.browser.request('/lessons/fit/release', {}).status, 404)
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM releases'), 0)

    def test_incomplete_proof(self):
        revision = self.site.measure('A', 12, 10, 1, 2)
        cases = (
            ({'A': revision}, '', '缺少卡 gap 的事实'),
            ({'B': revision}, 'B gap gap 2', '缺少归属于它的测量修订'),
            ({'A': revision}, 'A gap gap 2\nA gap gap 2', '有重复事实'),
            ({'A': revision}, 'A gap gap 2\nA other gap 2', '未在草稿中配置'),
        )
        for candidates, facts, diagnostic in cases:
            with self.subTest(diagnostic=diagnostic):
                draft = self.site.save_draft('fit', candidates, 'gap 间隙', facts)
                proof = self.browser.get(f'/lessons/fit/proof?draft_id={draft}')
                self.assertEqual(proof.status, 422)
                self.assertIn(diagnostic, proof.text)
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM releases'), 0)
