import argparse
import json
from collections import defaultdict
from html.parser import HTMLParser
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory

from editions.fact_checks import FactClaim, verify_fact
from specimens.measurements import build_measurement
from specimens.revisions import MeasurementRevision
from tests.support import Classroom, require_status


SAMPLE = Path(__file__).with_name("samples") / "blind-hints.json"


def equal(actual, expected):
    if actual != expected:
        raise AssertionError(f"Expected {expected!r}, got {actual!r}")


class History(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.rows = []
        self.in_history = False
        self.card = None
        self.text = []
        self.feed(page.body)
        self.close()

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "ol" and attrs.get("id") == "hint-history":
            self.in_history = True
        if tag == "li" and self.in_history:
            self.card = attrs.get("data-card")
            self.text = []

    def handle_data(self, data):
        if self.card is not None:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag == "li" and self.card is not None:
            text = "".join(self.text).strip().removeprefix(f"{self.card} · ")
            self.rows.append((self.card, text))
            self.card = None
        if tag == "ol" and self.in_history:
            self.in_history = False


def check_material(data):
    revisions = {key: MeasurementRevision(0, key, build_measurement(*sizes))
                 for key, sizes in data["measurements"].items()}
    fits = {key: value.measurement.fit.value for key, value in revisions.items()}
    equal(fits, {"A": "within", "B": "above", "C": "within", "D": "above"})
    words = defaultdict(set)
    for specimen, card, field, value in data["facts"]:
        fact = verify_fact(revisions[specimen], FactClaim(specimen, card, field, value))
        words[specimen, card].add(fact.text)
    equal(set(words), {(specimen, card) for specimen in fits for card in data["cards"]})
    equal({key: len(texts) for key, texts in words.items()},
          {(specimen, card): 2 if card == "contact" else 1 for specimen in fits for card in data["cards"]})
    return fits, words


def draft(browser, lesson, revisions, cards, facts):
    form = browser.get("/lessons/new").form("/lessons")
    response = browser.submit(
        form, lesson_id=lesson, title="木作接合辨识", hint_mode="blind",
        candidates="\n".join(f"{key} {revision}" for key, revision in revisions.items()),
        cards="\n".join(f"{key} {label}" for key, label in cards.items()),
        facts="\n".join(" ".join(map(str, row)) for row in facts),
    )
    return require_status(response, 201).value("draft-id")


def rejection(browser, lesson, draft_id):
    def release_links():
        return [link for link in browser.get("/").markup.links if link.startswith("/releases/")]

    before = release_links()
    proof = browser.get(f"/lessons/{lesson}/proof?draft_id={draft_id}")
    result = browser.request(f"/lessons/{lesson}/release", {"draft_id": draft_id})
    require_status(proof, 422)
    require_status(result, 422)
    equal(release_links(), before)
    return result.status


def check_waiting(page, path, remaining, history):
    require_status(page, 200)
    equal(page.value("answer-state"), "待答")
    equal({"specimen-id", "expected-fit", "fit-reason"} & page.markup.values.keys(), set())
    cards = [form.fields.get("card_id") for form in page.markup.forms
             if form.method == "post" and form.action == path + "/hint"]
    equal(sorted(cards), sorted(remaining))
    equal(History(page).rows, history)
    page.form(path + "/answer")


def check_order(site, release, order, fits, words):
    traces = {}
    examples = {}
    for specimen in fits:
        practice_id = site.open(release, specimen)
        path = f"/practice/{practice_id}"
        first_tab = site.learner_page(practice_id)
        second_tab = site.learner_page(practice_id)
        check_waiting(first_tab, path, order, [])
        forms = (first_tab.form(path + "/hint", card_id=order[0]),
                 second_tab.form(path + "/hint", card_id=order[1]))
        history = []
        for index, (card, form) in enumerate(zip(order, forms)):
            page = require_status(site.browser.submit(form), 200)
            text = page.value("hint-text")
            if text not in words[specimen, card]:
                raise AssertionError(f"Unverified hint text for {specimen}/{card}: {text!r}")
            history.append((card, text))
            check_waiting(page, path, order[index + 1:], history)
        traces[specimen] = [text for _, text in history]
        examples[specimen] = (practice_id, forms[0], first_tab.form(path + "/answer"), history)
    for length in range(1, len(order) + 1):
        groups = defaultdict(set)
        for specimen, texts in traces.items():
            groups[tuple(texts[:length])].add(fits[specimen])
        if any(len(group) < 2 for group in groups.values()):
            raise AssertionError(f"A visible prefix reveals its classification: {order!r} {groups!r}")
    return traces, examples["A"]


def check_classroom(site, data, fits, words):
    browser = site.browser
    revisions = {key: site.measure(key, *sizes) for key, sizes in data["measurements"].items()}
    cards, facts = data["cards"], data["facts"]
    good = draft(browser, "safe-join", revisions, cards, facts)
    release = site.release("safe-join", int(good))
    removed = [row for row in facts if row[1:3] != ["contact", "inner_width"]]
    loose = draft(browser, "unsafe-join", revisions, cards, removed)
    contested = [row for row in facts if row[1] == "contact" and (
        row[0] == "A" or (row[0], row[2]) in {("B", "inner_width"), ("D", "insert_width")})]
    contested_revisions = {key: revisions[key] for key in ("A", "B", "D")}
    overlap = draft(browser, "shared-mate", contested_revisions, {"contact": cards["contact"]}, contested)
    rejected = [rejection(browser, "unsafe-join", loose), rejection(browser, "shared-mate", overlap)]

    observations = []
    for order in permutations(("insert", "contact")):
        traces, example = check_order(site, release, order, fits, words)
        observations.append({"card_order": order, "actual": traces})
    practice_id, old_hint, old_answer, history = example
    path = f"/practice/{practice_id}"
    site.restart()
    browser = site.browser
    replay = require_status(browser.submit(old_hint), 200)
    equal(replay.value("hint-text"), history[0][1])
    check_waiting(replay, path, [], history)
    require_status(browser.request(path + "/hint", {"card_id": "unknown"}), 404)
    require_status(browser.submit(old_answer, choice="unknown"), 422)
    check_waiting(site.learner_page(practice_id), path, [], history)
    answer = require_status(browser.submit(old_answer, choice="above"), 200)
    equal(answer.value("correct"), "错误")
    equal(answer.value("expected-fit"), "区间内")
    equal(answer.value("specimen-id"), "A")
    equal(History(answer).rows, history)
    same_answer = require_status(browser.submit(old_answer, choice="within"), 200)
    equal(same_answer.value("first-answer"), "高于区间")
    equal(History(require_status(browser.submit(old_hint), 200)).rows, history)

    early = site.open(release, "A")
    late = site.hint_form(early, "insert")
    site.answer(early, "within")
    require_status(browser.submit(late), 409)
    equal(History(site.review(early)).rows, [])
    changed = site.measure("A", 13, 10, 1, 2)
    edit_path = "/lessons/safe-join/draft"
    edit = browser.get(edit_path).form(edit_path)
    updated = browser.submit(edit, title="重测后的普通练习", hint_mode="plain",
                             candidates=f"A {changed}", cards="gap 间隙", facts="A gap gap 3")
    newer = int(require_status(updated, 201).value("draft-id"))
    equal(site.release("safe-join", newer) > release, True)
    site.restart()
    report = site.review(practice_id)
    equal(report.value("release-id"), str(release))
    equal(report.value("revision-id"), str(revisions["A"]))
    equal(report.value("first-answer"), "高于区间")
    equal(report.value("correct"), "错误")
    equal(History(report).rows, history)
    return {"release": release, "rejected": rejected, "observations": observations,
            "review": {"practice": practice_id, "received": History(report).rows,
                       "revision": report.value("revision-id"), "first_answer": report.value("first-answer"),
                       "grade": report.value("correct")}}


def main():
    parser = argparse.ArgumentParser(description="核对木作提示样料或通过工作台办理保留答案练习")
    parser.add_argument("--fixtures", action="store_true", help="仅核对样例的原测量和候选事实")
    args = parser.parse_args()
    data = json.loads(SAMPLE.read_text(encoding="utf-8"))
    fits, words = check_material(data)
    if args.fixtures:
        print("POINTWISE_FIXTURE " + json.dumps(fits, ensure_ascii=False, sort_keys=True))
        return 0
    with TemporaryDirectory() as directory:
        with Classroom(Path(directory) / "blind-hints.sqlite3") as site:
            result = check_classroom(site, data, fits, words)
    print("POINTWISE_SCENARIO " + json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
