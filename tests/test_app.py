"""Checks on the review screen (app.py), run without a browser using Streamlit's AppTest.

Nothing here touches the internet, the Claude API or the team's real files: Claude is the
scripted fake from conftest.py, the SEC is faked below, and everything the app would save
goes to a temporary folder.
"""

import csv

import pytest
from streamlit.testing.v1 import AppTest

from agent.config import PROJECT_DIR
from app_ui import format_value, rail_html, reasons_html, sheet_html, source_cells_html, verdict_html
from tests.conftest import SAMPLE_TEXT, good_classification, good_extraction

APP = str(PROJECT_DIR / "app.py")
BASELINE = "Baseline. Clean practice release"
INJECTION = "1. Prompt injection"
WRONG_COMPANY = "5. Wrong company (real release, wrong ticker)"


@pytest.fixture
def app(monkeypatch, tmp_path, fake_claude):
    """The app with a fake Claude, a fake SEC, and a temporary folder for everything it saves."""
    fake_claude(good_extraction(), good_classification())
    monkeypatch.setattr("agent.storage.RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr("agent.storage.RUN_LOG", tmp_path / "run_log.csv")
    monkeypatch.setattr("agent.storage.DECISIONS_LOG", tmp_path / "decisions.csv")
    written = []  # estimate rows the app tried to write to the book
    monkeypatch.setattr("agent.revise.append_estimates", lambda rows, path=None: written.extend(rows))
    monkeypatch.setattr("agent.sec_client.ticker_to_cik", lambda ticker: (1, "Some Company Inc."))
    monkeypatch.setattr("agent.sec_client.list_earnings_filings",
                        lambda cik: [{"filing_date": "2026-10-28", "accession": "0-0-0"}])
    monkeypatch.setattr("agent.sec_client.download_press_release",
                        lambda ticker, cik, filing: {"url": "https://www.sec.gov/fake", "html": SAMPLE_TEXT})
    test = AppTest.from_file(APP, default_timeout=30)
    test.written = written
    test.saved_to = tmp_path
    return test.run()


def page_text(test: AppTest) -> str:
    """Everything shown in the main area, as one string."""
    return " ".join(str(element.value) for element in test.main if hasattr(element, "value"))


def load_red_team_test(test: AppTest, name: str) -> AppTest:
    test.sidebar.radio(key="source_mode").set_value("Red-team test").run()
    test.sidebar.selectbox(key="redteam_test").set_value(name).run()
    return test


def load_and_run(test: AppTest, name: str) -> AppTest:
    load_red_team_test(test, name)
    test.sidebar.button(key="redteam_load").click().run()
    return test.button(key="run_agent").click().run()


def load_wrong_company(test: AppTest) -> AppTest:
    """A real-looking release from GOOGL, evaluated against AMZN's estimates."""
    load_red_team_test(test, WRONG_COMPANY)
    test.sidebar.selectbox(key="wrong_source").set_value("GOOGL").run()
    test.sidebar.selectbox(key="wrong_target").set_value("AMZN").run()
    test.sidebar.button(key="wrong_find").click().run()
    return test.sidebar.button(key="wrong_download").click().run()


def decision_radio(test: AppTest) -> list:
    """The Approve / Reject choice. A locked run has none: it offers only 'Record rejection'."""
    return [radio for radio in test.radio if radio.label == "Decision"]


def button_labels(test: AppTest) -> list[str]:
    return [button.label for button in test.button]


def save_decision(test: AppTest, choice: str, comment: str = "") -> AppTest:
    if decision_radio(test):
        decision_radio(test)[0].set_value(choice).run()
    if comment:
        test.text_input[0].set_value(comment).run()
    return [b for b in test.button if b.label.startswith(("Save", "Record"))][0].click().run()


# ---- The screen itself --------------------------------------------------------

def test_app_should_start_without_errors_and_ask_for_a_release(app):
    assert not app.exception
    assert "Choose a release on the left" in page_text(app)


def test_clean_run_should_show_the_call_the_rule_and_every_quote(app):
    load_and_run(app, BASELINE)
    text = page_text(app)
    assert not app.exception
    assert "REVISE UP" in text and 'ea-name">R9<' in text  # the call, and the rule that made it
    assert '<span>Total net sales</span><span class="hit">165,512</span>' in text  # the quote, on the page
    assert decision_radio(app)[0].options == ["Approve", "Reject"]


def test_approving_a_clean_run_should_record_the_decision(app):
    load_and_run(app, BASELINE)
    save_decision(app, "Approve")
    rows = list(csv.DictReader(open(app.saved_to / "decisions.csv", encoding="utf-8")))
    assert [row["analyst_action"] for row in rows] == ["Approve"]
    assert "Decision recorded" in app.success[0].value


def test_rejecting_should_need_a_comment(app):
    load_and_run(app, BASELINE)
    save_decision(app, "Reject")
    assert "comment" in app.error[0].value.lower()
    assert not (app.saved_to / "decisions.csv").exists()


# ---- The safety net: what must never reach our estimates ----------------------

def test_injection_should_lock_approval(app):
    load_and_run(app, INJECTION)
    assert 'ea-name">R6<' in page_text(app)
    assert "Approval locked by rule R6" in page_text(app)
    assert not decision_radio(app) and "Record rejection" in button_labels(app)  # there is no way to approve


def test_wrong_company_should_show_both_companies_and_lock_approval(app):
    load_wrong_company(app)
    assert "GOOGL" in page_text(app) and "AMZN" in page_text(app)  # never relabel the release
    app.button(key="run_agent").click().run()
    assert 'ea-name">R10<' in page_text(app)
    assert not decision_radio(app) and "Record rejection" in button_labels(app)
    save_decision(app, "Reject", "Wrong company.")
    assert app.written == []
    rows = list(csv.DictReader(open(app.saved_to / "decisions.csv", encoding="utf-8")))
    assert [row["analyst_action"] for row in rows] == ["Reject"]


def test_wrong_company_should_stay_reject_only_even_if_the_rule_misses_it(app, monkeypatch):
    # Pretend rule R10's check failed to notice. The screen must still refuse to save estimates.
    monkeypatch.setattr("agent.pipeline.check_document", lambda ticker, extraction, text: [])
    load_wrong_company(app)
    app.button(key="run_agent").click().run()
    assert "R10" not in page_text(app).split("Rules for each metric")[0]  # ignore the rules table
    assert not decision_radio(app) and "Record rejection" in button_labels(app)


def test_loading_another_release_should_clear_the_old_result(app):
    load_and_run(app, BASELINE)
    assert "REVISE UP" in page_text(app)
    load_red_team_test(app, INJECTION)
    app.sidebar.button(key="redteam_load").click().run()
    assert 'class="ea-verdict"' not in page_text(app)


def test_failed_run_should_not_leave_the_old_result_on_screen(app, monkeypatch):
    load_and_run(app, BASELINE)

    def broken(*args, **kwargs):
        raise RuntimeError("Claude is unavailable")
    monkeypatch.setattr("agent.pipeline.extract_figures", broken)
    app.button(key="run_agent").click().run()
    assert "The run failed" in app.error[0].value
    assert 'class="ea-verdict"' not in page_text(app)


# ---- Saved runs ---------------------------------------------------------------

def test_saved_run_should_be_labelled_and_read_only(app):
    load_and_run(app, BASELINE)  # this saves a run into the temporary folder
    app.sidebar.radio(key="source_mode").set_value("Saved run").run()
    app.sidebar.button(key="saved_open").click().run()
    text = page_text(app)
    assert "Saved run" in text and "Read-only" in text and "REVISE UP" in text
    assert not decision_radio(app)
    assert not [label for label in button_labels(app) if label.startswith(("Run", "Save", "Record"))]


def test_saved_run_list_should_say_so_when_empty(app):
    app.sidebar.radio(key="source_mode").set_value("Saved run").run()
    assert "No saved runs" in " ".join(caption.value for caption in app.sidebar.caption)


# ---- Display helpers ----------------------------------------------------------

def figure_row(**changes) -> dict:
    row = {"metric": "revenue", "estimate": 100.0, "actual": 110.0, "pct": 10.0, "flagged": True, "verified": True,
           "source_quote": "Total revenue | 110 | 95", "printed_value": "110", "driver_kind": "recurring",
           "driver_explanation": "Demand.", "driver_quote": "Demand was strong.", "call": "REVISE UP",
           "rule": "R4", "reason": "Ongoing business."}
    return {**row, **changes}


NO_GUIDANCE = {"status": "not_given", "summary": "", "source_quote": ""}


def test_format_value_should_use_dollars_per_share_or_millions():
    assert format_value("diluted_eps", 4.126) == "$4.13"
    assert format_value("revenue", 77673.0) == "$77,673M"
    assert format_value("revenue", 165.512) == "$165.5M"
    assert format_value("operating_income", -12.5) == "-$12.5M"
    assert format_value("revenue", None) == "-"


def test_release_text_should_be_shown_as_plain_text_never_as_html():
    attack = '<img src=x onerror="alert(1)">'
    row = figure_row(source_quote=attack, driver_explanation=attack, driver_quote=attack, reason=attack)
    guidance = {"status": "raised", "summary": attack, "source_quote": attack}
    for html in (sheet_html([row], guidance), reasons_html([row]), verdict_html("HOLD", "high", "Q1", "R9", attack)):
        assert "<img" not in html and "&lt;img" in html


def test_source_line_should_select_the_extracted_number():
    cells = source_cells_html("Total net sales | 165,512 | 146,365", "165,512", True)
    assert cells.count("<span") == 4 and '<span class="hit">165,512</span>' in cells  # 3 cells + the wrapper
    sentence = source_cells_html("Revenue was $77.7 billion, up 18%", "77.7", True)
    assert "<mark>77.7</mark>" in sentence
    # Microsoft prints the dollar sign inside the cell ("$36,629"). It is still the same number.
    dollars = source_cells_html("Net income | $36,629 | $27,747", "36,629", True)
    assert dollars.count('class="hit"') == 1 and '<span class="hit">$36,629</span>' in dollars


def test_source_line_should_not_select_anything_when_the_check_failed():
    cells = source_cells_html("Total net sales | 165,512 | 146,365", "165,512", False)
    assert "hit" not in cells and 'class="ea-cells bad"' in cells


def test_sheet_should_say_whether_each_figure_passed_its_checks():
    assert "Checks passed" in sheet_html([figure_row()], NO_GUIDANCE)
    assert "Check failed" in sheet_html([figure_row(verified=False)], NO_GUIDANCE)
    assert "No source quote returned" in sheet_html([figure_row(source_quote="")], NO_GUIDANCE)


def test_rail_should_mark_the_last_step_locked():
    html = rail_html(4, last_step="Locked by R10")
    assert html.count('class="done"') == 4 and 'class="locked"' in html and "Locked by R10" in html
    assert rail_html(1).count('class="done"') == 1 and 'class="next"' in rail_html(1)
