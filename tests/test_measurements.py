from specimens.revisions import get_latest_revision, list_revisions
from tests.support import WorkbenchTestCase


class TestMeasurements(WorkbenchTestCase):
    def test_closed_boundary(self):
        form = self.browser.get('/specimens/new').form('/specimens')
        receipt = self.browser.submit(form, specimen_id='A', inner_width=12, insert_width=10, lower=1, upper=2)
        self.assertEqual(receipt.status, 201)
        self.assertEqual(receipt.value('gap'), '2')
        self.assertEqual(receipt.value('fit'), '区间内')
        draft = self.site.save_draft('boundary', {'A': int(receipt.value('revision-id'))}, 'gap 间隙', 'A gap gap 2')
        proof = self.browser.get(f'/lessons/boundary/proof?draft_id={draft}')
        self.assertEqual(proof.status, 200)
        self.assertIn('区间内', proof.text)
        self.assertIn('间隙为 2 毫米', proof.text)

    def test_signed_and_equal(self):
        cases = ((-2, -2, '区间内'), (-2, -1, '区间内'), (-1, 0, '低于区间'), (-4, -3, '高于区间'))
        for lower, upper, label in cases:
            with self.subTest(lower=lower, upper=upper):
                form = self.browser.get('/specimens/S/measurements').form('/specimens/S/measurements')
                response = self.browser.submit(form, inner_width=8, insert_width=10, lower=lower, upper=upper)
                self.assertEqual(response.status, 201)
                self.assertEqual(response.value('gap'), '-2')
                self.assertEqual(response.value('fit'), label)

    def test_invalid_revision(self):
        original = self.site.measure('A', 12, 10, 1, 2)
        draft = self.site.save_draft('boundary', {'A': original}, 'gap 间隙', 'A gap gap 2')
        form = self.browser.get('/specimens/A/measurements').form('/specimens/A/measurements')
        response = self.browser.submit(form, inner_width=13, insert_width=10, lower=2, upper=1)
        self.assertEqual(response.status, 422)
        self.assertIn('下限不能高于上限', response.text)
        with self.site.connect() as connection:
            self.assertEqual([row.id for row in list_revisions(connection, 'A')], [original])
            self.assertEqual(get_latest_revision(connection, 'A').measurement.gap, 2)
        proof = self.browser.get(f'/lessons/boundary/proof?draft_id={draft}')
        self.assertEqual(proof.status, 200)
        self.assertIn('间隙为 2 毫米', proof.text)

    def test_form_values(self):
        form = self.browser.get('/specimens/new').form('/specimens')
        base = dict(specimen_id='X', inner_width='12', insert_width='10', lower='1', upper='2')
        for changes in ({'inner_width': '1.5'}, {'insert_width': '0'}, {'lower': ''}, {'upper': '2x'}):
            with self.subTest(changes=changes):
                response = self.browser.submit(form, **(base | changes))
                self.assertEqual(response.status, 422)
                field, value = next(iter(changes.items()))
                self.assertRegex(response.body, rf'name="{field}"[^>]*value="{value.replace(".", "[.]")}"')
                self.assertIn('name="specimen_id" inputmode="text" value="X"', response.body)
        missing = dict(base)
        del missing['upper']
        self.assertEqual(self.browser.submit(form, **missing).status, 422)
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM specimens'), 0)
        self.assertEqual(self.site.scalar('SELECT COUNT(*) FROM measurement_revisions'), 0)
