"""HTML for the grids (deck list and reviewer bar). No aqt imports, so the
deck-list render can be timed headless (tests/perf_targets.py)."""

from __future__ import annotations

import html
import json

try:
    from .engine import COMPLETE, BatchEngine
except ImportError:  # imported as a top-level module (headless timing)
    from engine import COMPLETE, BatchEngine  # type: ignore[no-redef]

CMD = "batchrev:"


CSS = """
<style>
#brb-grid{margin:.6em auto 0;display:inline-block;text-align:start;font-size:90%}
#brb-grid .brb-head{cursor:pointer;opacity:.75;user-select:none}
#brb-grid.brb-min .brb-body{display:none}
.brb-row{margin:2px 0;display:flex;align-items:flex-start}
.brb-row.brb-hide{display:none}
.brb-name{user-select:none;flex:none;box-sizing:border-box;width:15em;margin-inline-end:.4em;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis;line-height:20px}
.brb-name.brb-kids{cursor:pointer}
.brb-row.brb-live .brb-name{font-weight:600}
.brb-mark{display:inline-block;width:1em;opacity:.7}
.brb-boxes{flex:1 1 auto;max-width:42em;white-space:normal;line-height:0}
.brb-wait{margin-inline-start:.6em;color:var(--state-learn);font-size:90%;line-height:20px;white-space:nowrap}
.brb-wait:empty{display:none}
.brb-box{display:inline-block;width:16px;height:16px;margin:2px 3px;border-radius:3px;
  vertical-align:middle;box-sizing:border-box;cursor:pointer;--brb-dark:#1d4ed8}
.brb-box.todo{background:#c9c9c9}
.brb-box.doing{background:#93c5fd}
.brb-box.done{background:var(--brb-dark)}
.brb-box.cur{outline:2px solid var(--brb-dark);outline-offset:1px}
.brb-row:not(.brb-live) .brb-box.cur{outline-style:dotted}
.nightMode .brb-box{--brb-dark:#2357d9}
.nightMode .brb-box.todo{background:#6b6b6b}
.nightMode .brb-box.doing{background:#7cb4f0}
#brb-rev{font-size:12px;line-height:16px;padding-top:3px;white-space:nowrap;overflow:hidden}
#brb-rev:empty{display:none}
#brb-rev .brb-box{width:12px;height:12px;margin:1px 2px}
</style>
"""

JS = """
<script>
function brbMin(){document.getElementById('brb-grid').classList.toggle('brb-min');pycmd('batchrev:min');return false;}
function brbShow(){var rows=document.querySelectorAll('#brb-grid .brb-row');var vis={};
 rows.forEach(function(r){var p=r.getAttribute('data-parent');
  var v=!p||(vis[p]&&document.getElementById('brb-row-'+p).classList.contains('brb-open'));
  vis[r.getAttribute('data-did')]=v;r.classList.toggle('brb-hide',!v);});}
function brbTog(did){var r=document.getElementById('brb-row-'+did);r.classList.toggle('brb-open');
 var m=r.querySelector('.brb-mark');if(m)m.textContent=r.classList.contains('brb-open')?'\u25be':'\u25b8';
 brbShow();pycmd('batchrev:exp:'+did);return false;}
</script>
"""


# Updates the existing box elements (class, tooltip, click action) instead of
# replacing them, so a click in progress (e.g. the second click of a double-click)
# still lands on the same element. Falls back to replacing when the layout changed.
PATCH_JS = """
window.brbPatch = window.brbPatch || function(old, html) {
  var t = document.createElement('div'); t.innerHTML = html;
  var src = t.querySelector('#' + old.id) || t;
  var ids = function(e){ return Array.from(e.querySelectorAll('.brb-row')).map(function(r){return r.id}).join(); };
  var ob = old.querySelectorAll('.brb-box'), nb = src.querySelectorAll('.brb-box');
  var os = old.querySelectorAll('.brb-wait'), ns = src.querySelectorAll('.brb-wait');
  if (ob.length !== nb.length || os.length !== ns.length || ids(old) !== ids(src)) return false;
  for (var i = 0; i < ob.length; i++) {
    ob[i].className = nb[i].className; ob[i].title = nb[i].title;
    ob[i].setAttribute('onclick', nb[i].getAttribute('onclick'));
    ob[i].setAttribute('ondblclick', nb[i].getAttribute('ondblclick'));
  }
  for (var j = 0; j < os.length; j++) os[j].textContent = ns[j].textContent;
  var orows = old.querySelectorAll('.brb-row'), nrows = src.querySelectorAll('.brb-row');
  for (var k = 0; k < orows.length; k++) orows[k].classList.toggle('brb-live', nrows[k].classList.contains('brb-live'));
  return true;
};
"""


