import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.support import Classroom
from workbench.application import load_demo


def _require_equal(actual, expected):
    if actual != expected:
        raise AssertionError(f'Expected {expected!r}, got {actual!r}')


def main():
    with TemporaryDirectory() as directory:
        database = Path(directory) / 'classroom.sqlite3'
        created, seed = load_demo(database)
        _require_equal(created, True)
        with Classroom(database) as site:
            original = site.open(seed['release_id'], 'A')
            first_hint = site.hint(original, 'gap')
            site.answer(original, 'above')

            revision = site.measure('A', 13, 10, 1, 2)
            draft = site.save_draft(seed['lesson_id'], {'A': revision, 'B': seed['revisions']['B']},
                                    'gap 间隙事实', 'A gap gap 3\nB gap gap 3')
            new_release = site.release(seed['lesson_id'], draft)
            newer = site.open(new_release, 'A')
            second_hint = site.hint(newer, 'gap')
            site.answer(newer, 'above')
            original_before_restart = site.review(original)
            site.restart()
            original_review, newer_review = site.review(original), site.review(newer)
            _require_equal(original_review.body, original_before_restart.body)
            _require_equal(load_demo(database), (False, seed))
            _require_equal(original_review.value('release-id'), str(seed['release_id']))
            _require_equal(newer_review.value('release-id'), str(new_release))
            _require_equal(original_review.value('revision-id'), str(seed['revisions']['A']))
            _require_equal(newer_review.value('revision-id'), str(revision))
            _require_equal('gap · 间隙为 2 毫米' in original_review.text, True)
            _require_equal('gap · 间隙为 3 毫米' in newer_review.text, True)
            _require_equal('间隙等于上界' in original_review.value('fit-reason'), True)
            _require_equal('间隙高于上限' in newer_review.value('fit-reason'), True)
            expected = {'old_hint': '间隙为 2 毫米', 'new_hint': '间隙为 3 毫米'}
            actual = {'old_hint': first_hint.value('hint-text'), 'new_hint': second_hint.value('hint-text')}
            downstream_expected = {'old_answer': '高于区间', 'old_grade': '错误', 'old_fit': '区间内',
                                   'new_answer': '高于区间', 'new_grade': '正确', 'new_fit': '高于区间'}
            downstream_actual = {'old_answer': original_review.value('first-answer'),
                                 'old_grade': original_review.value('correct'),
                                 'old_fit': original_review.value('expected-fit'),
                                 'new_answer': newer_review.value('first-answer'),
                                 'new_grade': newer_review.value('correct'),
                                 'new_fit': newer_review.value('expected-fit')}
            _require_equal(actual, expected)
            _require_equal(downstream_actual, downstream_expected)
            evidence = {
                'case_id': 'V8',
                'input': {'specimen_id': 'A', 'old_mm': [12, 10, 1, 2],
                          'new_mm': [13, 10, 1, 2], 'choice': 'above'},
                'expected': expected, 'actual': actual,
                'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
                'code_paths': ['specimens/fit_rules.py', 'editions/release.py', 'editions/snapshots.py',
                               'practice/hints.py', 'practice/answers.py', 'feedback/reviews.py',
                               'workbench/review_pages.py'],
                'oracle': '手算 12−10=2 等于闭区间 [1,2] 的上界，13−10=3 超过上限。两场均答高于区间，因此旧错新对。',
            }
            print('POINTWISE_SCENARIO ' + json.dumps(evidence, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
