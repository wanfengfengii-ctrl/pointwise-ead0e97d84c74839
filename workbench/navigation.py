from dataclasses import dataclass
from html import escape
from urllib.parse import quote


@dataclass(frozen=True)
class PageResponse:
    status: int
    body: str
    content_type: str = 'text/html; charset=utf-8'


def escape_text(value):
    return escape(str(value), quote=True)


def form_action(*segments):
    return '/' + '/'.join(quote(str(segment), safe='') for segment in segments)


def practice_page_url(practice_id):
    return form_action('practice', practice_id)


def review_page_url(practice_id):
    return form_action('reviews', practice_id)


def entity_id(raw):
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 19:
        return 0
    value = int(raw)
    return value if 0 < value < 2**63 else 0


def render_page(title, content, status=200, *, teacher=True):
    heading = escape_text(title)
    if teacher:
        header = ('<a href="/" class="brand">木作教室</a>'
                  '<nav aria-label="教师入口"><a href="/specimens/new">录测量</a>'
                  '<a href="/lessons/new">配草稿</a><a href="/practice">开练</a></nav>')
    else:
        header = '<span class="brand">木作教室 · 学员练习</span>'
    return PageResponse(status, (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{heading} | 木作教室</title><link rel="stylesheet" href="/assets/style.css">'
        f'</head><body><header><div class="bar">{header}</div></header>'
        f'<main><h1>{heading}</h1>{content}</main></body></html>'
    ))


def error_page(status, message, *, teacher=True):
    return render_page('请求未完成', f'<p role="alert">{escape_text(message)}</p>', status, teacher=teacher)


def definition_list(items):
    parts = []
    for element_id, label, value in items:
        identifier = f' id="{escape_text(element_id)}"' if element_id else ''
        parts.append(f'<dt>{escape_text(label)}</dt><dd{identifier}>{escape_text(value)}</dd>')
    return '<dl>' + ''.join(parts) + '</dl>'


def render_hint_history(receipts):
    items = ''.join(
        f'<li data-card="{escape_text(card_id)}">{escape_text(card_id)} · {escape_text(text)}</li>'
        for card_id, text in receipts
    )
    if not items:
        return '<section><h2>实领提示</h2><p id="hint-history">尚未领卡</p></section>'
    return f'<section><h2>实领提示</h2><ol id="hint-history">{items}</ol></section>'