def _boxes(row: dict, cmd: str) -> str:
    out = []
    for i, (status, done, total) in enumerate(row["boxes"]):
        cls = status + (" cur" if i == row["current"] and status != COMPLETE else "")
        if status == COMPLETE:
            title, act = f"Batch {i + 1} \u00b7 completed \u00b7 click to browse", "browse"
        elif i == row["current"]:
            title, act = f"Batch {i + 1} \u00b7 {done} / {total} done \u00b7 click to browse", "browse"
        else:
            verb = "select" if cmd == "select" else "switch"
            title, act = f"Batch {i + 1} \u00b7 {done} / {total} done \u00b7 click to {verb}", cmd
        click = (
            f" onclick=\"pycmd('{CMD}{act}:{row['did']}:{i}');return false;\""
            # some input paths deliver one click + dblclick: browse on dblclick too
            f" ondblclick=\"pycmd('{CMD}dbl:{row['did']}:{i}');return false;\""
        )
        out.append(f'<span class="brb-box {cls}" title="{title}"{click}></span>')
    return "".join(out)


def _waiting_text(eng: BatchEngine, did: int, label: str) -> str:
    """Anki's Learn column does not count a redo whose step is beyond the
    learn-ahead window, so the deck can look finished. Say that it is not."""
    n = len(eng.redos_not_shown_yet(did))
    return f"\u21bb {n} to redo \u00b7 open {label} and Study Now" if n else ""


def deck_grid_html(eng: BatchEngine) -> str:
    """The deck-list grid: a collapsible tree of the decks with batches today.
    Top-level rows show; a deck's name shows/hides its direct children's rows
    (expansion persists per profile). Every row is in the page (hidden ones
    with brb-hide), so in-place updates keep the layout and the scroll position."""
    rows = eng.grid()
    if not rows:
        return ""
    ui = eng.state["ui"]
    expanded = set(ui["expanded"])
    visible: dict[int, bool] = {}
    level: dict[int, int] = {}
    body = []
    for row in rows:  # parents come before their children (deck list order)
        did, parent = row["did"], row["parent"]
        visible[did] = parent is None or (visible.get(parent, False) and parent in expanded)
        level[did] = 0 if parent is None else level.get(parent, 0) + 1
        cls = "brb-row" + (" brb-open" if did in expanded and row["children"] else "") \
            + (" brb-hide" if not visible[did] else "") + (" brb-live" if row["live"] else "")
        if row["children"]:
            mark = "\u25be" if did in expanded else "\u25b8"
            name = (f'<span class="brb-name brb-kids" style="padding-inline-start:{level[did]}em" '
                    f'title="{html.escape(row["name"])}" onclick="return brbTog({did});">'
                    f'<span class="brb-mark">{mark}</span>{html.escape(row["label"])}</span>')
        else:
            name = (f'<span class="brb-name" style="padding-inline-start:{level[did]}em" '
                    f'title="{html.escape(row["name"])}"><span class="brb-mark"></span>{html.escape(row["label"])}</span>')
        wait = html.escape(_waiting_text(eng, did, row["label"])) if row["live"] else ""
        body.append(
            f'<div class="{cls}" id="brb-row-{did}" data-did="{did}" data-parent="{parent or ""}">'
            f'{name}<span class="brb-boxes">{_boxes(row, "select")}</span>'
            f'<span class="brb-wait">{wait}</span></div>'
        )
    minimized = " brb-min" if ui["minimized"] else ""
    return (
        f'<div id="brb-grid" class="{minimized}">{CSS}{JS}'
        f'<div class="brb-head" onclick="return brbMin();">Batches</div>'
        f'<div class="brb-body">{"".join(body)}</div></div>'
    )




