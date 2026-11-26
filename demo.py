import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

import check_blind
from tests.support import Classroom
from workbench.application import load_demo


def _require_equal(actual, expected):
    if actual != expected:
        raise AssertionError(f'Expected {expected!r}, got {actual!r}')


def _blind_scenario():
    """Run this round's real card draws and review, reusing the joint check's recorded output."""
    capture = io.StringIO()
    with redirect_stdout(capture):
        check_blind.main()
    line = next(row for row in capture.getvalue().splitlines() if row.startswith('POINTWISE_SCENARIO '))
    return json.loads(line.removeprefix('POINTWISE_SCENARIO '))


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
            blind = _blind_scenario()
            _require_equal([row['card_order'] for row in blind['observations']],
                           [['insert', 'contact'], ['contact', 'insert']])
            _require_equal(blind['observations'][0]['actual']['A'], ['允许间隙下限为 1 毫米', '内宽为 12 毫米'])
            _require_equal(blind['review']['received'][0][1], '内宽为 12 毫米')
            _require_equal(blind['review']['received'][1][1], '允许间隙下限为 1 毫米')
            _require_equal(blind['review']['first_answer'], '高于区间')
            _require_equal(blind['review']['grade'], '错误')
            _require_equal(blind['rejected'], [422, 422])
            evidence = {
                'case_id': 'V8',
                'input': {'specimen_id': 'A', 'old_mm': [12, 10, 1, 2],
                          'new_mm': [13, 10, 1, 2], 'choice': 'above'},
                'expected': expected, 'actual': actual,
                'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
                'blind_hints': {'orders': [row['card_order'] for row in blind['observations']],
                                'actual': blind['observations'][0]['actual'],
                                'review': blind['review'], 'rejected': blind['rejected']},
                'code_paths': ['specimens/fit_rules.py', 'editions/proofs.py', 'editions/release.py',
                               'editions/snapshots.py', 'practice/hints.py', 'practice/answers.py',
                               'feedback/reviews.py', 'workbench/learner_pages.py',
                               'workbench/review_pages.py', 'workbench/teacher_pages.py'],
                'oracle': '手算 12−10=2 等于闭区间 [1,2] 的上界，13−10=3 超过上限。两场均答高于区间，因此旧错新对。'
                          '保留答案样例中 A 与 B 共享可见前缀、C 与 D 共享，每个已见前缀都含两类，A 首答高于区间判错。',
            }
            print('POINTWISE_SCENARIO ' + json.dumps(evidence, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
