"""How things LOOK in the app: the verdict, the five-step rail, the figures sheet.

Only presentation lives here. Nothing in this file reads a release, does maths or decides
anything; it just turns a finished result into HTML for app.py to show.

The look is an analyst's review sheet, borrowing from the tool analysts already live in:
  - the figures sit in one ruled sheet (one table), not separate boxes
  - each source quote is drawn as a row of cells, with the extracted number "selected"
  - the rule that made the call is shown like a formula bar: the rule's name, then its reason
  - a locked approval is hatched, like protected cells
Colour is rationed so it keeps its meaning: the page is black on white, and colour appears
only on the verdict, on pass/fail marks and on the one thing to do next.

One safety rule: release text is untrusted (the red-team files prove it), so every piece of
text that goes into HTML passes through escape() first. That shows it as plain text and stops
a release from sneaking working HTML into our page.
"""

from datetime import datetime
from html import escape

from agent.schemas import METRICS

# The CSS class that colours each call the rules can make.
CALL_CLASS = {"REVISE UP": "up", "REVISE DOWN": "down", "HOLD": "hold", "NEEDS REVIEW": "review"}

# The five steps from slide 2 of the presentation, each saying who does what.
STEPS = ["SEC pulls the release", "Claude reads it", "Code checks it", "Code makes the call", "A person approves"]