# The day's totals while batching is on (deck list, overview, reviewer bar)
##########################################################################
# Each function rewrites Anki's (or the other add-on's) own markup only if it is
# exactly what is expected; otherwise it returns None and the caller leaves the
# screen as it is (or, on the overview, adds a separate line).

import re  # noqa: E402

BATCH_COLOUR = "#9D00FF"

_DECK_ROW = re.compile(r"<tr class='deck[^']*' id='(\d+)'")
_DECK_COUNTS = re.compile(
    r'(<td align=end><span class="(?:new-count|zero-count)">\d+</span></td>)'
    r'<td align=end><span class="(?:learn-count|zero-count)">\d+</span></td>'
    r'<td align=end><span class="(?:review-count|zero-count)">\d+</span></td>'
    r"(?=<td align=center class=opts>)")
_DECK_HEAD = "<th class=optscol></th>"


def _count_span(n: int, klass: str) -> str:
    # as Anki's deck list: a zero is drawn in the gray "zero-count" style
    return f'<span class="{klass if n else "zero-count"}">{int(n)}</span>'


def batch_span(n: int, zero_gray: bool = True) -> str:
    if n or not zero_gray:
        return f'<span class="brb-batch-count" style="color:{BATCH_COLOUR}">{int(n)}</span>'
    return f'<span class="zero-count brb-batch-count">{int(n)}</span>'


def deck_tree_html(tree: str, numbers: dict) -> str | None:
    """Anki's deck-list table with Learn / Due replaced by `numbers`
    ({did: (new, learn, due, batch)}; New is left as Anki drew it) and a Batch
    column added after Due.
    None if the markup is not exactly Anki's (nothing is changed then)."""
    if tree.count(_DECK_HEAD) != 1 or "brb-batch-count" in tree:
        return None
    starts = [(m.start(), int(m.group(1))) for m in _DECK_ROW.finditer(tree)]
    if not starts or _DECK_HEAD not in tree[: starts[0][0]]:
        return None  # (the heading must be above the rows: all or nothing)
    out = [tree[: starts[0][0]].replace(
        _DECK_HEAD, f'<th class=count>Batch</th>\n{_DECK_HEAD}')]
    for i, (start, did) in enumerate(starts):
        row = tree[start: starts[i + 1][0] if i + 1 < len(starts) else len(tree)]
        found = list(_DECK_COUNTS.finditer(row))
        if len(found) != 1 or did not in numbers:
            return None
        new, learn, due, batch = numbers[did]
        m = found[0]
        cells = m.group(1) + "".join(f"<td align=end>{s}</td>" for s in (
            _count_span(learn, "learn-count"), _count_span(due, "review-count"), batch_span(batch)))
        out.append(row[: m.start()] + cells + row[m.end():])
    return "".join(out)


_ANKI_ROW = r"(<span class={k}>)(\d+)(</span>\s*<span class=bury-count title=\"[^\"]*\">)([^<]*)(</span>)"
_MOS_ROW = (r'(<td class="col2 {k}">)(\d+)(</td>\s*<td class="col3 percent">)([^<]*)'
            r'(</td>\s*<td class="col4 percent">)([^<]*)(</td>\s*</tr>)')


def _one(pattern: str, text: str) -> re.Match | None:
    found = list(re.finditer(pattern, text))
    return found[0] if len(found) == 1 else None


def _percent(value: int, whole: int) -> str:
    return f"{(value / whole if whole else 0.0):.0%}"  # (the other add-on's own format)


