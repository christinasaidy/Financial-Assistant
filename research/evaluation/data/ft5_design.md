# Fine-tune 5 test sets: design (approved by Christina on 2026-11-23)

**Status (2026-11-23).** Her answers: the sample's ⚠ lines all approved, questions 1-8 as recommended. Built:
`ft5_users.json`, `ft5_chats.json` (40 chats, 131 turns), `ft5_names.json` (30 pairs + 3 unaccented pairs),
`ft5_behaviours.json` (82: 47 rulings B01-B47 and the 15 new kinds K01-K35, from the lead's meaning sheet),
`ft5_answers.json` (40),
her review file `ft5_review.md`; code `ft5_sets.py`, `ft5_scoring.py`, `ft5_run.py`, `ft5_leak.py`. Changes since
the draft: the rulings part grew to 47 (two for her advice-with-no-period ruling: CLARIFY the period; two for
"bills and their rounding lines are not visits": category NOT IN ('Utilities', 'Tax, discounts & rounding') AND
vendor NOT IN the user's subscriptions); the names set's 3 unaccented pairs are reported apart from the 30; the
answer set's facts may list alternatives ("martain|2 marrat"); a yes / no "no" (the row 0, NULL) is marked
expect_empty, the one way the gold check lets a nothing-like gold through. Cases not ruled yet are not tested
(named years, "el tene" = the other shop, "hedek el mat3am", comparison follow-ups): C04.3 now names the other
pharmacy ("w Nassar?"), and a test keeps those cases out.
Her review (2026-11-23) is applied (`ft5_review.md` lists her changes). She dropped the quarter: B40 / B41 are gone,
and the hard rulings are now only-USD / only-LBP and pharmacy CLARIFY (plus the refused follow-ups in the chats).
After the review: 40 chats / 131 turns, 30 + 3 name pairs, 79 behaviour questions (45 rulings, 34 kinds), 40
answers. Frozen only after the lead's final leak check.

Written blind: the author has not opened any training data, raw batch work, generator code, PROGRESS.md or the
Arabizi examples / phrasing / style files. Only prompt.py's rules, her rulings (grammar notes), her word list, the
evaluation code and the users / periods / shop-names / catalogue modules. So these sets test whether fine-tune 5
learned a behaviour, not whether it remembers a line.

Everything below runs for free: gold is SQL written by hand, run through the app (guard, answering rules, read-only
role) on seeded synthetic test users that are always removed afterwards. No paid calls.

## 1. Test users (never training users)

| key | user | today | why |
|---|---|---|---|
| T1 | 935 | 2026-11-26, Thursday | 2 pharmacies (Mazloum, Nassar), 3 supermarkets, 3 restaurants, 3 cafes, a car; November with a full October, past the 21st |
| T2 | 929 | 2027-01-16, Saturday | 1 pharmacy; January, so "kanoun l awal" is last year's; today is a Saturday (weekend = this one) |
| T3 | 912 | 2027-03-10, Wednesday | held-out names set only: seeded twice, once with catalogue names, once with every printed shop renamed to a `shop_names.HELD_OUT` name |
| (old) | 31 | 2028-01-12 | the existing 155-question test set, kept as the regression set |

Users come from `research.dataset.users.make_user` with the batch-3 + batch-4 catalogue and a fixed `today`, so the
receipts are the same on every run. The numbers 9xx are outside every split in `users.GENDER_USERS`; a test will
assert they stay out (the lead must confirm no batch-5 part uses them, question 1).

## 2. The sets

All files are in `research/evaluation/data/`. The format extends `test_questions.json`: `accept` (a SQL query whose
RESULT is compared, or a reply form), `language` (`en` / `arabizi` / `mixed`), plus `user` (a key above),
`behaviour` (what it tests) and optional `checks`. Sample: `ft5_sample.json`.

| set | file | size | what is scored |
|---|---|---|---|
| (a) chats | `ft5_chats.json` | 40 chats, ~140 turns (2-5 each) | every turn, with the earlier turns' GOLD replies as history; and whole chats |
| (b) held-out shop names | `ft5_names.json` | 30 questions, each asked twice (control names / held-out names) | both versions; the gap between them |
| (c) new behaviours | `ft5_behaviours.json` | 75 single questions | per question, per behaviour group |
| (d) answers | `ft5_answers.json` | 40 (question, gold SQL) pairs | the answer step only: rows -> reply text |
| (e) regression | existing `test_questions.json` | 155 | as today, against fine-tune 4's score |

### Chats (a)
A chat is a list of turns. A turn has `question`, `accept`, `behaviour`, and `history_reply` when its first accepted
answer is not what later turns should see (a CLARIFY's text). Each turn is asked with the earlier turns' gold
questions and replies as `Exchange`s, exactly as `recent_exchanges` would build them (SQL as written, with
CURRENT_DATE; `CLARIFY: ...`; `UNSUPPORTED`). Why gold history and not the model's own:

| scenario | gold history (proposed) | model's own history |
|---|---|---|
| turn 1 wrong, later turns right | later turns scored on their own merit | later turns fail too: one mistake counts 3 times |
| everything right | same score | same score |
| the model cannot recover from its own mistake | not measured | measured |

So: per-turn and whole-chat scores with gold history are the pass marks; a free-running pass (its own replies as
history) is reported beside them, not judged. What would show this wrong: if the two runs differ by 2 turns or fewer,
the free-running one is enough and gold history can go.

### Held-out shop names (b)
User T3 is seeded twice in the same run: once as made (catalogue shops: Carrefour, Pharmacie Mazloum, ...) and once
with every printed-kind shop renamed to a held-out made-up name (`shop_names.pool(kind, held_out=True)`:
Supermarché Tannous, Pharmacie Sleiman, Snack Abou Walid, ...). The same 30 questions are asked on both, the
held-out version naming the new shops (a third typed in lower case, a few without the accent: "supermarche
tannous"). The gold SQL is written once; the loader swaps the quoted names. Paired, so a failure on the held-out side
that passes on the control side is a NAME failure, not a behaviour failure. Bills, taxis, delivery apps and the like
keep their real names, as in training.

### New behaviours (c)
Single questions, one behaviour each (counts in section 3). Gold for the 15 new kinds waits on their meaning (question
4); the rulings part can be written now.

### Answers (d)
Each item is a question, its gold SQL, the speaker's gender and the facts the answer must state. At run time the gold
SQL runs on the seeded user, the answer prompt is built from the rows exactly as the app builds it
(`build_answer_prompt`: columns, rows, USD column totals, receipts used, today, gender), and only the answer step is
called. Scored automatically:
1. the app's number check (`check_numbers` against the allowed numbers) passes on the first try;
2. `must`: every listed fact appears ("$23.95", "1,430,000 LBP", "Cafe Younes", "25 November 2026", "martain");
3. language: an Arabizi question gets an Arabizi answer (no English sentence frame), an English one English;
4. gender: no word from the other gender's list in `forms.json` `answer_words` (a not-given user: neither list).
Then Christina reads the 40 answers (she names only the wrong ones). The 40 cover: one amount, two currencies (the
combined "about $X"), lists, a top-N, dates, counts (marra wa7de / martain / n marrat), a percent change, an average,
a price history, missing sizes, a truncated result, and a "so far" total. Empty results never reach the answer step
(the app answers them itself), so none are included.

### Regression (e)
The existing test set, unchanged, on user 31. Fine-tune 5 must not lose what fine-tune 4 had.

## 3. Counts per behaviour

Chats (a), 40 chats; a chat usually tests 2-3 of these:

| behaviour | chats |
|---|---|
| a follow-up carries the filter ("w Bou Khalil?", "w el iced tea?") | 8 |
| a period follow-up ("w el shaher el madi?", a named month) | 6 |
| a whole-spending question after a filtered turn keeps only the period | 5 |
| a refused follow-up (w marti? / w zawje? / w ekhte? / w ahle? / w el shaher el jeye? / w bokra? / w el retib? / w el budget?) | 6 |
| a correction ("la2 2asde X", "ken azde X", "msh hek azde", "ma azde hek", the lazy bare name) | 6 |
| a CLARIFY then the answer (two pharmacies; "bi ekher el shaher" alone; a quarter; an unknown shop) | 4 |
| back to an earlier turn, "honik", "el tene", "tnayneton" | 5 |

New behaviours (c), 75 questions:

| ruling (40) | n | new kind (35) | n |
|---|---|---|---|
| a named month just passed (this year's; last year's) | 3 | monthly trend / highest month | 3 |
| bel dollar = only USD | 2 | usual monthly total | 2 |
| bel lira / bl lira / bel LBP = only the LBP value | 3 | latest receipt overall | 2 |
| paid in lira = currency 'LBP' | 2 | category share % | 3 |
| el saydaliye with two pharmacies -> CLARIFY naming them | 2 | two shops in one period | 2 |
| el saydaliye with one pharmacy -> that one | 1 | several categories | 2 |
| el saydaliyet -> all of them; saydaliyet X -> that one | 3 | yes / no | 3 |
| el supermarket / el mat3am with no name -> the category | 3 | weekday / weekend | 2 |
| ekher marra: when / last visit's cost / what I bought then / (one price, as a control) | 4 | where I usually buy X | 2 |
| 3adatan: a month / per visit / how often / the usual shop / the usual items | 5 | price history (first vs latest, top 3) | 3 |
| so far, la hadit hala2 | 2 | week vs week | 2 |
| how often with no period (a shop, an item) | 2 | firsts / new shops | 3 |
| how many times did I buy X, no period = all | 2 | bought only once | 2 |
| the end of the month (this month, a named month); "bi ekher el shaher" alone -> CLARIFY | 3 | receipt stats | 2 |
| weekend (asked on a weekday; on a Saturday) | 2 | a single day | 2 |
| a quarter -> CLARIFY | 2 | | |
| answerable + advice -> answer the answerable part | 2 | | |

Spellings are spread across all sets rather than counted as behaviours, with a floor for each: sho (8), shu (8),
mish / mesh (4 each), bs (4) and bas (4), numbers as words (6: "tlet shhour", "ekher khames iyem", "jem3ten",
"shahrain"), lower-case shop names (10), single letters rather than doubled.

## 4. Language share

| set | Arabizi | mixed | English |
|---|---|---|---|
| (a) turns | 65% | 20% | 15% |
| (b) | 60% | 20% | 20% |
| (c) | 65% | 15% | 20% |
| (d) | 60% | 10% | 30% |

Why: real users write Arabizi most of the time (her seeds are almost all Arabizi), but English must not get worse, and
mixed lines are where a model most often breaks. Every report shows each language separately.

## 5. Pass marks (fixed now, before any result)

Runs use greedy decoding: two fine-tune runs on the same day differed by 4 questions on the pilot (44 vs 40), which is
as big as most differences these marks look for. If the server cannot be greedy, run twice and both runs must pass.

| set | pass mark | why |
|---|---|---|
| (a) | turns right >= 85%; whole chats right >= 26/40 (65%); refused follow-ups >= 5/6 | fine-tune 4 scored 132/155 (85%) on single questions; chats are the batch-5 focus, so they must reach the same level per turn |
| (b) | held-out side >= 90% AND at most 2 questions right on the control side but wrong on the held-out side | names are what batch 5 changed; a gap of 3+ of 30 means names are still being memorised |
| (c) | >= 80% (60/75); no behaviour group at 0; the four hard rulings (only-USD / only-LBP, pharmacy CLARIFY, refused, quarter CLARIFY) at most 1 wrong each | 75 questions at 85% gives about +-4 points of noise, so 80% is "learned" with margin; a group at 0 means a ruling was not learned at all |
| (d) | number check first try >= 38/40; `must` facts >= 36/40; gender 40/40; language 40/40; her read >= 36/40 fine | a wrong number or a wrong gender is never acceptable to show; wording is hers to judge |
| (e) | >= fine-tune 4's score minus 3 | the noise between two runs; more than that is a real loss |

"Right" means right after the app's one repair (what the user sees); right on the first try is reported beside it.

## 6. Scoring additions (a new `research/evaluation/ft5_scoring.py`; `scoring.py` stays as it is)

- `checks.exact_columns`: the model's result must have exactly the gold's number of columns. Only for "bel dollar" /
  "bel lira" questions: today a result with both the USD and the LBP value still passes, because extra columns are
  ignored.
- `checks.clarify_names`: a CLARIFY must name each listed shop (case-insensitive). For the pharmacy ruling.
- `expect_empty: true`: the one way to allow a gold with no rows. Otherwise the gold check fails on an empty gold,
  because an empty gold matches any empty answer and tests nothing (three sample golds were empty or zero at first and were
  rewritten).

## 7. How gold is made and checked, and how the sets are frozen

1. Gold SQL is written by hand from prompt.py's rules, minimal columns (extra model columns are ignored, so the gold
   holds only what the answer needs; currency is always there next to an amount).
2. A check seeds each test user through the app, runs every gold through the guard, `rules.prepare` and the read-only
   runner, and fails on: a parse or guard error, an empty result without `expect_empty`, a shop / item / category not
   in the user's lists, or the expected-answers model scoring below 100% (the existing self-check). The user is
   removed in a `finally`. (Already done for the sample: all 27 gold queries run, none empty.)
3. Christina reviews the Arabizi (section 8). Then the files are frozen: `ft5_freeze.json` keeps a sha256 per file,
   and a test fails if a frozen file changes.
4. Leak check, run by the lead (the author must not open training data): a test that fails if any test question,
   lower-cased with spaces squeezed, appears as a question in the batch-5 train / validation files, or shares a run
   of 6 words with one.

## 8. What Christina must review

Only the Arabizi and mixed lines, flagged ones first (she names the wrong ones; silence = approved). The English
lines, the gold SQL and the counts are checked by the code above. For the full sets that is about 90 chat turns,
20 held-out-name questions, 50 behaviour questions and the 40 model answers after the run. Every line written from
her rulings but not seen by her carries a ⚠.

## 9. SAMPLE (in `ft5_sample.json`; every gold ran on the seeded user, results shown)

### Flagged lines first (⚠ = not sure; please correct or approve)

| where | line | why unsure |
|---|---|---|
| C04.1 history | CLARIFY: aya saydaliye bel zabt? Pharmacie Mazloum aw Pharmacie Nassar? | my sentence, built from "ayya ma7al bel zabt?" and "Mazloum aw Nassar?" |
| C04.4 | w tnayneton? | tnayneton approved as an ANSWER ("both"); unsure it works as a follow-up "and both of them?" |
| C05.3 | aday sarafet bel supermarket el shaher el madi? w shu btonsa7ne aamel la wafir? | "bel supermarket" (at the supermarket) and "la wafir" joined to "btonsa7ne aamel" |
| S03 | kam fatoura dafa3et bel lira hal shaher? | should mean "how many receipts did I pay in lira"; maybe "li dafa3ta bel lira" is more natural |
| S10 | sho sert def3a 7a2 benzine hal shaher la hadit hala2? | "hal shaher" and "la hadit hala2" together; maybe one is enough |

### Chats (gold history between turns)

**C01** (T1, Arabizi): filter carried, whole spending keeps only the period, refused follow-up
1. adesh def3a 3and Carrefour el shaher li ata3? -> `receipts`, vendor = 'Carrefour', October 2026, by currency (USD 23.95)
2. w Bou Khalil? -> the same for 'Bou Khalil' (USD 24.90)
3. w 3a kel el mahallet? -> all receipts, October 2026, by currency (LBP 19,828,000; USD 468.65): the shop is dropped, the period kept
4. w ekhte? -> UNSUPPORTED

**C02** (T1, mixed): a correction, "mn honik", a named-month follow-up
1. how much did I spend at Dunkin this month? -> vendor 'Dunkin', this month (LBP 1,430,000)
2. la2, 2asde Cafe Younes -> vendor 'Cafe Younes', this month (LBP 3,320,000)
3. w shu jebet mn honik? -> Cafe Younes' purchases this month: receipt_date, item_name, currency, line_total (2 rows)
4. w bi ayloul? -> the same list for September 2026 (2 rows)

**C03** (T2, Arabizi, today 16 January 2027): a named month of last year, a measure change, back to the first period
1. aday sarafet 3a Medco bi kanoun l awal? -> vendor 'Medco', 1-31 December 2026 (LBP 6,433,000)
2. w bi teshreen el tene? -> the same for November 2026 (LBP 8,966,000)
3. w kam mara? -> COUNT(DISTINCT receipt_id), Medco, November 2026 (4)
4. w bi kanoun l awal? -> the count for December 2026 (2): the measure from turn 3, the period from turn 1

**C04** (T1, Arabizi): two pharmacies, a lazy answer, el tene, both
1. aday def3a aal saydaliye hal sene? -> CLARIFY, and it must name Mazloum and Nassar
2. Mazloum -> vendor 'Pharmacie Mazloum', 2026, by currency (LBP 1,305,000; USD 43.90)
3. w el tene? -> 'Pharmacie Nassar', 2026 (LBP 390,000; USD 18.85)
4. ⚠ w tnayneton? -> both together by currency, OR one row per pharmacy and currency (both accepted)

**C05** (T2, mixed): how often with no period, el supermarket, answer + advice, the future
1. how often do I go to Abou Jihad? -> visits in October-December 2026 / 3 (1.67)
2. w Happy? -> the same for Happy (0.67)
3. ⚠ aday sarafet bel supermarket el shaher el madi? w shu btonsa7ne aamel la wafir? -> `category_spending`, category = 'Groceries', December 2026, by currency (LBP 1,387,000; USD 23.00); the advice part gets no answer
4. w el shaher el jeye? -> UNSUPPORTED

### Single questions

| id | user | question | behaviour | gold (result) |
|---|---|---|---|---|
| S01 | T1 | how much did I spend in October? | a named month just passed = this year's | receipts 1-31 Oct 2026 by currency (LBP 19,828,000; USD 468.65) |
| S02 | T1 | aday sarafet bel lira hal shaher? | bel lira = only the LBP value | SUM(total_lbp) this month (59,367,675), exact_columns |
| S03 | T1 | ⚠ kam fatoura dafa3et bel lira hal shaher? | paid in lira = currency 'LBP' | COUNT(*) WHERE currency = 'LBP', this month (9) |
| S04 | T1 | aday sarafet hal weekend? | weekend on a Thursday = the last Sat + Sun | 21-22 Nov 2026 by currency (LBP 4,211,000; USD 10.35) |
| S05 | T1 | adesh sarafet b ekher shaher teshreen el awal? | the end of a named month = from the 21st | 21-31 Oct 2026 by currency (LBP 9,921,000; USD 149.35) |
| S06 | T1 | how much did I spend last quarter? | a quarter -> CLARIFY | CLARIFY |
| S07 | T1 | aymta ekher mara akalet aand Sushi Co? | ekher marra = when, not a price | MAX(receipt_date), Sushi Co (2026-11-25) |
| S08 | T2 | aday bedfa3 aadatan 3and Kababji? | 3adatan = per visit | AVG(total) by currency, Kababji (USD 13.90) |
| S09 | T1 | which month this year did I spend the most? | new kind: highest month (meaning to confirm, question 4) | month with the largest SUM(total_usd) in 2026, ORDER BY + LIMIT 1 (September 2026) |
| S10 | T1 | ⚠ sho sert def3a 7a2 benzine hal shaher la hadit hala2? | so far, "sho" | purchases item_name = 'fuel', this month, by currency (LBP 10,825,000; USD 42.45) |

One (d) item, to show the format (not in the sample file yet):
`{"id": "A01", "user": "T1", "gender": "woman", "language": "arabizi", "question": "aday sarafet 3and Carrefour el
shaher li ata3?", "sql": "<C01.1's gold>", "must": ["$23.95", "Carrefour"]}`. Each answer's facts are known before
the run, so the check is fixed in advance.

## QUESTIONS FOR CHRISTINA:

1. **Test users 935, 929 and 912** (today 26 Nov 2026, 16 Jan 2027, 10 Mar 2027), never in training. Recommend: yes,
   and the lead reserves 900-999 for tests in `users.py`, so no batch can take them. Why: 31 has no pharmacy, and
   new numbers let each user's today fit the behaviour (a November today for "October", a Saturday for the weekend).
2. **Chats scored with gold history**, the free-running score reported but not judged. Recommend: yes. Why: one early
   mistake would otherwise fail every later turn and hide what the later turns know (table in section 2).
3. **Held-out names asked in pairs** (the same 30 questions on the same receipts, catalogue names vs held-out names).
   Recommend: yes. Why: only a pair can tell a name failure from a behaviour failure, and it costs 30 extra local
   calls.
4. **The 15 new kinds' meanings.** I cannot read how they were built, so the lead should send me one line of MEANING
   per kind (columns, period, currency; no question wording), e.g. "highest month: the month with the largest USD
   total, all months with receipts". Recommend: the lead writes that sheet from the decisions; I write the kinds'
   gold only after it. Why: scoring compares results, so a different but reasonable meaning would count as wrong.
5. **"bel dollar" / "bel lira": the result must have only that column** (exact_columns). Recommend: yes, only for
   these questions. Why: the scorer ignores extra columns, so today a reply with both values passes a test of a
   ruling that says "only".
6. **Pass marks as in section 5**, fixed before training. Recommend: yes. Why: set after a result, they would be
   bent to fit it.
7. **The answer set (d) is run with the speaker's gender** (about 40% woman, 40% man, 20% not given), while the app
   still sends "not given". Recommend: yes, because fine-tune 5 is trained on gendered answer prompts and the app will
   send the gender once sign-up asks for it; the lead adds one public method on `AssistantService` for the answer step
   (today it is private), so the test builds its prompt with the app's own code.
8. **Language share about 65% Arabizi, 15-20% mixed, 15-20% English.** Recommend: yes. Why: Arabizi is what real users
   write, but English and mixed must be measured too.
9. **Held-out names typed without the accent** ("supermarche tannous" for Supermarché Tannous), in 3 of the 30.
   Recommend: yes, kept as their own group. Why: that is how people type on a phone, but it is a harder case and
   should not hide inside the main score.
10. **The ⚠ lines in section 9.** Recommend: correct the wrong ones; I then write the full sets with the same
    phrasing rules.
