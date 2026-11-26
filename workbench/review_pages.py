from feedback.reasons import format_fit_reason
from feedback.reviews import UnknownReview, read_review
from workbench.navigation import definition_list, error_page, form_action, render_hint_history, render_page


def show_review(connection, practice_id):
    try:
        record = read_review(connection, practice_id)
    except UnknownReview as error:
        return error_page(404, error)
    return render_review(record)


def render_review(record):
    if record.answer is None:
        judgment = '<section><h2>首次作答</h2><p id="answer-state">待答</p></section>'
    else:
        decision = record.decision
        judgment = '<section class="receipt"><h2>首次作答</h2>' + definition_list((
            ('first-answer', '首次实答', record.answer.choice.label),
            ('correct', '判定', '正确' if decision.correct else '错误'),
            ('expected-fit', '标准分类', decision.expected.label),
            ('fit-reason', '原版计算判据', format_fit_reason(record.reason)),
        )) + '</section>'
    release_url = form_action('releases', record.release.id)
    return render_page(f'练习 {record.session.id} 复盘', (
        definition_list((
            ('practice-id', '练习号', record.session.id), ('release-id', '原发行', record.release.id),
            ('specimen-id', '实际试件', record.candidate.specimen_id),
            ('revision-id', '原测量修订', record.candidate.revision_id),
        )) + f'<p><a href="{release_url}">查阅原题版</a></p>'
        + render_hint_history((receipt.card_id, receipt.text) for receipt in record.hints)
        + judgment
    ))