def overview_table_html(table: str, new: int, learn: int, due: int, batch: int) -> tuple[str, str]:
    """(table, kind): the overview's count table with Learning / Review replaced
    and a Batch line under Review (New, and every label, as they were drawn). kind "anki" (Anki's own table),
    "mos" (the More Overview Stats table) or "none" (not recognised: left
    exactly as it is)."""
    if "brb-batch-row" in table:
        return table, "done"  # (already rewritten)
    mos = [_one(_MOS_ROW.format(k=k), table) for k in ("learning", "review")]
    total = _one(r'<td class="col2 total">(\d+)</td>', table)
    suspended = _one(r'<td class="col2 suspended">(\d+)</td>', table)
    if all(mos) and total and suspended:
        whole, active = int(total.group(1)), int(total.group(1)) - int(suspended.group(1))
        out = table
        for k, value in (("review", due), ("learning", learn)):  # (last first: offsets stay valid)
            m = _one(_MOS_ROW.format(k=k), out)
            if m is None:
                break
            row = (m.group(1) + str(int(value)) + m.group(3) + _percent(value, whole) + m.group(5)
                   + _percent(value, active) + m.group(7))
            if k == "review":
                row += (f'\n        <tr class="brb-batch-row">\n'
                        f'            <td class="col1">Batch:</td>\n'
                        f'            <td class="col2" style="font-weight:bold;color:{BATCH_COLOUR}">'
                        f'<span class="brb-batch-count">{int(batch)}</span></td>\n'
                        f'            <td class="col3 percent">{_percent(batch, whole)}</td>\n'
                        f'            <td class="col4 percent">{_percent(batch, active)}</td>\n'
                        f'        </tr>')
            out = out[: m.start()] + row + out[m.end():]
        else:
            return out, "mos"
    anki = [_one(_ANKI_ROW.format(k=k), table) for k in ("learn-count", "review-count")]
    if all(anki):
        out = table
        for k, value in (("review-count", due), ("learn-count", learn)):
            m = _one(_ANKI_ROW.format(k=k), out)
            if m is None:
                break
            # (Anki's gray "+N" compares the deck list with the study queue; the
            # number shown here is already the deck list's, so it is left empty)
            row = m.group(1) + str(int(value)) + m.group(3) + m.group(5)
            if k == "review-count":
                end = out.find("</tr>", m.end())
                if end < 0:
                    break
                end += len("</tr>")
                row += out[m.end(): end] + (
                    f'\n<tr class="brb-batch-row">\n    <td>Batch:</td>\n    <td>\n'
                    f'        <b>\n            {batch_span(batch, zero_gray=False)}\n'
                    f'            <span class=bury-count></span>\n        </b>\n    </td>\n</tr>')
                out = out[: m.start()] + row + out[end:]
            else:
                out = out[: m.start()] + row + out[m.end():]
        else:
            return out, "anki"
    return table, "none"


def overview_table_without_counts(table: str) -> bool:
    """A table that has no count rows to rewrite, and is not a markup problem:
    the More Overview Stats "No cards found." text or its finished-deck table."""
    return "No cards found." in table or ('class="col2 total"' in table and 'class="col2 review"' not in table)


_REMAINING = re.compile(
    r"<span class=new-count>(<u>)?(\d+)(?:</u>)?</span> \+\s*"
    r"<span class=learn-count>(<u>)?(\d+)(?:</u>)?</span> \+\s*"
    r"<span class=review-count>(<u>)?(\d+)(?:</u>)?</span>")


def remaining_html(text: str, new: int, learn: int, due: int, batch: int,
                   hide_total: bool = False) -> str | None:
    """The reviewer's "new + learn + due" line with the Batch number: "New +
    Learn + Due (Batch)", or with hide_total "New + Learn + Batch" (Batch in
    Due's place). New as Anki drew it; Learn/Due replaced. The underline (the
    current card's kind) stays where Anki put it, and Batch is underlined too
    when Due is (the current card is a review). The Batch number carries
    data-brb-total, which the eye button (EYE_HEAD) reads. None if the markup
    is not exactly Anki's."""
    if "brb-batch-count" in text:
        return text  # (already rewritten: a second wrapper around the same line)
    found = list(_REMAINING.finditer(text))
    if len(found) != 1:
        return None
    m = found[0]
    u = lambda opened, n: f"<u>{int(n)}</u>" if opened else str(int(n))  # noqa: E731
    # (Anki's own <u> inside the coloured span: the line takes the number's colour)
    batch_number = (f'<span class="brb-batch-count" data-brb-total="{"hidden" if hide_total else "shown"}" '
                    f'style="color:{BATCH_COLOUR}">{u(m.group(5), batch)}</span>')
    line = (f"<span class=new-count>{u(m.group(1), m.group(2))}</span> +\n"
            f"<span class=learn-count>{u(m.group(3), learn)}</span> +\n")
    if hide_total:
        line += batch_number
    else:
        line += f"<span class=review-count>{u(m.group(5), due)}</span> ({batch_number})"
    return text[: m.start()] + line + text[m.end():]


