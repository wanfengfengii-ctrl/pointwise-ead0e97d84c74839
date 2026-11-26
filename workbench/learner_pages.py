from editions.snapshots import require_released_candidate
from feedback.reasons import format_fit_reason
from practice.answers import InvalidAnswer, read_answer_result, submit_answer
from practice.hints import CardClosed, UnknownHint, receive_hint
from practice.records import UnknownPractice, list_hint_receipts, require_session
from specimens.fit_rules import FitClass
from workbench.navigation import definition_list, error_page, escape_text, form_action, render_hint_history, render_page


def _answer_section(session, result):
    if result is not None:
        return '<section class="receipt"><h2>首次判定</h2>' + definition_list((
            ('specimen-id', '实际试件', session.specimen_id),
            ('first-answer', '首次实答', result.answer.choice.label),
            ('correct', '判定', '正确' if result.decision.correct else '错误'),
            ('expected-fit', '标准分类', result.decision.expected.label),
            ('revision-id', '原测量修订', result.reason.revision_id),
            ('fit-reason', '计算判据', format_fit_reason(result.reason)),
        )) + '</section>'
    options = ''.join(f'<label class="choice"><input type="radio" name="choice" value="{fit.value}" required> '
                      f'{escape_text(fit.label)}</label>' for fit in FitClass)
    return ('<section><h2>首次作答</h2><p id="answer-state">待答</p>'
            f'<form method="post" action="{form_action("practice", session.id, "answer")}">'
            f'<fieldset><legend>判断接合间隙</legend>{options}</fieldset><button>提交首次分类</button>'
            '</form></section>')


def _card_section(session, cards):
    action = form_action('practice', session.id, 'hint')
    forms = ''.join(
        f'<form method="post" action="{action}"><input type="hidden" name="card_id" '
        f'value="{escape_text(card.id)}"><button>{escape_text(card.label)}</button></form>' for card in cards
    )
    if not forms:
        return '<section><h2>领取事实提示</h2><p>本轮已无可领取的卡。</p></section>'
    return f'<section><h2>领取事实提示</h2><div class="card-actions">{forms}</div></section>'


def render_practice_page(session, cards, history, answer, *, hint=None, error=None, status=200):
    result = ''
    if hint is not None:
        result = (f'<p class="receipt" role="status"><strong>本次实发</strong> '
                  f'<output id="hint-text" data-value="{hint.card.value}">{escape_text(hint.receipt.text)}</output></p>')
    notice = f'<p role="alert" class="notice">{escape_text(error)}</p>' if error else ''
    return render_page(f'辨识练习 {session.id}', (
        definition_list((('practice-id', '练习号', session.id), ('release-id', '题版号', session.release_id)))
        + notice + result + _card_section(session, cards)
        + render_hint_history((receipt.card_id, receipt.text) for receipt in history)
        + _answer_section(session, answer)
    ), status, teacher=False)


def _blind_cards(candidate, history, answered):
    drawn = {receipt.card_id for receipt in history}
    if answered:
        # First claim is over; drawn cards stay reclaimable, undrawn ones are closed.
        return [card for card in candidate.cards if card.id in drawn]
    return [card for card in candidate.cards if card.id not in drawn]


def _current_page(connection, session, *, hint=None, answer=None, error=None, status=200):
    release, candidate = require_released_candidate(connection, session.release_id, session.specimen_id)
    history = hint.history if hint is not None else list_hint_receipts(connection, session.id)
    if answer is None:
        answer = read_answer_result(connection, session)
    if release.hint_mode == 'blind':
        cards = _blind_cards(candidate, history, answer is not None)
    else:
        cards = candidate.cards
    return render_practice_page(session, cards, history, answer, hint=hint, error=error, status=status)


def show_practice(connection, practice_id):
    try:
        session = require_session(connection, practice_id)
    except UnknownPractice as error:
        return error_page(404, error, teacher=False)
    return _current_page(connection, session)


def submit_hint_form(connection, practice_id, form):
    try:
        hint = receive_hint(connection, practice_id, form.get('card_id', ''))
    except (UnknownPractice, UnknownHint) as error:
        return error_page(404, error, teacher=False)
    except CardClosed:
        return _current_page(connection, require_session(connection, practice_id),
                             error='首次作答之后不再实发尚未领取的卡。', status=409)
    return _current_page(connection, hint.session, hint=hint)


def submit_answer_form(connection, practice_id, form):
    try:
        answer = submit_answer(connection, practice_id, form.get('choice', ''))
    except UnknownPractice as error:
        return error_page(404, error, teacher=False)
    except InvalidAnswer as error:
        return _current_page(connection, require_session(connection, practice_id), error=error, status=422)
    return _current_page(connection, answer.session, answer=answer)
