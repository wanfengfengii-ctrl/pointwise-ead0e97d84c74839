import re

from editions.drafts import (
    HINT_MODES, DraftCandidate, DraftCard, get_draft, get_latest_draft, list_latest_drafts, save_draft,
)
from editions.fact_checks import FactClaim
from editions.proofs import IncompleteDraft, UnknownDraft, build_proof
from editions.release import release_lesson
from editions.snapshots import get_release, list_release_choices
from practice.opening import CandidateOutsideRelease, UnknownRelease, open_practice
from specimens.catalog import InvalidSpecimen, get_specimen, list_specimens, valid_code
from specimens.forms import MEASUREMENT_FIELDS, measurement_form_values, measurement_summary, parse_measurement_form
from specimens.measurements import InvalidMeasurement
from specimens.revisions import append_revision, get_latest_revision, list_revisions
from workbench.navigation import (
    definition_list, entity_id, error_page, escape_text, form_action, practice_page_url, render_page, review_page_url,
)


def show_teacher_home(connection):
    specimens = ''.join(
        f'<li><a href="{form_action("specimens", item.id, "measurements")}">试件 {escape_text(item.id)}</a></li>'
        for item in list_specimens(connection)
    )
    drafts = ''.join(
        f'<li><a href="{form_action("lessons", draft.lesson_id, "proof")}">{escape_text(draft.title)}</a>'
        f' · 草稿 {draft.id}</li>'
        for draft in list_latest_drafts(connection)
    )
    releases = ''.join(
        f'<li><a href="{form_action("releases", release_id)}">发行 {release_id} · {escape_text(title)}</a></li>'
        for release_id, title in list_release_choices(connection)
    )
    return render_page('教师工作台', (
        '<div class="columns">'
        f'<section><h2>试件及修订</h2>{_listing(specimens, "尚未录入试件。")}'
        '<a class="button" href="/specimens/new">录入试件</a></section>'
        f'<section><h2>待校题版</h2>{_listing(drafts, "尚无草稿。")}'
        '<a class="button" href="/lessons/new">新建草稿</a></section>'
        f'<section><h2>已发行题版</h2>{_listing(releases, "尚无发行。")}</section></div>'
        '<section><h2>原号复盘</h2><form method="get" action="/reviews">'
        '<label>练习号<input name="practice_id" inputmode="numeric" required></label>'
        '<button>查阅复盘</button></form></section>'
    ))


def _listing(items, empty):
    return f'<ul>{items}</ul>' if items else f'<p>{escape_text(empty)}</p>'


def _notice(message):
    return f'<p role="alert" class="notice">{escape_text(message)}</p>' if message else ''


def _input(name, label, value='', *, inputmode='text'):
    return (f'<label>{escape_text(label)}<input name="{escape_text(name)}" '
            f'inputmode="{escape_text(inputmode)}" value="{escape_text(value)}" required></label>')


def show_measurement_form(connection, specimen_id=None, *, values=None, result=None, error=None, status=200):
    values = {} if values is None else values
    existing = specimen_id is not None
    latest = get_latest_revision(connection, specimen_id) if existing else None
    heading = f'试件 {specimen_id} 的测量' if existing else '录入试件测量'
    action = form_action('specimens', specimen_id, 'measurements') if existing else '/specimens'
    if latest is not None and not values:
        values = {field: getattr(latest.measurement, field) for field, _ in MEASUREMENT_FIELDS}
    identity = '' if existing else _input('specimen_id', '试件号', values.get('specimen_id', ''))
    dimensions = ''.join(_input(field, label + '（毫米）', values.get(field, ''), inputmode='numeric')
                         for field, label in MEASUREMENT_FIELDS)
    receipt = ''
    if result is not None:
        receipt = '<section class="receipt"><h2>测量已登记</h2>' + definition_list((
            ('revision-id', '修订号', result.id), ('gap', '间隙（毫米）', result.measurement.gap),
            ('fit', '分类', result.measurement.fit.label),
        )) + '</section>'
    history = ''
    if latest is not None:
        rows = ''.join(
            f'<li>修订 {revision.id} · {escape_text(measurement_summary(revision))}</li>'
            for revision in list_revisions(connection, specimen_id)
        )
        history = f'<section><h2>现有修订</h2><ul>{rows}</ul></section>'
    return render_page(heading, (
        f'{receipt}{_notice(error)}<section><form method="post" action="{action}">'
        f'{identity}<div class="columns">{dimensions}</div><button>保存测量修订</button></form></section>{history}'
    ), status)


