# Changelog

## 1.3.2

- The bar above Show Answer now shows New + Learn + Due, with the Batch number in parentheses after Due, for example 0 + 0 + 123 (22): the batch is part of the day's reviews, not extra.
- A small eye to the left of those numbers hides the day's total: the bar then shows New + Learn + Batch, for example 0 + 0 + 22. Click it again to show the total. The choice is remembered for your profile.

## 1.3.1

- The deck list now shows how many reviews you have left today. While batching is
  on, the **Learn** and **Due** columns show the day's totals, the same numbers Anki
  shows with batching off, and a new **Batch** column shows what is left of the
  current batch (the numbers in purple). Due counts down as you review. **New**
  is Anki's own number.
- The deck's study screen shows Learning and Review for the whole day, with a
  Batch line under Review. This also works inside the table of the "More Overview
  Stats" add-on.
- The bar above Show Answer shows four numbers: New + Learn + Due + Batch. If you
  turned off "Show remaining card count" in Anki's preferences, no numbers are shown.
- When the card being answered is a review, Batch is underlined together with Due.
- With batching off, everything looks exactly as in Anki without the add-on.
- Fixed: in a rare case where the add-on's own work stalled while an update or sync
  was starting, some cards could stay hidden until the next day.
- Fixed: closing or syncing an unrelated collection no longer waits for the add-on.
- Fixed: one damaged entry in the add-on's record of hidden cards no longer stops
  every other card from coming back, and the add-on no longer says that every card
  is back when it could not put them all back.

## 1.2.0

- Now also works on Anki 25.07 and 25.09. Requires Anki 25.07 or newer with the v3 scheduler.
- Fixed a rare case where some cards could stay hidden until the next day if a sync or an update of the add-on ran at the exact moment the batch changed.

## 1.1.2

First public release.

- Shows each deck's due reviews for the day in fixed-size batches, one batch at a time (`batch_size`, default 25).
- Toolbar link **Batch: ON / OFF** to switch it; off by default.
- Grid of batches on the deck list (gray: not started, light blue: started, dark blue: done; a ring on the current batch), collapsible by deck, and the studied deck's row in the reviewer's bottom bar.
- Separate batches for every deck and subdeck. Click a box to pick a batch; click a finished or current box to see its cards in the Browser.
- Optional pause screen between batches (`pause_between_batches`, default on). Ctrl+Z still undoes the answer that finished a batch.
- Later batches are hidden with Anki's buried state without marking cards as modified. Everything is put back before every sync and before exports that include scheduling, when Anki closes, when batching is turned off, and when the add-on is updated, disabled or removed (it then pauses itself until Anki is restarted: **Batch: restart Anki**).
- Cards in filtered decks are left alone.
- Startup self-check: on an Anki it cannot work with, the add-on shows **Batch: unavailable** and stays off. Only one copy is active if the add-on is installed twice.
- Requires Anki 26.05 or newer with the v3 scheduler.