CSS = """<style>
:root {--ink:#17212B; --muted:#526170; --grid:#D5DBE1; --tint:#F3F4F6; --green:#1D6F42; --select:#E6F2EA;
       --up:#17643B; --down:#B42318; --hold:#344054; --review:#8A4B00;
       --mono:'IBM Plex Mono', ui-monospace, Menlo, Consolas, monospace;}
[data-testid="stMainBlockContainer"] {padding-top:2rem; padding-bottom:3rem; max-width:1500px;}
.ea-product {font-size:1rem; font-weight:600; color:var(--muted); margin:-0.5rem 0 1rem 0;}
.ea-head .name {font-size:1.9rem; font-weight:700; line-height:1.15; color:var(--ink);}
.ea-head .tk {font-family:var(--mono); font-size:1.1rem; font-weight:500; color:var(--muted); margin-left:0.6rem;}
.ea-head .sub {font-size:1rem; color:var(--muted); margin-top:0.15rem;}
.ea-rail {display:flex; gap:6px; list-style:none; padding:0; margin:0.8rem 0 1.2rem 0;}
.ea-rail li {flex:1; margin:0; padding:6px 0 0 0; border-top:3px solid var(--grid); color:var(--muted); line-height:1.3;}
.ea-rail .what {display:block; font-size:0.96rem; font-weight:600; white-space:nowrap;}
.ea-rail .state {display:block; font-size:0.84rem; min-height:1.1rem;}
.ea-rail li.done {border-top-color:var(--ink); color:var(--ink);}
.ea-rail li.next {border-top-color:var(--green); color:var(--green);}
.ea-rail li.next .state {font-weight:700;}
.ea-rail li.locked {border-top-color:var(--down); color:var(--down);}
.ea-rail li.locked .state {font-weight:700;}
.ea-verdict {margin:0 0 1.2rem 0;}
.ea-verdict .word {font-size:3.5rem; font-weight:700; line-height:1; letter-spacing:-0.015em;}
.ea-verdict .meta {font-size:1rem; color:var(--muted); margin:0.45rem 0 0.65rem 0;}
.ea-fbar {display:flex; border:1px solid var(--grid); font-size:1.08rem; color:var(--ink);}
.ea-fbar .ea-name {font-family:var(--mono); font-weight:600; padding:8px 16px; border-right:1px solid var(--grid); background:var(--tint); white-space:nowrap;}
.ea-fbar .fx {font-family:Georgia, 'Times New Roman', serif; font-style:italic; color:var(--muted); padding:8px 12px; border-right:1px solid var(--grid);}
.ea-fbar .why {padding:8px 14px; flex:1;}
.up {color:var(--up);} .down {color:var(--down);} .hold {color:var(--hold);} .review {color:var(--review);}
.ea-sheet {width:100%; border-collapse:collapse; border:1px solid var(--grid); margin:0 0 0.5rem 0; color:var(--ink);}
.ea-sheet th, .ea-sheet td {border:1px solid var(--grid); padding:8px 9px;}
.ea-sheet thead th {background:var(--tint); font-size:0.88rem; font-weight:600; color:var(--muted); text-align:right;}
.ea-sheet thead th:first-child, .ea-sheet thead th:last-child {text-align:left;}
.ea-sheet tr.fig th {text-align:left; font-size:1.08rem; font-weight:600; white-space:nowrap; border-bottom:none;}
.ea-sheet tr.fig td {font-family:var(--mono); font-size:1.15rem; font-weight:500; text-align:right; white-space:nowrap; border-bottom:none;}
.ea-sheet tr.fig td.call {font-family:inherit; font-size:0.92rem; font-weight:700; text-align:left; white-space:normal; line-height:1.5;}
.ea-sheet tr.fig td.call span {display:inline-block; white-space:nowrap;}
.ea-sheet tr.fig td.wide {white-space:normal; font-weight:600;}
.ea-sheet tr.fig td.wide span {display:inline; white-space:normal;}  /* a long guidance sentence must wrap, not widen the sheet */
.ea-sheet td.plain {color:var(--ink);}
.ea-rule {font-family:var(--mono); font-size:0.82rem; font-weight:500; color:var(--muted); border:1px solid var(--grid); padding:0 6px; margin-left:7px;}
.ea-sheet tr.src td {border-top:none; padding:0 9px 10px 9px; font-size:0.92rem;}
.ea-src {display:flex; align-items:center; gap:12px; flex-wrap:wrap;}
.ea-src .mark {font-weight:600; white-space:nowrap;}
.ea-src .mark.ok {color:var(--up);} .ea-src .mark.bad {color:var(--down);}
.ea-cells {display:inline-flex; flex-wrap:wrap; font-family:var(--mono); font-size:0.95rem;}
.ea-cells span {border:1px solid var(--grid); margin-left:-1px; padding:3px 11px; background:#FFFFFF; white-space:pre-wrap; word-break:break-word;}
.ea-cells span.hit {outline:2px solid var(--green); outline-offset:-1px; background:var(--select); font-weight:600; position:relative; z-index:1;}
.ea-cells mark {background:var(--select); outline:2px solid var(--green); padding:0 3px; font-weight:600; color:inherit;}
.ea-cells.bad span {border-color:var(--down); color:var(--down);}
.ea-foot {font-size:0.86rem; color:var(--muted); margin:0 0 0.8rem 0;}
.ea-notice {border-left:3px solid var(--grid); padding:2px 0 2px 12px; margin:0 0 1.1rem 0; font-size:1rem; color:var(--ink);}
.ea-notice b {margin-right:0.6rem;}
.ea-notice.redteam {border-color:var(--review);} .ea-notice.redteam b {color:var(--review);}
.ea-notice.saved {border-color:var(--hold);} .ea-notice.saved b {color:var(--hold);}
.ea-pane {font-size:1.25rem; font-weight:700; color:var(--ink); margin:0 0 0.2rem 0;}
.ea-locked {border:1.5px solid var(--down); margin:0.3rem 0 0.9rem 0; color:var(--ink); font-size:0.96rem; line-height:1.45;}
.ea-locked .hatch {height:14px; border-bottom:1.5px solid var(--down);
                   background:repeating-linear-gradient(-45deg, #FFFFFF, #FFFFFF 5px, var(--down) 5px, var(--down) 7px);}
.ea-locked .body {padding:11px 14px 13px 14px;}
.ea-locked .title {font-size:1.25rem; font-weight:700; color:var(--down); margin-bottom:4px; line-height:1.25;}
.ea-empty {margin-top:1.4rem; font-size:1.15rem; color:var(--muted); max-width:46rem;}
.ea-why {font-size:0.98rem; color:var(--ink); margin:0 0 0.9rem 0;}
.ea-why .head {font-weight:600;}
.ea-why .muted {color:var(--muted);}
.ea-flags {font-size:0.98rem; color:var(--ink); margin:0; padding-left:1.15rem;}
</style>"""