def submit_measurement(connection, form, specimen_id=None):
    selected_id = specimen_id if specimen_id is not None else form.get('specimen_id', '').strip()
    try:
        measurement = parse_measurement_form(form)
        revision = append_revision(connection, selected_id, measurement)
    except (InvalidMeasurement, InvalidSpecimen) as error:
        values = measurement_form_values(form)
        values['specimen_id'] = form.get('specimen_id', '')
        return show_measurement_form(connection, specimen_id, values=values, error=error, status=422)
    return show_measurement_form(connection, selected_id, result=revision, status=201)


def _draft_values(draft):
    return {
        'lesson_id': draft.lesson_id, 'title': draft.title,
        'hint_mode': draft.hint_mode,
        'candidates': '\n'.join(f'{row.specimen_id} {row.revision_id}' for row in draft.candidates),
        'cards': '\n'.join(f'{row.id} {row.label}' for row in draft.cards),
        'facts': '\n'.join(f'{row.specimen_id} {row.card_id} {row.field} {row.value}' for row in draft.claims),
    }


def _textarea(name, label, instruction, values):
    return (f'<label>{escape_text(label)}<small>{escape_text(instruction)}</small>'
            f'<textarea name="{name}" rows="4">{escape_text(values.get(name, ""))}</textarea></label>')


def _revision_reference(connection):
    rows = []
    for specimen in list_specimens(connection):
        for revision in list_revisions(connection, specimen.id):
            rows.append(f'<li>{escape_text(specimen.id)} · 修订 {revision.id} · '
                        f'{escape_text(measurement_summary(revision))}</li>')
    return f'<section><h2>可引用修订</h2>{_listing("".join(rows), "请先录入试件测量。")}</section>'


def _hint_mode_input(values):
    mode = values.get('hint_mode', 'plain')
    if mode not in ('plain', 'blind'):
        mode = 'plain'
    options = ''.join(
        f'<label class="choice"><input type="radio" name="hint_mode" value="{value}"'
        f'{" checked" if mode == value else ""}> {escape_text(label)}</label>'
        for value, label in (('plain', '普通草稿'), ('blind', '保留答案'))
    )
    return f'<fieldset><legend>提示模式</legend>{options}</fieldset>'


def show_draft_form(connection, lesson_id=None, draft_id=None, *, values=None, error=None):
    if lesson_id is not None and values is None:
        draft = (get_latest_draft(connection, lesson_id) if draft_id is None
                 else get_draft(connection, lesson_id, draft_id))
        if draft is None:
            return error_page(404, '找不到该题目的草稿。')
        values = _draft_values(draft)
    values = {} if values is None else values
    action = '/lessons' if lesson_id is None else form_action('lessons', lesson_id, 'draft')
    code = _input('lesson_id', '题版代号', values.get('lesson_id', '')) if lesson_id is None else ''
    title = _input('title', '题名', values.get('title', ''))
    mode = _hint_mode_input(values)
    candidates = _textarea('candidates', '候选试件和修订', '每行填写试件号与修订号，例如 A 1。', values)
    cards = _textarea('cards', '提示卡', '每行填写卡号与卡名，例如 gap 间隙。', values)
    facts = _textarea('facts', '候选事实', (
        '每行填写试件号、卡号、字段与值。字段可用 inner_width、insert_width、lower、upper、gap。'
        '保留答案模式可为同一试件同一张卡填多行备选事实。'
    ), values)
    heading = '新建题版草稿' if lesson_id is None else f'更正题版 {lesson_id}'
    return render_page(heading, (
        f'{_notice(error)}<section><form method="post" action="{action}">{code}{title}{mode}'
        f'{candidates}{cards}{facts}<button>保存草稿</button></form></section>{_revision_reference(connection)}'
    ), 422 if error else 200)


def _split_rows(value, fields, label, *, last_field_has_spaces=False):
    for line_number, line in enumerate(value.splitlines(), 1):
        if not line.strip():
            continue
        parts = line.split(maxsplit=fields - 1) if last_field_has_spaces else line.split()
        if len(parts) != fields:
            raise ValueError(f'{label}第 {line_number} 行须填写 {fields} 项。')
        yield parts