# The eye button left of the reviewer's count line: shows / hides the day's Due
# total. Anki puts the line inside its Show Answer button, so the eye is not
# written into the line (a button inside a button would end Anki's button):
# it is added next to that button, in the same cell, and placed level with the
# line whenever the bar's middle part changes. It appears only beside a line
# this add-on rewrote (data-brb-total), never on the answer side or the pause
# screen. A mouse press does not move the focus to it; the click asks Python
# to switch, which redraws the line and gives the focus back to the card.
_EYE_OPEN = ('<svg viewBox="0 0 24 16" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" '
             'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
             '<path d="M1.5 8C4.2 3.6 7.8 1.5 12 1.5S19.8 3.6 22.5 8C19.8 12.4 16.2 14.5 12 14.5S4.2 12.4 1.5 8Z"/>'
             '<circle cx="12" cy="8" r="2.8"/></svg>')
_EYE_SHUT = _EYE_OPEN.replace("</svg>", '<path d="M3.5 1 20.5 15"/></svg>')
EYE_TITLES = {"shown": "Hide total reviews", "hidden": "Show total reviews"}

EYE_HEAD = """
<style>
#brb-eye{all:unset;position:absolute;box-sizing:content-box;display:inline-flex;align-items:center;
  justify-content:center;padding:2px;margin:0;min-width:0;border-radius:3px;cursor:pointer;
  color:var(--fg-subtle,#808080);font-size:small;line-height:0;opacity:.85}
#brb-eye:hover{opacity:1}
#brb-eye:focus-visible{outline:1px solid var(--border-focus,#3b82f6)}
#brb-eye svg{display:block;width:1.15em;height:.77em}
</style>
<script>
(function(){
if (window.brbEye) return;
var EYE = {shown: [%(shown_title)s, %(open)s], hidden: [%(hidden_title)s, %(shut)s]};
function place(){
  var line = document.querySelector('#ansbut .stattxt');
  var mark = line && line.querySelector('.brb-batch-count[data-brb-total]');
  var b = document.getElementById('brb-eye');
  if (!mark) { if (b) b.remove(); return; }
  var cell = document.getElementById('ansbut').parentNode;
  if (!b || b.parentNode !== cell) {
    if (b) b.remove();
    b = document.createElement('button');
    b.id = 'brb-eye'; b.type = 'button';
    b.addEventListener('mousedown', function(e){ e.preventDefault(); });
    b.addEventListener('click', function(e){
      e.preventDefault(); e.stopPropagation(); b.blur(); pycmd('batchrev:eye'); });
    cell.appendChild(b);
  }
  var state = mark.getAttribute('data-brb-total') === 'hidden' ? 'hidden' : 'shown';
  if (b.getAttribute('data-state') !== state) {
    b.setAttribute('data-state', state);
    b.title = EYE[state][0]; b.setAttribute('aria-label', EYE[state][0]);
    b.innerHTML = EYE[state][1];
  }
  var c = cell.getBoundingClientRect(), l = line.getBoundingClientRect(), e = b.getBoundingClientRect();
  b.style.right = (c.left + cell.clientLeft + cell.clientWidth - l.left + 3) + 'px';
  b.style.top = (l.top - c.top - cell.clientTop + (l.height - e.height) / 2) + 'px';
}
window.brbEye = place;
function start(){
  new MutationObserver(place).observe(document.getElementById('middle') || document.body,
                                      {childList: true, subtree: true, characterData: true});
  window.addEventListener('resize', place);
  place();
}
if (document.body) start(); else document.addEventListener('DOMContentLoaded', start);
})();
</script>
""" % {"shown_title": json.dumps(EYE_TITLES["shown"]), "hidden_title": json.dumps(EYE_TITLES["hidden"]),
       "open": json.dumps(_EYE_OPEN), "shut": json.dumps(_EYE_SHUT)}