def format_value(metric: str, value: float | None) -> str:
    """Show a figure the way an analyst would read it: $4.13 for EPS, $77,673M or $165.5M for the rest."""
    if value is None:
        return "-"
    sign = "-" if value < 0 else ""
    if METRICS[metric]["unit"] == "USD per share":
        return f"{sign}${abs(value):,.2f}"
    if abs(value) >= 1000:  # big numbers are easier to read on a projector without the decimal
        return f"{sign}${abs(value):,.0f}M"
    return f"{sign}${abs(value):,.1f}M"


def nice_date(text: str) -> str:
    """2026-10-28 -> 28 Oct 2026. Anything that is not a date (a file name, say) is returned unchanged."""
    try:
        return datetime.strptime(text[:10], "%Y-%m-%d").strftime("%d %b %Y").lstrip("0")
    except ValueError:
        return text


def head_html(name: str, ticker: str, sub: str) -> str:
    """The page heading: whose release this is, and where it came from."""
    code = f'<span class="tk">{escape(ticker)}</span>' if ticker else ""
    return (f'<div class="ea-head"><div class="name">{escape(name)}{code}</div>'
            f'<div class="sub">{escape(sub)}</div></div>')


def rail_html(done: int, last_step: str = "", first_step: str = "") -> str:
    """The five-step rail. `done` is how many steps are finished (0 to 5).

    `last_step` overrides the wording under step 5, e.g. "Locked by R10" or "Rejected".
    `first_step` overrides the wording of step 1 when the release did not come from the SEC.
    """
    items = []
    for number, action in enumerate(STEPS, start=1):
        if number == 1 and first_step:
            action = first_step
        if number == 5 and last_step.startswith("Locked"):
            kind, status = "locked", last_step
        elif number <= done:
            kind, status = "done", (last_step if number == 5 and last_step else "✓ Done")
        elif number == done + 1:
            kind, status = "next", "Next"
        else:
            kind, status = "waiting", ""
        items.append(f'<li class="{kind}"><span class="what">{number}. {escape(action)}</span>'
                     f'<span class="state">{escape(status)}</span></li>')
    return '<ol class="ea-rail">' + "".join(items) + "</ol>"


def verdict_html(call: str, confidence: str, period: str, rule: str, reason: str) -> str:
    """The headline call, then a 'formula bar': the name of the rule that decided, and its reason."""
    return (
        f'<div class="ea-verdict"><div class="word {CALL_CLASS.get(call, "hold")}">{escape(call)}</div>'
        f'<div class="meta">{escape(confidence.title())} confidence, {escape(period)}. '
        "A fixed rule made this call, not Claude.</div>"
        f'<div class="ea-fbar"><span class="ea-name">{escape(rule)}</span><span class="fx">fx</span>'
        f'<span class="why">{escape(reason)}</span></div></div>'
    )


def flags_html(flags: list[str]) -> str:
    """The list of things to check. Flags can repeat text from the release, so they are escaped."""
    return '<ul class="ea-flags">' + "".join(f"<li>{escape(flag)}</li>" for flag in flags) + "</ul>"


def notice_html(kind: str, label: str, text: str) -> str:
    """A one-line notice under the heading. kind is 'redteam' or 'saved'."""
    return f'<div class="ea-notice {kind}"><b>{escape(label)}</b>{escape(text)}</div>'


def locked_html(title: str, text: str) -> str:
    """The hatched 'protected cells' block shown when nothing may be saved from a run."""
    return (f'<div class="ea-locked"><div class="hatch"></div><div class="body">'
            f'<div class="title">{escape(title)}</div>{escape(text)}</div></div>')