def _parse_draft(lesson_id, form):
    if not valid_code(lesson_id):
        raise ValueError('题版代号须以字母或数字开头，仅可含字母、数字、下划线和短横线。')
    title = form.get('title', '').strip()
    if not title:
        raise ValueError('请填写题名。')
    hint_mode = form.get('hint_mode', 'plain').strip() or 'plain'
    if hint_mode not in HINT_MODES:
        raise ValueError('提示模式须为普通草稿或保留答案。')
    candidates = []
    for specimen_id, revision in _split_rows(form.get('candidates', ''), 2, '候选'):
        revision_id = entity_id(revision)
        if not valid_code(specimen_id) or not revision_id:
            raise ValueError('候选须填写有效试件号与正整数修订号。')
        candidates.append(DraftCandidate(specimen_id, revision_id))
    cards = []
    for card_id, label in _split_rows(form.get('cards', ''), 2, '卡片', last_field_has_spaces=True):
        if not valid_code(card_id):
            raise ValueError('卡号须以字母或数字开头，仅可含字母、数字、下划线和短横线。')
        cards.append(DraftCard(card_id, label.strip()))
    claims = []
    for specimen_id, card_id, field, value in _split_rows(form.get('facts', ''), 4, '事实'):
        if not re.fullmatch(r'[+-]?[0-9]+', value):
            raise ValueError('事实的值须填写整毫米。')
        try:
            number = int(value)
        except ValueError as error:
            raise ValueError('事实值超出可读取的整数长度。') from error
        claims.append(FactClaim(specimen_id, card_id, field, number))
    return title, hint_mode, candidates, cards, claims


def submit_draft_form(connection, form, lesson_id=None):
    if lesson_id is not None and get_latest_draft(connection, lesson_id) is None:
        return error_page(404, '找不到该题目的草稿。')
    selected_id = lesson_id if lesson_id is not None else form.get('lesson_id', '').strip()
    try:
        title, hint_mode, candidates, cards, claims = _parse_draft(selected_id, form)
    except ValueError as error:
        return show_draft_form(connection, lesson_id, values=form, error=error)
    draft = save_draft(connection, selected_id, title, candidates, cards, claims, hint_mode)
    proof_url = form_action('lessons', draft.lesson_id, 'proof') + f'?draft_id={draft.id}'
    return render_page('草稿已保存', (
        definition_list((('draft-id', '草稿号', draft.id),))
        + f'<p><a class="button" href="{proof_url}">校对这份草稿</a></p>'
    ), 201)


HINT_MODE_LABELS = {'plain': '普通草稿', 'blind': '保留答案'}


def _render_candidate(specimen_id, revision_id, measurement, facts):
    rows = ''.join(f'<li>{escape_text(label)} · {escape_text(text)}</li>' for label, text in facts)
    return (f'<section><h2>试件 {escape_text(specimen_id)} · 修订 {revision_id}</h2>'
            + definition_list((
                (None, '内宽（毫米）', measurement.inner_width), (None, '插片宽（毫米）', measurement.insert_width),
                (None, '允许区间（毫米）', f'[{measurement.lower}, {measurement.upper}]'),
                (None, '间隙（毫米）', measurement.gap), (None, '分类', measurement.fit.label),
            )) + f'<ul>{rows}</ul></section>')


def _render_proof_candidate(draft, candidate):
    labels = {card.id: card.label for card in draft.cards}
    if draft.hint_mode != 'blind':
        return _render_candidate(
            candidate.revision.specimen_id, candidate.revision.id, candidate.revision.measurement,
            ((labels[card.card_id], fact.text) for card in candidate.cards for fact in card.facts),
        )
    facts = []
    for card in candidate.cards:
        options = ' / '.join(fact.text for fact in card.facts)
        send = next(fact.text for fact in candidate.sends if fact.card_id == card.card_id)
        facts.append((f'{labels[card.card_id]}（备选：{options}）', f'{send}（实发）'))
    return _render_candidate(candidate.revision.specimen_id, candidate.revision.id,
                             candidate.revision.measurement, facts)


