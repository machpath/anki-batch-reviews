"""The day's totals (Learn, Due) as Anki itself would show them with batching OFF, worked out
without restoring anything (display only: reads, never writes). No aqt imports.

How Anki's deck list counts (v3 scheduler): every deck's own cards are counted
(DeckTreeNode.new_uncapped, review_uncapped, interday_learning_uncapped and
intraday_learning are a deck's own cards, not its subtree's). Going up the tree,
each deck adds its children's already-limited counts to its own and applies its
remaining daily limits: interday learning first, then reviews, then new cards,
which are also held to what is left of the review limit unless "New cards ignore
review limit" is on (studied new cards then also use up review limit). Intraday
learning is never limited. With "Limits start from top" each deck's remaining
limits are first capped by those of every deck above it. A filtered deck has no
limits of its own (9999).

The cards the add-on hides (queue -2) are simply missing from Anki's counts. They
are added back here, each by the queue it would get back, to its deck's own
counts, and the limits are applied again.

Self-check, every time: the same limit rules applied to Anki's own current counts
must give exactly Anki's own current numbers for every deck. If they do not (an
Anki whose limits work in a way this file does not know), nothing is returned and
the screens keep Anki's own numbers.
"""

from __future__ import annotations

import time
from typing import Any

HIDDEN_QUEUE = -2
FILTERED_LIMIT = 9999  # a filtered deck's "remaining limits" in Anki

# DeckTreeNode fields this relies on (checked by compat.display_problems())
TREE_FIELDS = ("deck_id", "children", "filtered", "new_count", "learn_count", "review_count",
               "new_uncapped", "review_uncapped", "interday_learning_uncapped", "intraday_learning")


def restored_queue(ledger_entry: list, ctype: int, due: int, mod: int, usn: int, same_day: bool) -> int | None:
    """The queue a hidden card would get back (engine._unhide / recover.py's
    rule), or None if a restore would leave it alone. Unchanged since it was
    hidden: its recorded queue. Changed since (flag, reschedule, other add-on):
    the queue Anki's own unbury gives (rslib Card::restore_queue_from_type),
    but for a ledger of another day only exact matches are restored."""
    orig_queue, orig_mod, orig_usn = ledger_entry[:3]
    if (mod, usn) == (orig_mod, orig_usn):
        return int(orig_queue)
    if not same_day:
        return None
    return {0: 0, 2: 2}.get(ctype, 1 if due > 1_000_000_000 else 3)


def remaining_limits(deck: dict, conf: dict | None, today: int, ignore_review_limit: bool) -> tuple[int, int, bool]:
    """(reviews, new cards, new capped to reviews) still allowed today for one
    deck, before any card is counted (rslib RemainingLimits)."""
    if deck.get("dyn") or conf is None:
        # (a normal deck whose preset is missing, e.g. deleted before a Check
        # Database: Anki's deck list then applies no limits either, measured)
        return FILTERED_LIMIT, FILTERED_LIMIT, True

    def current(key: str, base: int) -> int:
        today_only = deck.get(key + "Today")
        if isinstance(today_only, dict) and today_only.get("today") == today:
            return int(today_only.get("limit") or 0)
        if deck.get(key) is not None:
            return int(deck[key])
        return int(base)

    def studied(key: str) -> int:
        day, n = (deck.get(key) or [0, 0])[:2]
        return int(n) if day == today else 0

    review = current("reviewLimit", conf["rev"]["perDay"]) - studied("revToday")
    new = current("newLimit", conf["new"]["perDay"]) - studied("newToday")
    if not ignore_review_limit:
        review -= studied("newToday")
        new = min(new, review)
    return max(review, 0), max(new, 0), not ignore_review_limit


def _nodes(tree: Any) -> list[tuple[Any, Any]]:
    """[(node, parent node or None)] for every deck, parents first."""
    out: list[tuple[Any, Any]] = []
    stack = [(child, None) for child in reversed(tree.children)]
    while stack:
        node, parent = stack.pop()
        out.append((node, parent))
        stack.extend((child, node) for child in reversed(node.children))
    return out


def own_counts(tree: Any) -> dict[int, list[int]]:
    """did -> [new, review, interday learning, intraday learning] of the deck's own cards."""
    return {n.deck_id: [n.new_uncapped, n.review_uncapped, n.interday_learning_uncapped, n.intraday_learning]
            for n, _ in _nodes(tree)}