def source_cells_html(quote: str, printed_value: str, ok: bool) -> str:
    """Draw the quoted line as spreadsheet cells and 'select' the number that was extracted from it.

    Lines from financial tables arrive as "Total net sales | 165,512 | 146,365", so each part
    becomes a cell. A sentence becomes one cell with the number marked inside it.
    """
    parts = [part.strip() for part in quote.split("|")] if "|" in quote else [quote.strip()]
    cells, marked = [], False
    for part in parts:
        # Some releases print the dollar sign inside the cell ("$36,629"); it is the same number.
        if ok and not marked and printed_value and part.replace("$", "").strip() == printed_value:
            cells.append(f'<span class="hit">{escape(part)}</span>')
            marked = True
        elif ok and not marked and printed_value and len(parts) == 1 and printed_value in part:
            before, after = part.split(printed_value, 1)
            cells.append(f"<span>{escape(before)}<mark>{escape(printed_value)}</mark>{escape(after)}</span>")
            marked = True
        else:
            cells.append(f"<span>{escape(part)}</span>")
    return f'<span class="ea-cells{"" if ok else " bad"}">{"".join(cells)}</span>'


def _figure_rows(row: dict) -> str:
    """Two table rows for one figure: the numbers, then the line of the release they came from."""
    metric = row["metric"]
    kind = CALL_CLASS.get(row["call"], "hold")
    pct = f"{row['pct']:+.1f}%" if row["pct"] is not None else "-"
    # Colour the variance only when it is big enough to matter, so colour keeps its meaning.
    pct_class = ("up" if row["pct"] > 0 else "down") if row.get("flagged") and row["pct"] else "plain"
    if not row["source_quote"]:
        source = '<span class="mark bad">&#10007; No source quote returned</span>'
    elif row["verified"]:
        source = ('<span class="mark ok">&#10003; Checks passed</span>'
                  + source_cells_html(row["source_quote"], row["printed_value"], True))
    else:
        source = ('<span class="mark bad">&#10007; Check failed</span>'
                  + source_cells_html(row["source_quote"], row["printed_value"], False))
    return (
        f'<tr class="fig"><th>{escape(METRICS[metric]["label"])}</th>'
        f'<td>{format_value(metric, row["actual"])}</td><td>{format_value(metric, row["estimate"])}</td>'
        f'<td class="{pct_class}">{pct}</td>'
        f'<td class="call"><span class="{kind}">{escape(row["call"])}</span><span class="ea-rule">{escape(row["rule"])}</span></td></tr>'
        f'<tr class="src"><td colspan="5"><div class="ea-src">{source}</div></td></tr>'
    )


def sheet_html(rows: list[dict], guidance: dict) -> str:
    """All four figures in one ruled sheet, each followed by the line it came from. Guidance is the last row."""
    body = "".join(_figure_rows(row) for row in rows)
    if guidance.get("source_quote"):
        status = guidance["status"].replace("_", " ").capitalize()
        body += (
            f'<tr class="fig"><th>Guidance</th><td class="call wide" colspan="4">{escape(status)}. '
            f'<span style="font-weight:400">{escape(guidance["summary"])}</span></td></tr>'
            '<tr class="src"><td colspan="5"><div class="ea-src"><span class="mark ok">&#10003; Checks passed</span>'
            f'{source_cells_html(guidance["source_quote"], "", True)}</div></td></tr>'
        )
    return ('<table class="ea-sheet"><thead><tr><th>Figure</th><th>Reported</th><th>Our estimate</th>'
            f"<th>Variance</th><th>Call and rule</th></tr></thead><tbody>{body}</tbody></table>")


def reasons_html(rows: list[dict]) -> str:
    """For each figure: the rule's reason, and Claude's reading of why the figure moved (with its quote)."""
    parts = []
    for row in rows:
        text = (f'<div class="ea-why"><span class="head">{escape(METRICS[row["metric"]]["label"])}, '
                f'rule {escape(row["rule"])}.</span> {escape(row["reason"])}')
        if row["driver_explanation"]:
            # Claude's explanation is checked separately from the figure, so it is labelled as Claude's.
            kind = row["driver_kind"].replace("_", "-")
            text += f'<br><span class="muted">Claude\'s reading ({escape(kind)}): {escape(row["driver_explanation"])}</span>'
            if row["driver_quote"]:
                text += "<br>" + source_cells_html(row["driver_quote"], "", True)
        parts.append(text + "</div>")
    return "".join(parts)