def _proof_error(lesson_id, error):
    edit_url = form_action('lessons', lesson_id, 'draft') + f'?draft_id={error.draft_id}'
    return render_page('校样未通过', (
        definition_list((('draft-id', '草稿号', error.draft_id), ('release-state', '发行状态', '不可发行')))
        + _notice(error)
        + f'<p><a class="button" href="{edit_url}">更正这份草稿</a></p>'
    ), 422)


def show_lesson_proof(connection, lesson_id, draft_id=None):
    try:
        proof = build_proof(connection, lesson_id, draft_id)
    except UnknownDraft as error:
        return error_page(404, error)
    except IncompleteDraft as error:
        return _proof_error(lesson_id, error)
    draft = proof.draft
    evidence = ''.join(_render_proof_candidate(draft, candidate) for candidate in proof.candidates)
    action = form_action('lessons', lesson_id, 'release')
    edit_url = form_action('lessons', lesson_id, 'draft') + f'?draft_id={draft.id}'
    mode = HINT_MODE_LABELS.get(draft.hint_mode, '普通草稿')
    return render_page(f'发行校样 · {draft.title}', (
        definition_list((('draft-id', '所校草稿', draft.id), ('hint-mode', '提示模式', mode)))
        + evidence
        + f'<form method="post" action="{action}"><input type="hidden" name="draft_id" value="{draft.id}">'
        f'<button>发行所校草稿</button> <a href="{edit_url}">更正草稿</a></form>'
    ))


def _render_release(release, status):
    evidence = ''.join(_render_candidate(
        candidate.specimen_id, candidate.revision_id, candidate.measurement,
        ((card.label, card.text) for card in candidate.cards),
    ) for candidate in release.candidates)
    mode = HINT_MODE_LABELS.get(release.hint_mode, '普通草稿')
    return render_page(f'发行题版 · {release.title}', (
        definition_list((('release-id', '发行号', release.id), ('draft-id', '所校草稿', release.draft_id),
                         ('hint-mode', '提示模式', mode)))
        + f'<p><a class="button" href="/practice?release_id={release.id}">用本版开练</a></p>' + evidence
    ), status)


def show_release(connection, release_id):
    release = get_release(connection, release_id)
    if release is None:
        return error_page(404, '找不到该发行版。')
    return _render_release(release, 200)


def submit_release(connection, lesson_id, form):
    try:
        release = release_lesson(connection, lesson_id, entity_id(form.get('draft_id', '')))
    except UnknownDraft as error:
        return error_page(404, error)
    except IncompleteDraft as error:
        return _proof_error(lesson_id, error)
    return _render_release(release, 201)


def show_open_form(connection, release_id=None, *, specimen_id='', error=None, status=200):
    selected_release = get_release(connection, release_id) if release_id else None
    options = ['<option value="">选择发行版</option>']
    for number, title in list_release_choices(connection):
        selected = ' selected' if number == release_id else ''
        options.append(f'<option value="{number}"{selected}>{number} · {escape_text(title)}</option>')
    candidate_note = ''
    if selected_release is not None:
        ids = '、'.join(candidate.specimen_id for candidate in selected_release.candidates)
        candidate_note = f'<p>该版候选：{escape_text(ids)}</p>'
    return render_page('教师开练', (
        f'{_notice(error)}<section><form method="post" action="/practice">'
        f'<label>发行版<select name="release_id" required>{"".join(options)}</select></label>'
        f'{candidate_note}{_input("specimen_id", "桌上的试件号", specimen_id)}'
        '<button>登记练习</button></form></section>'
    ), status)


def submit_open_practice(connection, form):
    release_id = entity_id(form.get('release_id', ''))
    specimen_id = form.get('specimen_id', '').strip()
    try:
        session = open_practice(connection, release_id, specimen_id)
    except UnknownRelease as error:
        return show_open_form(connection, release_id, specimen_id=specimen_id, error=error, status=404)
    except CandidateOutsideRelease as error:
        detail = str(error)
        if specimen_id and get_specimen(connection, specimen_id) is None:
            detail += ' 目录中也没有该编号。'
        return show_open_form(connection, release_id, specimen_id=specimen_id, error=detail, status=422)
    return render_page('练习已登记', (
        definition_list((('practice-id', '练习号', session.id), ('release-id', '原发行', session.release_id)))
        + f'<p><a id="learner-link" class="button" href="{practice_page_url(session.id)}">打开学员页</a> '
        f'<a href="{review_page_url(session.id)}">教师复盘</a></p>'
    ), 201)