def apply_limits(tree: Any, own: dict[int, list[int]], limits: dict[int, tuple[int, int, bool]],
                 from_top: bool) -> dict[int, tuple[int, int, int]]:
    """did -> (new, learn, review) as Anki's deck list shows them for these own counts."""
    nodes = _nodes(tree)
    eff: dict[int, tuple[int, int, bool]] = {}
    for node, parent in nodes:  # parents first
        lim = limits.get(node.deck_id, (FILTERED_LIMIT, FILTERED_LIMIT, True))
        if from_top and parent is not None:
            up = eff[parent.deck_id]
            lim = (min(lim[0], up[0]), min(lim[1], up[1]), lim[2])
        eff[node.deck_id] = lim
    sums: dict[int, list[int]] = {}
    out: dict[int, tuple[int, int, int]] = {}
    for node, parent in reversed(nodes):  # children first
        c = [a + b for a, b in zip(own.get(node.deck_id, [0, 0, 0, 0]), sums.get(node.deck_id, [0, 0, 0, 0]))]
        new, review, inter, intra = c
        rev_left, new_left, cap_new = eff[node.deck_id]
        inter = min(inter, rev_left)
        rev_left -= inter
        review = min(review, rev_left)
        new = min(new, new_left)
        if cap_new:
            new = min(new, rev_left - review)
        out[node.deck_id] = (new, intra + inter, review)
        if parent is not None:
            acc = sums.setdefault(parent.deck_id, [0, 0, 0, 0])
            for i, v in enumerate((new, review, inter, intra)):
                acc[i] += v
    return out


def _ids(cids) -> str:
    return "(" + ",".join(str(int(c)) for c in cids) + ")"


def compute(eng: Any, tree: Any, now: int | None = None) -> tuple[dict[int, tuple[int, int, int, int]] | None, str | None]:
    """({did: (new, learn, due, batch)}, None), or (None, problem).

    learn/due: what Anki's deck list would show for the deck with every card the
    add-on hides put back. new: Anki's own current number. batch: Anki's own
    current Due (with batching on: what is left of the live batch), 0 for a
    filtered deck. `tree` is col.sched.deck_due_tree() taken in the current
    state (the hidden cards not counted). Read-only."""
    col = eng.col
    today = col.sched.today
    now = int(time.time()) if now is None else now
    decks = {d["id"]: d for d in col.decks.all()}
    confs = {c["id"]: c for c in col.decks.all_config()}
    ignore = bool(col.get_config("newCardsIgnoreReviewLimit", False))
    from_top = bool(col.get_config("applyAllParentLimits", False))
    limits = {did: remaining_limits(d, confs.get(d.get("conf")), today, ignore) for did, d in decks.items()}
    own = own_counts(tree)
    shown = {n.deck_id: (n.new_count, n.learn_count, n.review_count) for n, _ in _nodes(tree)}
    model = apply_limits(tree, own, limits, from_top)
    for did, numbers in shown.items():
        if model.get(did) != numbers:
            name = decks.get(did, {}).get("name", did)
            return None, f"limits work differently here (deck {name}: Anki {numbers}, expected {model.get(did)})"

    # the hidden cards, by the queue they would get back
    ledger = eng.state.get("hidden") or {}
    same_day = eng.state.get("day") == today
    extra: dict[int, list[int]] = {}
    if ledger:
        learn_cutoff = now + int(col.get_config("collapseTime", 1200))
        for cid, did, ctype, due, mod, usn in col.db.all(
                f"select id, did, type, due, mod, usn from cards where queue={HIDDEN_QUEUE} and odid=0 "
                f"and id in {_ids(ledger)}"):
            queue = restored_queue(ledger[str(cid)], ctype, due, mod, usn, same_day)
            add = extra.setdefault(did, [0, 0, 0, 0])
            if queue == 0:
                add[0] += 1
            elif queue == 2 and due <= today:
                add[1] += 1
            elif queue == 3 and due <= today:
                add[2] += 1
            elif queue == 1 and due < learn_cutoff:
                add[3] += 1
    if extra:
        off_own = {did: list(v) for did, v in own.items()}
        for did, add in extra.items():
            if did in off_own:
                off_own[did] = [a + b for a, b in zip(off_own[did], add)]
        off = apply_limits(tree, off_own, limits, from_top)
    else:
        off = shown

    # New stays Anki's own number: what the study queue really serves now (with
    # the batch visible only, the hidden reviews do not use up the review limit).
    # Batch is what Anki's own Due shows while batching is on (the visible
    # reviews: the live batch, plus anything Anki shows beside it, e.g. after
    # all batches are done and today's limit was raised); 0 for filtered decks.
    filtered = {n.deck_id for n, _ in _nodes(tree) if n.filtered}
    return {did: (shown[did][0], off[did][1], off[did][2], 0 if did in filtered else shown[did][2])
            for did in shown}, None
