# Design decisions

One entry per design decision, numbered in the order made. Entries are not rewritten: if a decision changes, a new
entry replaces it and the old one is marked **Superseded by Dxxx**. The current values live in
[DESIGN.md](DESIGN.md).

Each entry follows Michael Nygard's decision record (status, context, decision, consequences), plus the options
considered, so the reasoning can be explained later.

---

## D001: The app is called Fatourati

- **Status:** Accepted, 2026-11-15
- **Context:** The app needs a name for the interface, the icon and the report.
- **Decision:** Fatourati (فاتورتي, "my receipt").
- **Consequences:** The name points the visual direction at receipts (D002).

## D002: The design feels like a receipt

- **Status:** Accepted, 2026-11-15
- **Context:** Scope v2 suggested a modern banking-app look (inspired by Revolut). The name is about receipts, and
  receipts are the app's core object.
- **Options considered:** banking-app look (scope v2); receipt look.
- **Decision:** The overall feel is a printed receipt. How far each element follows it is decided one element at a
  time (fonts first).
- **Consequences:** Replaces the banking-app direction of scope v2 as the main theme. Whether some of its layout
  patterns stay (one large number per screen, slide-up sheets, bottom tabs) is still open.

## D003: Light and dark themes

- **Status:** Accepted, 2026-11-15
- **Context:** Phones switch between light and dark.
- **Decision:** Both themes are designed. Every color is defined for both.
- **Consequences:** Each color decision needs a light and a dark value, checked for contrast on both. The DESIGN.md
  format has no built-in themes, so how dark values are written there is decided with the colors.

## D004: Designed and tested on an iPhone with Expo Go

- **Status:** Accepted, 2026-11-15
- **Context:** Scope v2 said Android first. The phone available for testing is an iPhone, and development is on
  Windows (no Mac).
- **Decision:** React Native with Expo, run on the iPhone through Expo Go.
- **Consequences:** Only libraries that work in Expo Go, unless agreed otherwise. Push notifications on iOS need a
  custom build and a paid Apple developer account, so they are optional. In-app notifications are not affected.
  The iPhone's system font (San Francisco) is the default unless a custom font is chosen.

## D005: How the design system is recorded

- **Status:** Proposed, 2026-11-15
- **Context:** Design decisions must be recorded in the codebase, in `frontend/docs/design/`, in a recognised
  structure.
- **Options considered:**
  1. One `DESIGN.md` in Google's format (YAML tokens + Markdown sections in a fixed order). Readable by people and
     coding tools, can be linted and exported to design-token JSON. Format is `alpha` and has no themes.
  2. Design tokens as JSON in the W3C Design Tokens format (stable since 2025.10, themes through its Resolver
     Module), with separate docs. A real standard, but JSON is hard to read and needs a build tool to reach React
     Native.
  3. A folder per topic (foundations, components, patterns), as large design systems do. Scales well, but many
     files for a one-person project.
- **Decision:** Option 1 for the current values, plus this file for the reasons. Option 2 stays reachable: the
  DESIGN.md tool can export to that format.
- **Consequences:** Two files to keep in step: a new token in DESIGN.md needs an entry here. The app's theme code
  must match DESIGN.md (how that is checked is decided when the code exists).

## D006: The font family is DejaVu

- **Status:** Accepted, 2026-11-15
- **Context:** The app should feel like a receipt (D002). Christina suggested DejaVu because it resembles receipt
  print.
- **Facts checked** (official release 2.37, July 2016, the latest; its `unicover.txt`, `langcover.txt` and
  `LICENSE`):
  - Members: DejaVu Sans (ExtraLight, Book, Bold, each with Oblique; plus Condensed), DejaVu Sans Mono (Book and
    Bold only, with Oblique), DejaVu Serif.
  - Arabic (receipt lines like Zaatar w Zeit's): Sans and Sans Mono have all 36 basic Arabic letters (Arabic block:
    Sans 165/255, Sans Mono 99/255); **Serif has no Arabic at all**.
  - License: Bitstream Vera license, DejaVu changes public domain. Free to bundle in an app; the license text must
    ship with the font; a modified font must be renamed (no "Bitstream" or "Vera" in the name); the font may not be
    sold on its own. A logo drawn from the letters is artwork, not a modified font.
  - Size: about 340 KB per file. Not on Google Fonts; the TTF files are bundled in the app and loaded with
    `expo-font`, which works in Expo Go.
- **Options considered:** DejaVu (Christina); real thermal-printer display fonts (Merchant Copy, Receiptional
  Receipt: very close to a printer, but display-only and poor for long text); the iPhone system font (proposed
  earlier, before the receipt direction).
- **Options for using it** (shown in the font specimen): A Sans Mono everywhere; B Sans Mono for the receipt
  parts, Sans for sentences; C Sans everywhere, Mono only for numbers.
- **Decision:** Option B.
  - **DejaVu Sans Mono** (Book, Bold): amounts, labels, receipt lines, shop names, totals, the "Looked at" line.
  - **DejaVu Sans** (Book, Bold): running text, such as assistant answers, explanations, questions typed by the user.
  - Not used: DejaVu Serif (no Arabic), ExtraLight, Condensed.
  - **Arabic** text uses DejaVu's own Arabic letters (Sans Mono in receipt lines, Sans in sentences), not the
    iPhone's Arabic font. Sans Mono forces every Arabic letter to the same width; Christina accepted that. To be
    confirmed on the iPhone, because the browser specimen draws Arabic differently.
- **Consequences:** Sans Mono has only two weights, so hierarchy comes from size, capitals (D012) and spacing. The
  TTF files and the DejaVu LICENSE ship inside the app.

## D007: No AI-default gradients

- **Status:** Accepted, 2026-11-15
- **Context:** Most AI-built apps default to blue-to-purple gradients; Christina does not want the app to look like
  them.
- **Decision:** No gradients unless one is explicitly decided later. Enforced by the project skill
  `.claude/skills/anti-ai-slop`.
- **Consequences:** Depth and emphasis come from type, rules, color blocks and spacing instead.

## D008: Our own icons, drawn in Figma; no icon library

- **Status:** Accepted, 2026-11-15
- **Context:** Library icons (Lucide in particular) are a common sign of a generated app.
- **Decision:** Christina draws the icons in Figma; 5-6 to start. They reach the code through the Figma MCP. No
  Lucide or other icon library, not even as placeholders.
- **Consequences:** Each screen waits for its icons or uses a marked placeholder box. Which 5-6 icons come first,
  their grid size, stroke and export format (SVG through `react-native-svg`, which works in Expo Go) are to be
  decided.

## D009: All text meets WCAG 2.2 AA, including the printed look

- **Status:** Accepted, 2026-11-15
- **Context:** In the first roughed-up variants the medium fade made the grey date "12/11/2026" hard to read.
  Christina wants the receipt feel without excluding people with weaker sight.
- **Decision:** Every piece of text passes WCAG 2.2 AA contrast (1.4.3): 4.5:1 for normal text, 3:1 for large
  text (24 px, or about 18.5 px bold). For roughed-up text the test is the faintest ink inside a letter (anti-aliased
  edges ignored, as WCAG says). Consequences for the printed look:
  - grey (secondary) text is never faded: at 6.6:1 it fails once it fades below 85% opacity;
  - fading, if used, has a floor: 75% opacity for small text, 62% for large (worst case 7.4:1 / 4.8:1 in light and
    8.2:1 / 6.1:1 in dark on the placeholder colours);
  - no dropouts (specks that cut letters);
  - edge roughness stays under about 1 px at small sizes so 1/7, 3/8, 0/6 stay distinct (judged by eye; WCAG has
    no number for letter shape).
- **Options considered:** printed strengths light / medium / heavy (medium and heavy fail); E "solid ink" (rough,
  bled edges, no fading: same contrast as clean text); F "fade with a floor"; G "rougher" (asked for after F:
  streaks and specks that fade only down to the floor, floors 64% small / 52% large, worst case 5.1:1 / 3.5:1 light
  and 6.4:1 / 4.7:1 dark; the 52% floor is allowed only for large text).
- **Consequences:** Every color decision is checked for contrast in both themes, including faded ink at its floor.
  The floors are recomputed when real colours are chosen. Which of E or F is used is still open.

## D010: The wordmark and the launch screen use the medium printed look

- **Status:** Accepted, 2026-11-15
- **Context:** The medium printed look (ragged edges + patchy fading with no floor) fails D009 for ordinary text,
  but it carries the receipt feel best. WCAG 2.2 (Understanding 1.4.3) exempts logotypes: "Text that is part of a
  logo or brand name has no contrast requirement."
- **Options considered:** medium on the wordmark only; medium also on in-app waiting states (receipt being read,
  assistant thinking). In-app waiting states show status text that must pass AA, so they were left out.
- **Decision:** The "Fatourati" wordmark uses the medium printed look, and it is what the iOS launch screen shows.
  Conditions:
  1. the exception covers the wordmark only: any other text near it follows D009;
  2. it is fixed artwork made once in Figma (the same fade every time), shipped as an image (SVG or PNG); the launch
     screen is a static image in Expo anyway;
  3. the image carries the accessible label "Fatourati" so VoiceOver reads the name;
  4. two versions: medium for large placements (launch screen, onboarding) and a lighter one for small placements
     (about 18-20 px, e.g. a header), so the name stays recognisable.
- **Consequences:** Christina draws the wordmark in Figma (with the icons). The launch screen's background colour
  is decided with the colours. Which typeface the wordmark is drawn from (DejaVu Sans Mono Bold in the specimen) is
  part of that artwork.

## D011: The printed look by text size

- **Status:** Accepted, 2026-11-15 (grey text: "for now")
- **Context:** D009 allows roughed-up text only within AA. The specimen offered E (solid ink), F (fade with a
  floor) and G (rougher).
- **Decision:**
  - **Large Mono text** (24 px and up, or 18.5 px and up in bold; e.g. the month's total): **G**, ragged edges
    (~3 px), slight bleed, patchy fading, print-head streaks and specks, never below 52% opacity.
  - **Small Mono text** (receipt lines, shop names, amounts in lists): **E**, ragged edges under ~1 px and a slight
    bleed; the ink never fades.
  - **Grey text** (dates, labels, the "Looked at" line): E's edges only, never faded. Kept "for now"; may become clean.
  - **Sans text** (sentences): clean, no printed look.
  - The wordmark is separate (D010).
- **Options considered:** strengths light / medium / heavy (fail AA), E, F, G, and a mix by size.
- **Consequences:** G runs close to the AA line (3.5:1 light, 4.7:1 dark on the placeholder colours), so it is only
  allowed on text styles big enough to count as large, and its floor is recomputed when the colours are chosen. How
  the look is built in React Native (no filters there) is still open: a roughed copy of the font renamed e.g.
  "Fatourati Print", Figma artwork for fixed text, or a texture over the text. Live numbers like the total change, so
  they cannot be artwork.

## D012: Receipt-style capitals

- **Status:** Accepted, 2026-11-15
- **Decision:** Labels (e.g. THIS MONTH), shop names and the TOTAL line are shown in capitals, as receipts print
  them. Receipt lines keep the text exactly as printed on the receipt. Sentences keep normal case.
- **Consequences:** Capitals are applied with `textTransform: 'uppercase'`, never by storing or typing capitalised
  text, so VoiceOver reads normal words instead of spelling out letters.

## D013: Base text size 15 px, following the iPhone's text-size setting

- **Status:** Accepted, 2026-11-15
- **Options considered:** 15 px (39 Mono characters per line on an iPhone) or 14 px (42, closer to an 80 mm
  receipt). iOS's own body text is 17.
- **Decision:** Base size 15 px. Text grows and shrinks with the iPhone's text-size setting (Dynamic Type).
- **Consequences:** With larger text settings a line holds fewer Mono characters, so receipt rows must wrap: the item
  name wraps, the price stays on the right. The full type scale (sizes for each text role) is the next decision.

## D014: Type scale "Balanced" (steps of x1.2 from 15 px)

- **Status:** Accepted, 2026-11-15
- **Options considered** (font specimen): Compact x1.125 (total 30, title 19); Balanced x1.2 (total 36, title
  22); Strong x1.333 (total 48, title 27). Small text has a 12 px floor in all three (iOS's smallest is 11).
- **Decision:** Balanced, in px (size / line height):

  | Role | Font | Size |
  |---|---|---|
  | Month total | Mono Bold, printed look G | 36 / 38 |
  | Screen title | Mono Bold (font and case still open) | 22 / 26 |
  | Shop name | Mono Bold, caps, E | 16 / 21 |
  | TOTAL line | Mono Bold, caps, E | 16 / 21 |
  | Receipt line | Mono, E | 15 / 20 |
  | Sentence | Sans | 15 / 22 |
  | Date, meta | Mono, grey | 13 / 18 |
  | Section label | Mono, caps, grey, letter spacing +8% | 12 / 16 |
  | Caption ("Looked at") | Mono, grey | 12 / 16 |

- **Consequences:** All sizes grow with the iPhone's text-size setting (D013). The 36 px total is large text, so
  G's 52% floor applies (D011). Roles not listed (buttons, inputs, tab bar, badges) are sized with their components.

## D015: Screen titles in Mono capitals; section labels stay at 12 px

- **Status:** Accepted, 2026-11-15
- **Context:** Left open by D014.
- **Options considered:** screen titles in Mono or Sans, capitals or normal case; section labels at 12 or 13 px.
- **Decision:** Screen titles ("HOME", "RECEIPTS") are DejaVu Sans Mono Bold in capitals, 22 / 26 px, letter
  spacing as the labels' (to be confirmed with the first screen). Section labels stay at 12 px.
- **Consequences:** Adds screen titles to the capitals of D012 (applied as a style). Every receipt-like heading is
  now Mono capitals; only sentences are Sans.

## D016: The light theme looks like real thermal paper

- **Status:** Accepted, 2026-11-15
- **Options considered:** real thermal paper (a slightly cool, greyish white); plain neutral white; warm cream
  (rejected up front: one of the most common AI-generated looks).
- **Decision:** The light background imitates real thermal paper; ink is a near-black like thermal print. Exact
  values are chosen in the colour study and must pass D009.

## D017: The dark theme is dark paper with light ink

- **Status:** Accepted, 2026-11-15
- **Options considered:** dark paper with light ink (the receipt inverted); a dark table with receipts kept as light
  paper slips on it.
- **Decision:** Dark paper with light ink, the same layout and roles as the light theme.
- **Consequences:** Every colour has a light and a dark value; the printed look's fade floors (D011) are checked in
  both.

## D018: The accent is pen blue

- **Status:** Accepted, 2026-11-15 (light #2443a8, dark #9db0ff). Briefly marked superseded by D019 through a
  misreading; reinstated by D020.
- **Context:** Real receipts are almost all black ink. The colour study showed three receipt-world accents in both
  themes.
- **Options considered:** ink only with reverse print (no colour); thermal red (two-colour thermal paper); pen blue
  (ballpoint, like writing on a receipt by hand).
- **Decision:** Pen blue, for the main button and for things the user can change.
- **Consequences:** Budget states keep their own colours (amber near the limit, red at the limit, proposed); how they
  look, including a roughed-up treatment, is being explored. Contrast on the proposed values: 7.8:1 light, 8.5:1 dark.

## D019: Pen blue dropped; dark mode must not look like Claude; near-limit is orange

- **Status:** Accepted, 2026-11-15. Supersedes D018.
- **Context:** On the first colour study Christina found the light mode good, but the dark mode "all looks like
  Claude colors": warm charcoal paper, cream-white ink, a coral/salmon red and a golden amber. She also dropped pen
  blue after seeing it on the budget variations.
- **Decision:**
  - The light mode values stay as proposed (paper #f3f4f1, ink #1c1d21, grey #575a60).
  - The dark mode has **no warm tint**: a cool neutral or blue-black paper, cool white ink, a true red (hue 0), not
    salmon or coral.
  - "Near the limit" is a pure, saturated **orange** (light #b84300, hue 22; dark #ff8a1f, hue 29), kept clearly
    away from Claude's coral (hue 15, softer). "At the limit" is red (light #b0241b, dark #ff4f4f).
  - The accent is reopened.
- **Options for the accent** (colour study round 2): ink only with reverse print; cash-register green (the customer
  display on a till; light #00715d, dark #3ee6c1); thermal red (shares red with the limit warning). Dark paper:
  neutral black #111213 or blue-black #0e1116.
- **Consequences:** The anti-AI-slop skill now bans the Claude look. All proposed values pass AA in all three
  themes (computed).

## D020: Pen blue stays; budget colours and the dark paper change; no roughed-up budgets

- **Status:** Accepted, 2026-11-15. Corrects D019.
- **Context:** D019 recorded "pen blue dropped". That was a misreading: Christina meant to go back to pen blue
  ("now pen blue again"). She also rejected the roughed-up budget variations.
- **Decision:**
  - The accent is pen blue, exactly as in D018 (light #2443a8, 7.8:1; dark #9db0ff, 9.0:1 on the new dark papers).
  - Budget states: orange near the limit, red at the limit (values as in D019); plain bars, not roughed up.
  - Dark mode: cool, no warm tint (D019 stands on this); paper still to choose, neutral black #111213 or
    blue-black #0e1116.
  - The four roughed-up budget variations (printed bars, stamps, pen marks, character bars) are dropped.
- **Consequences:** The roughed-up type of D011 is not affected by this entry; only the budgets' treatment is.

## D021: Budget colours and the dark mode, chosen by feel

- **Status:** Accepted, 2026-11-15 (direction; exact values chosen next from the colour study)
- **Context:** Christina found the red "too bloody": for someone who is broke it would make them feel guilty. She
  found the cool dark mode ugly and asked to decide the colours together.
- **Options asked:** over the limit: calm and serious / a different hue (plum) / no colour / same as near-limit.
  Near the limit: pure orange / softer ochre / yellow. Fine budgets: ink / pen blue / green. Dark mode: graphite /
  night ink / carbon paper / true black.
- **Decision:**
  - **Over the limit:** calm and serious, a muted brick, no alarm. Supersedes D019's red.
  - **Near the limit:** a softer ochre. Supersedes D019's orange.
  - **Fine budgets:** plain ink, no colour; colour appears only when something needs attention.
  - **Dark mode:** carbon paper: a dark blue-grey background with soft grey-white text (not bright white).
    Supersedes the neutral-black / blue-black papers of D019 and D020.
  - Pen blue unchanged (D018, D020).
- **Consequences:** Candidates must stay clear of Claude's coral (dark-mode brick is kept redder and greyer, hue
  about 6-9) and of golden amber (dark-mode ochre kept at hue 40-41 and greyer). Every candidate passes AA.

## D022: Final colours: the first pen blue palette, with a calm rose-red for "limit reached" in dark mode

- **Status:** Accepted, 2026-11-15; dark "limit reached" superseded by D023. Supersedes the colour values of D019, D020 and D021 (their exploration is kept
  above as history).
- **Context:** After three rounds Christina chose ("khalas") the very first pen blue screen (colour study round 1,
  option 3), changing only "limit reached" in dark mode: its salmon (#ff8a7a, hue 7) was close to Claude's coral.
- **Decision:** (contrast against the paper of the same theme; bars against their track)

  | Token | Light | Dark | Contrast light / dark |
  |---|---|---|---|
  | paper | #f3f4f1 | #17181b | |
  | ink | #1c1d21 | #e6e6e1 | 15.3 / 14.2 |
  | ink-2 (grey text) | #575a60 | #a2a4a8 | 6.3 / 7.1 |
  | rule | #c3c6c2 | #3a3c40 | |
  | track (bar background) | #dfe1dd | #2a2c30 | |
  | pen blue (accent) | #2443a8 | #9db0ff | 7.8 / 8.5; button text 7.8 / 8.5 |
  | near limit | #8a5a00 | #e0a43a | 5.4 / 8.1; bar 4.5 / 6.4 |
  | limit reached | #b0241b | #d9737b | 6.1 / 5.7; bar 5.1 / 4.5 |

  Dark "limit reached" #d9737b is a muted rose-red (hue 355), on the other side of red from coral (hue 15).
  Fine budgets are ink (D021). Budget bars are plain, not roughed up (D020).
- **Consequences:** D011's printed-look floor rechecked on these colours: large ink at 52% gives 3.4:1 light and
  4.7:1 dark (needs 3:1). Small text never fades. Amber "near limit" text in light mode cannot fade at all (D009).

## D023: Dark-mode "limit reached" is the light-mode red, brightened only as needed

- **Status:** Accepted "for now", 2026-11-15. Supersedes D022's dark "limit reached" (#d9737b, which Christina
  hated). May be revisited once seen in the real app.
- **Options considered** (all pass AA on #17181b): deep red #e0524f (4.6:1); clear red #e85c5c (5.2:1); bright red
  #ff7070 (6.6:1); no colour. A deeper red fails on dark paper (#c94f4f: 4.0:1).
- **Decision:** #e0524f (hue 1): the light-mode red (#b0241b) brightened only as much as dark paper needs. Text
  4.6:1, bar 3.7:1 against the track.
- **Consequences:** It is the deepest red that passes, so it cannot get darker without failing AA; its margin is
  small (4.6 vs 4.5), so the dark paper must not get lighter without rechecking it.

## D024: The first six icons

- **Status:** Accepted, 2026-11-15
- **Context:** D008 left open which 5-6 icons come first.
- **Options considered:** the five proposed tabs plus Notifications, Settings, or Back/Close.
- **Decision:** Home, Receipts, Scan, Budgets, Assistant, Back. Back comes before Notifications because every screen
  opened from a list needs it, while notifications only matter once budget alerts exist. Next in line:
  Notifications, Close, Settings, Add, Camera flash, Gallery.
- **Consequences:** Icons 1-5 assume the proposed tab bar (Home · Receipts · Scan · Budgets · Assistant), which is
  still marked proposed.

## D025: Icons are Phosphor-like line icons with the medium printed look

- **Status:** Accepted, 2026-11-15; printed-look values superseded by D026. Changes D008 on who draws the first set: Christina asked for these to be drawn
  for her in Figma; no icon library is used or copied.
- **Context:** Christina asked for the six icons "similar to Phosphor icons" and roughed up like option D of the
  font specimen ("D · B, printed": the medium thermal-print look).
- **Decision:**
  - **Drawing:** Phosphor's grammar (Regular weight), drawn as our own shapes: 24 px frame on a 256-unit grid,
    16-unit stroke (1.5 px at 24 px, the same as DejaVu Sans Mono Book's stem at 15 px), round caps and joins.
    Metaphors: house with door; receipt slip with a torn bottom edge and an item-left / price-right line; four
    viewfinder corners with a scan line; a gauge with its needle near the limit; a speech bubble with two lines
    (no sparkles, no robot); an arrow.
  - **Printed look:** the specimen's medium filter rebuilt as vector geometry, so it exports as plain SVG:
    ragged edges (edge displaced along its normal by noise, scale 1.8 px, grain frequency 0.9 per px) and patchy
    fading (soft horizontal bands, frequency 0.012 x 0.18 per px, ink alpha = 2.4n - 0.35) as a vertical gradient
    of ink. Each icon samples a different spot on the "paper"; spots were picked where the faintest band stays
    between 40% and 60% ink, so no part of an icon disappears.
  - **In Figma:** page "Icons", one component set per icon with variants Look=Clean (editable stroke) and
    Look=Printed (roughed outline), plus a 96 px preview row.
- **Consequences:**
  - The medium look has no fade floor. Icons that carry meaning need 3:1 against paper (WCAG 1.4.11); ink at
    42% on light paper is about 2.6:1, so the faintest bands fail. To decide: a fade floor for icons (as F/G do
    for text) or accept it.
  - Colour is plain ink #1c1d21 for now; dark mode and binding to colour variables come with the Figma
    foundations.
  - Alignment with text, gap, and sizes other than 24 px are still open.

## D026: A lighter printed look for icons

- **Status:** Accepted, 2026-11-15. Supersedes D025's printed-look values (the drawings stay).
- **Context:** On seeing D025's icons Christina found them "not good": too squiggly and too noisy. She asked to
  keep the fade-away feel but tone it down.
- **Decision:**
  - **Edges:** a slight ink wobble instead of ragged squiggles: edge displaced along its normal by smoother noise
    (scale 0.55 px instead of 1.8, grain frequency 0.45 per px instead of 0.9), outline lightly simplified.
  - **Fade:** same soft horizontal bands, toned down so ink never drops below 68% (in these six the faintest band
    is 81-85%).
- **Consequences:** Ink at 68% on light paper is about 5.5:1, so icons now pass WCAG 1.4.11 (3:1) at their
  faintest; the "icon fade floor" question from D025 is settled. Figma's Printed variants were updated in place
  (same components).

## D027: Icons line up with text by size: icon box = font size, centred on the line

- **Status:** Accepted, 2026-11-19. Decided by Claude at Christina's request ("u decide all of these"); open to change once she sees it.
- **Context:** Her reference is Revolut, where the icon matches the height of the first character beside it.
- **Options considered:** drawn glyph = cap height on the baseline; icon box = line height; glyph = font ascent.
- **Decision:**
  - The icon's 24 px box is scaled to the **font size** of the text beside it (15 px beside receipt lines, 22 px
    beside a screen title) and **centred on the line** (`alignItems: 'center'`). Our drawings fill 75% of their
    box, and DejaVu's capitals are 72.9% of the font size, so the drawn icon is as tall as a capital letter: the
    Revolut rule, with no per-size maths. Measured error: under 0.5 px at every size in the type scale.
  - **Gap:** one Mono character, 0.6 em (9 px at 15 px), so the icon sits on the receipt's character grid and grows
    with the iPhone's text size.
  - **Icons on their own** (tab bar, Back, Close, the bell) are 24 px, with a 44 x 44 pt touch area (Apple's
    minimum).
  - **Variant:** the app uses the Printed variant everywhere; Clean is the editable master in Figma.
- **Consequences:** Icon size is never a separate token: it follows the text style it sits with.

## D028: Screen titles have no extra letter spacing

- **Status:** Accepted, 2026-11-19. Decided by Claude at Christina's request ("u decide all of these"); open to change once she sees it. Settles D015's open point.
- **Options considered:** +8% like the section labels; none.
- **Decision:** 0. Section labels get +8% because 12 px capitals need air to stay readable; at 22 px Bold, Mono's
  fixed character width already spaces capitals evenly, and more spacing makes HOME read as H O M E.

## D029: The wordmark is FATOURATI in capitals, in two printed strengths

- **Status:** Accepted, 2026-11-19. Decided by Claude at Christina's request ("u decide all of these"); open to change once she sees it. Builds on D010.
- **Decision:**
  - **Capitals**, set in DejaVu Sans Mono Bold: the app's name is printed like the shop name at the top of a
    receipt (D012). VoiceOver still reads "Fatourati" (the image's label).
  - **Large** (48 px, launch screen and onboarding): edges displaced up to about 1 px with smooth noise, fade
    floor 45% (logotypes are exempt from contrast, D010).
  - **Small** (20 px, the Home header): lighter, edges 0.35 px, fade floor 75%, so it reads cleanly at header size.
  - Files: `frontend/assets/wordmark/fatourati-large.svg` and `-small.svg`, coloured by `currentColor`.
- **Consequences:** Each letter is its own shape with its own fade, so the fade varies across the word as well as
  down it.

## D030: The next six icons

- **Status:** Accepted, 2026-11-19. Decided by Claude at Christina's request ("u decide all of these"); open to change once she sees it. Extends D024.
- **Decision:** Notifications (bell), Close (X), Settings (gear), Add (plus), Flash (lightning bolt, for the scan
  screen), Gallery (picture frame, to pick a receipt photo). Same grid, stroke and printed look (D025, D026).
  All twelve are in `frontend/assets/icons/` (`name.svg` clean, `name-printed.svg` printed).

## D031: Spacing: a 4 px scale and 20 px screen margins

- **Status:** Accepted, 2026-11-19. Decided by Claude at Christina's request ("u decide all of these"); open to change once she sees it.
- **Decision:**
  - **Scale:** 4, 8, 12, 16, 24, 32, 48 px. Nothing in between.
  - **Screen side margins:** 20 px. On a 393 pt iPhone that leaves 353 px, which holds 39 Mono characters at 15 px:
    the width of a real 80 mm receipt line.
  - **Inside a section:** 8 px between a label and its content, 16 px between rows. **Between sections:** 24 px
    above and below a rule.
- **Consequences:** Settles "Layout" in DESIGN.md for phones; tablets are out of scope.

## D032: Shapes: square corners, dashed rules, no shadows

- **Status:** Accepted, 2026-11-19. Decided by Claude at Christina's request ("u decide all of these"); open to change once she sees it.
- **Decision:**
  - **Corners:** 0 everywhere. Receipt paper is cut square, and it keeps the app away from the
    rounded-card look of generated apps.
  - **Rules:** sections and receipt rows are separated by a **dashed** rule (1 px, 4 on / 3 off, colour `rule`), like
    the tear lines on a receipt. The tab bar's top edge is a **solid** 1 px rule, because it is the app's edge, not
    part of a receipt.
  - **Elevation:** none. No shadows, no cards; everything sits flat on the paper and is grouped by rules and space.
  - **Budget bars:** 4 px tall, square ends, on `track`.

## D033: The tab bar

- **Status:** Accepted, 2026-11-19. Decided by Claude at Christina's request ("u decide all of these"); open to change once she sees it. Confirms the proposed tabs: Home · Receipts · Scan · Budgets · Assistant.
- **Decision:**
  - Five equal tabs, 64 px tall plus the home-indicator area, on paper with a solid top rule.
  - Each tab: Printed icon (24 px) over its label in the section-label style (12 px Mono capitals, +8%).
  - **Selected:** icon and label in `ink`, with a 2 px ink bar at the top of the tab; the others in `ink-2`. The bar
    means the state is not shown by colour alone (WCAG 1.4.1).
  - **Scan** is the main action: a 44 x 44 px pen-blue square with the icon in paper colour (D018: pen blue is the
    main button), its label below in `ink`.

## D034: Money on screen

- **Status:** Accepted, 2026-11-19. Decided by Claude at Christina's request ("u decide all of these"); open to change once she sees it. Adopts the earlier proposal.
- **Decision:** dollars as `$6.60`, pounds as `450,000 LBP` (comma thousands, no decimals). A total that mixes
  both is shown in dollars and always says how: "$412.60 + 3,150,000 LBP at 89,500 LBP per $".

## D035: The Home screen

- **Status:** Accepted, 2026-11-19. Decided by Claude at Christina's request ("u decide all of these"); open to change once she sees it.
- **Decision:** top to bottom, inside the 20 px margins:
  1. **Header:** the small wordmark on the left, the bell on the right.
  2. **THIS MONTH · NOVEMBER** (section label), the month total in total-hero, the combined-currency line (caption).
  3. Dashed rule.
  4. **BUDGETS** with "See all" (pen blue, a link): the three budgets closest to their limit. Each row: name and
     "$spent / $limit" (receipt-line), a 4 px bar, and the state in words when it needs attention ("NEAR LIMIT ·
     89%", "LIMIT REACHED · 105%") in its colour.
  5. Dashed rule.
  6. **RECENT**: the last three receipts. Each row: shop name (shop-name style) and total, then date, time and item
     count (meta), with dashed rules between rows.
  7. Tab bar, Home selected.
- **Consequences:** The first screen to build in the app; Figma copy follows when Figma calls are available again.

## D036: Home greets the user by first name

- **Status:** Accepted, 2026-11-19. Asked for by Christina ("add a Hello, Name"); style decided by Claude at her
  request.
- **Decision:** "Hello, Christina" (the account's first name) is Home's screen title: screen-title style
  (DejaVu Sans Mono Bold, 22 / 26, capitals as a style, D015, D028), under the header with the wordmark. Home has no
  other title. To make room, Recent shows the two newest receipts in the first view; the rest scroll. This changes
  D035's "last three".

## D037: Home before any receipts, and the main button

- **Status:** Accepted, 2026-11-19. Asked for by Christina (versions "without entered data"); design decided by
  Claude at her request.
- **Decision:**
  - **Empty Home:** same layout as D035. The total reads $0.00 with "No receipts yet this month". Below it, one
    sentence on what scanning does ("Take a photo of a receipt. Fatourati reads the shop, the items and the total,
    in dollars or pounds.") and the main button, **Scan a receipt**. Budgets: a grey sentence ("Set a monthly
    limit for groceries, fuel or eating out, and see how close you are.") and a **Set a budget** link. Recent: "Receipts you scan show up here, newest first."
    No illustrations.
  - **Main button:** full width inside the margins, 48 px tall, square corners, `primary` fill, label in paper
    colour, total-line style (Mono Bold 16, capitals), with the 16 px Scan icon one character before the text
    (D027). Contrast 7.8 : 1 light, 8.5 : 1 dark. One main button per screen.
  - Helper sentences are DejaVu Sans (they are sentences, D006), grey (`ink-2`) where they only explain.

## D038: The brand colour is highlighter yellow, on the wordmark

- **Status:** Accepted, 2026-11-23. Chosen by Christina from the Home canvas ("Yellow A, highlighted wordmark").
- **Context:** Christina found the screens dull and wanted a pop of colour tied to Fatourati itself, not to the data.
- **Options considered:** highlighter yellow on the total; an end-of-roll pink stripe; yellow on the wordmark
  (A); a yellow top band (B).
- **Decision:** Highlighter yellow, `highlight` #f5e54a (light) / `highlight-dark` #e8d84a (dark), drawn as a
  flat swipe with slightly uneven edges **behind the wordmark**, and behind the selected tab's label (it replaces
  D033's 2 px ink bar). Text on yellow is always ink #1c1d21, in both themes (13.0 : 1 and 11.5 : 1). Nowhere else.
- **Consequences:** Pen blue keeps meaning "you can tap this" (D018); yellow means "Fatourati". The app icon
  should use the same yellow (not designed yet).

## D039: Paper by screen: yellow launch, lightly creased everywhere else

- **Status:** Accepted, 2026-11-23; the creased paper is replaced by D042 (plain white). Chosen by Christina from the canvas (launch "Yellow", sign in and Home "Lightly
  creased"). She rejected the heavily crumpled experiment for every screen.
- **Decision:**
  - **Launch screen:** a full page of yellow paper (`highlight` #f5e54a with the fine grain) and the large wordmark
    in ink, centred. Same in dark mode (no dark version).
  - **Sign in, create account, Home:** "lightly creased" paper: the light paper becomes milky **#f7f8f6** (was
    #f3f4f1), with a fine grain (`assets/paper/grain-light.png`, 256 px tile) and soft crease shading
    (`assets/paper/wrinkle-light.png`, stretched once over the screen). Dark mode keeps paper-dark **#17181b**
    with `grain-dark.png` and `wrinkle-dark.png`.
  - The textures are images, not gradients (D007 stands).
- **Consequences:** Contrast on #f7f8f6 is slightly higher than before (ink 15.8, ink-2 6.5, pen blue 8.1,
  near-limit 5.6, limit-reached 6.3). Dark paper stays #17181b because the dark "limit reached" red (#e0524f) has no
  margin (4.6 : 1; on a lighter #1a1b1e it would be 4.5). The crease shadows are faint (at most 7% ink) and only
  darken the paper, so light-mode contrast does not drop.

## D040: Sign in and create account

- **Status:** Accepted, 2026-11-23 (design from the canvas; Apple and password reset left out by Christina).
- **Decision:**
  - Layout from the mockups: large highlighted wordmark, the screen title (SIGN IN / CREATE ACCOUNT), one grey
    sentence, the fields, the main button (D037), a link to the other screen at the bottom.
  - **Fields are fill-in lines**, like "Signature: ____" on a receipt: a section-label caption above, a single 1 px
    ink line under the value, no box, square everything. Value text in receipt-line style. Password has a
    pen-blue SHOW / HIDE.
  - **Not built yet:** "Continue with Apple" and "Forgot password?" (the backend supports neither). They come back
    as their own features.
- **Consequences:** The "or" divider and the outlined secondary button wait for Apple sign-in.

## D041: Accounts have a first name and a gender

- **Status:** Accepted, 2026-11-23. Asked for by Christina.
- **Decision:**
  - Sign-up asks for **first name** (required; Home greets with it, D036) and **gender**: Female, Male, or Prefer
    not to say (required choice; "Prefer not to say" is a real answer).
  - Gender control: three equal square options in one row under a GENDER caption, 48 px tall, 1 px `rule` border,
    labels in section-label style (capitals, may wrap to two lines); the chosen one has a 2 px pen-blue border and
    pen-blue label (it is something the user changes, D018).
  - Backend: `users` gain `first_name` and `gender` (`female` | `male` | `prefer_not_to_say`); register takes them,
    `/auth/me` and login return them.
- **Consequences:** Existing accounts have no name or gender until they set them (no profile screen yet). The
  assistant could use gender to address the user correctly in Arabizi; that is a separate change.

---

## D042: Plain white paper, no crease

- **Status:** Accepted, 2026-11-25; replaced by D044 (the invoice design). Asked for by Christina after trying the app on her iPhone ("remove the creasing
  and make it just white, all pages"). Replaces the lightly creased paper of D039.
- **Decision:**
  - Sign in, create account, Home and every other app screen sit on flat paper: **#ffffff** in light mode, the
    same **#17181b** in dark mode. No grain, no crease shading. `wrinkle-light.png`, `wrinkle-dark.png` and
    `grain-dark.png` are deleted; `grain-light.png` stays for the yellow launch.
  - The launch screen stays yellow with its grain (D039); it never had a crease.
- **Consequences:** Contrast on white is a little higher than on #f7f8f6 (ink 16.8, ink-2 6.9, pen blue 8.6,
  near-limit 5.9, limit-reached 6.7). The main button's label uses the `paper` token, so it is now white on pen
  blue. Dark mode keeps its colour, only its textures go.

## D043: Settings: appearance and sign out, from a gear on Home

- **Status:** Accepted, 2026-11-25; replaced by D044 (light only, settings from the wordmark). Christina chose where settings open from and what the appearance setting
  offers, after finding no way to leave dark mode or to sign out on her iPhone. The rest are my calls, on her
  standing instruction to decide small details myself.
- **Options considered:** the gear in Home's header (chosen), a SETTINGS link at the bottom of Home, or tapping the
  wordmark. For appearance: Phone / Light / Dark (chosen), Light / Dark only, or dropping dark mode.
- **Decision:**
  - **Home's header:** the gear (D030) to the left of the bell. Their 44 pt touch areas sit side by side, so the
    two 24 px icons are 20 px apart. The gear opens Settings, pushed over the tabs (iOS slide), with Back.
  - **Settings screen**, laid out like Home on plain paper (D042): a 44 px header with Back (left, 12 px padding),
    the SETTINGS screen title, then sections 24 px apart with a dashed rule between them:
    - **APPEARANCE:** Phone, Light, Dark, as three equal square options (the gender control of D041, now the
      shared `OptionRow`). Phone is the default and follows the iPhone (D003). The choice applies at once to the
      whole app, status bar included, and is kept on the phone (it survives signing out).
    - **ACCOUNT:** the email in `meta` style, then SIGN OUT as a pen-blue link (section-label style). Signing out
      needs no confirmation and goes straight to sign in.
  - The temporary SIGN OUT link at the bottom of Home is removed.
- **Consequences:** D003 ("follow the phone") stays the default, with an override. The bell still does nothing.

## D044: The invoice design replaces the first design

- **Status:** Accepted, 2026-11-26. Christina brought a new design (`frontend/design/`, from her design handoff)
  and asked to follow it absolutely, keeping only her five tab icons from the first design.
- **Decision:**
  - `frontend/design/` is the source of truth: `DESIGN.md` (the spec), `theme.ts` (the tokens, re-exported by
    `src/shared/theme/tokens.ts` untouched), `screens/` and `reference/` (exact values). Colours the reference
    screens use that `theme.ts` does not name are added in `tokens.ts`, each with its screen; a test checks
    each one appears in `reference/`.
  - Kept from the first design: the printed icons for Home, Receipts, Scan, Budgets and Assistant (tab bar,
    and the empty Recent box). Everything else (DejaVu, pen blue, yellow, the wordmark artwork, plain paper,
    the yellow launch, D002-D043's looks) gives way to the invoice design.
  - Christina's answers (2026-11-26):
    - This round rebuilds the screens that exist: launch, sign in, create account, Home and empty Home, the tab
      bar, settings. Receipt detail, Budgets and the two Assistant screens come next, as their own features.
    - **Light only.** The design has no dark colours, so dark mode and the Phone / Light / Dark setting of D043
      are removed; the status bar is always dark.
    - **Forgot? and Continue with Apple** are left out until the backend supports them.
    - **Create account and Settings** are built from the design's parts. Create account is the sign-in frame
      with the four fields; gender uses the Assistant's segmented switch. Settings opens from the Fatourati
      wordmark on Home (the design's header has only the bell; D045 moves it to an account button): the receipt screen's top bar, an ACCOUNT sheet
      (name, email) and an outlined Sign out.
  - My calls, on her standing instruction to decide small details:
    - **Invoice number:** one invoice a month, counted from the month of the first receipt (Nº 0001 is that
      month, and a new user's).
    - **The table** lists the three budgets closest to their limit (every budget since D048), then "Everything else" = the dollar total
      minus those categories, so the rows add up to TOTAL. A budget is red once spent passes its limit.
    - **The older months** behind the invoice are the two months before this one, shown once the user has a
      receipt from before this month. They are not tappable yet (switching months is not designed).
    - **The note** says "Set your first monthly budget" (opens Budgets) until there is a budget, then
      "Ask me — “adey sarafet 3al akel?”" (opens the Assistant; the design's "addeh sraft 3al akl" is
      wrong Arabizi, corrected by Christina on 2026-11-26, as is the Beta placeholder: "S2al bel arabizi… e.g.
      adey dafa3et?").
    - Create account's heading: "Start a fresh invoice."; field errors are 13 px `redText` under the line;
      the button shows a spinner while busy and turns `cobaltPressed` while pressed.
    - The torn teeth are part of the creased sheet (the gaps are painted in the colour behind), as the
      design's CSS mask does; slips lying on other slips keep plain teeth under them.
- **Consequences:** The fonts are Geist, Geist Mono and Noto Naskh Arabic (only the weights used are
  bundled). The crease needs `mixBlendMode`, which Expo SDK 58's New Architecture has. Loading and error looks
  are still not designed (a spinner, and a sentence with Try again).

## D045: An account button by the bell opens Settings

- **Status:** Accepted, 2026-11-26. Christina found Sign out hidden behind the wordmark (D044) and chose an
  account icon by the bell (over a gear, or a Settings link at the bottom of Home).
- **Decision:** Home's header has a person icon left of the bell, drawn in the design's line style (24 view
  box, 1.7 stroke, 20 px in a 44 px button), labelled "Account and settings" for VoiceOver. It opens
  Settings. The wordmark is no longer a button.
- **Consequences:** One icon the design does not have; it follows the bell's style exactly.

## D046: Budgets, and the budget form as a sheet

- **Status:** Accepted, 2026-11-26. Built from design/screens/06-budgets.png. Christina chose the form as a
  sheet from the bottom and a blank budget sheet for no budgets; the rest are my calls.
- **Decision:**
  - **Budgets** follows screen 06: title, ‹ month ›, the black +; the budget sheet; one creased slip per budget
    (over-budget first, then by % used); the dashed Everything else box. Next is disabled on the current month;
    earlier months can be browsed.
  - **The sheet** adds the budgets up in dollars, pound budgets at today's rate. "N days left" counts the days
    after today; on the last day "Last day"; earlier months say "Month ended" and show no pace.
  - **Pace** ("$2.13 a day") = left ÷ days left (DESIGN.md §5), "$0.00 a day" when over; on the last day, all
    that is left.
  - **Everything else** = the month's dollar spending outside every budget. Shown when above zero, and always
    while there are no budgets.
  - **No budgets:** a blank sheet, $0.00 in grey and "No budgets yet. Set a monthly limit for a category."
  - **The form** is an iOS sheet on the sign-in form's clean paper. New (from + or Set budget): NEW BUDGET and the
    month, "Set a monthly limit.", "It applies from November 2026 onwards." (the backend sets a limit from a
    month onwards), CATEGORY as the Assistant's chips (only categories without a budget; the chosen chip is ink
    with light text, like the user's chat bubble), MONTHLY LIMIT, CURRENCY (USD / LBP, the segmented switch),
    Save budget. Edit (tap a slip): EDIT BUDGET, the category as the heading, the same fields filled in, and an
    outlined Remove budget, which asks first (iOS alert) because it removes the budget for every month.
  - Limits: positive, dollars with at most two decimals, pounds whole; commas are fine.
- **Consequences:** New icons in the design's line style: the month chevrons and the + (copied from reference 06).
  Creating a category from the form is not designed yet.

## D047: The Assistant, with text answer cards for now

- **Status:** Accepted, 2026-11-26. Built from design/screens/07 and 08 on the two assistant modes merged from main
  (Standard with Claude Sonnet, Beta with the fine-tuned Qwen). Christina chose text cards for now; the rest are
  my calls.
- **Decision:**
  - The screen follows 07 / 08: title and + (new conversation), the two-line segmented switch (Assistant ·
    Claude Sonnet / Arabizi BETA · Fine-tuned Qwen), day separators ("Today · 26 Nov"), ink question bubbles
    (Arabizi questions in Geist Mono), creased answer cards with ASSISTANT or ARABIZI · BETA, and the message
    field with the cobalt send button and each mode's placeholder.
  - **Answer cards are text for now:** the answer's sentence with amounts in bold Geist Mono (Markdown **bold**
    kept as bold), or its table when the backend sends one. The design's budget bar and Beta's category header
    with a big amount wait until the backend sends what an answer is about.
  - **Beta:** the dashed BETA note; Show / Hide query on answers with SQL; "Was this right?" ✓ / ✗ on the
    latest data answer, stored as the answer's rating (training data); a chosen button turns ink with a white
    mark; choosing it again clears it.
  - Each mode opens its newest conversation and keeps it while switching; + starts an empty one (created by its
    first question).
  - **Asking:** the question shows at once, then a card with a spinner ("Thinking…", Beta "Reading your
    receipts…"). If the backend refuses (today's Standard limit, still answering), its sentence shows above the
    field and the question goes back into the field. Answers may take up to 90 s.
  - **Suggestions** in Standard only, under the conversation: "Where can I cut back?" and "Compare to <last
    month>", asked with one tap.
  - When a mode cannot answer (not set up, today's limit, the monthly cap), a sentence says so and Send is off.
- **Consequences:** New line icons from the reference: send, the query chevron, ✓, ✗, and + for a new
  conversation. Conversation history (older conversations) is not designed yet.

## D048: Home's invoice lists every budget

- **Status:** Accepted, 2026-11-26. Christina's fourth budget (Transport, set through the assistant) was missing
  from Home: the invoice listed only the three budgets closest to their limit, and unused budgets tied at 0% were
  cut by name.
- **Decision:** The invoice table lists every budget of the month, closest to its limit first (then by name),
  then Everything else, which is now only spending with no budget. More budgets make a longer invoice.
- **Consequences:** Replaces D044's "three closest" rule. Everything else no longer includes budgeted categories.

## D049: Pound budgets in the invoice table: short amounts with LBP under the limit

- **Status:** Accepted, 2026-11-26. Christina's Shopping budget of 150,000,000 LBP barely fit the invoice's fixed
  LIMIT (60 px) and SPENT (84 px) columns. She chose short amounts and asked for the currency to show.
- **Decision:** In Home's invoice table, pound amounts from a million up are short: "150M", "1.25M" (two decimals
  at most), "2.5B" from a billion; below a million they stay exact ("450,000"). The same goes for "148.75M left"
  and "+600,000 over". Every pound budget shows a small LBP cap label under its limit; dollar budgets show none
  (the invoice is in dollars). Budgets and the budget form keep the full numbers.
- **Consequences:** Only the invoice table shortens amounts; totals and receipts are exact everywhere.

## D050: The Receipts tab and a receipt's page

- **Status:** Accepted, 2026-11-26. Built from design/screens/13-receipts.png and 05-receipt-detail.png (the new
  handoff in frontend/design). Christina asked for simple versions of the parts with no screen yet (search, the
  month picker, Split items); the details are my calls.
- **Decision:**
  - **Receipts tab** (screen 13): the month and its total ("Total $447.80"; "N receipts shown" while narrowed),
    the filter chips (All, the month's categories by number of receipts, Other for receipts with no category),
    and one long creased roll grouped "This week" (since Monday) and "Earlier in November" ("In October" for a
    month with nothing this week), ending with the month before and "Older receipts →". Only confirmed
    receipts. Rows are the same as Home's (now one shared ReceiptRow), and open the receipt.
  - **Search** (simple): the search button opens a field over the list, matching shops and categories.
  - **Month** (simple): the calendar button opens the Budgets-style ‹ November 2026 › switcher. (Replaced by
    D067: the switcher is always in the header, and the roll's "Older receipts →" is gone.)
  - **A receipt's page** (screen 05): Back, RECEIPT, share (the receipt as text); the creased receipt with its
    category and "18 Nov · 18:42" (the printed date, the time it was added), the shop and total, ITEM / QTY /
    AMOUNT (QTY is the size when known, "1 kg", else the count), TOTAL · N ITEMS (the payment method is not
    read, so "card" is left out), and "Groceries after this" when the category has a budget that month.
  - **Change category** (a sheet): category chips; every item follows the new category.
  - **Split items** (simple, a sheet): each item with a row of category chips; an item in the receipt's own
    category is saved as following it. On the page, an item in another category shows that category in small
    cobalt capitals under its name.
  - Both save through the backend's confirm, which corrects a confirmed receipt; every value is kept.
- **Consequences:** The list opens each receipt of the month to count its items (the list endpoint leaves items
  out). Dashed lines are now drawn at 100% width, never from a measured width.

## D051: The scan flow

- **Status:** Accepted, 2026-11-27. Built from design/screens/09-12. Christina chose the fixed tip and no Long receipt
  (Expo Go has no live receipt detection; the backend reads one photo per receipt) and CHECK THIS from the
  backend's flags; the rest are my calls.
- **Decision:**
  - The Scan tab opens the flow full screen over the tabs (it is not a tab to stay on).
  - **Camera** (screen 09): dark; Close, "Scan receipt", flash; the viewfinder with white corner brackets; the pill
    is a fixed tip, "Hold the phone steady"; Upload (photo library) and the shutter; no Long receipt. Without
    camera access it says so and offers "Allow the camera"; Upload still works.
  - **Reading** (screen 10): the photo as a creased slip with a moving cobalt scan line and tint; the app sends it
    (POST /receipts) and asks every 1.5 s until it is read (up to 90 s). The backend reads everything at once, so
    the rows (Store, Date, Items, Total) tick off one after another as soon as it has, then Review opens. If the
    photo cannot be read: Retake, or "Fill it in by hand" (Review with empty fields).
  - **Review** (screen 11): Store, Date (dd/mm/yyyy) and USD / LBP to edit; the first four items, "+ N more items";
    the total to edit; "✓ Items add up to the total" or, when they don't, "The items add up to $X, not the total.
    Check the total." in red. CHECK THIS (cobalt tint, cap, dashed cobalt underline on the amount) marks: the
    store, date or total when the backend flagged them missing (or the date in the future), and items the reader
    could not name. Category chips (the backend's suggestion chosen, "Suggested from the store" while it is);
    "Save to <month> invoice". It needs a store, a real date, a total and a category. USD / LBP converts the
    receipt (D052). A pound total shows "≈ $" under it at the receipt's rate (else today's), as pound amounts do
    everywhere (DESIGN.md §5). Items are not edited here
    yet (Split items on the receipt's page changes their categories).
  - **Filed** (screen 12): "Filed under <category>", the receipt in a sentence, and the mini invoice: the category's
    budget before (struck through) and after, the receipt's part of the bar in cobalt, "+X from this receipt",
    what is left, and the month's total before and after; without a budget, just the amount. View receipt, Scan
    another, Done.
  - Retake, Back and Cancel delete the unsaved receipt (DELETE /receipts/{id}), so drafts don't pile up.
- **Consequences:** expo-camera, expo-image-picker and expo-image-manipulator (all run in Expo Go) are dependencies.
  Photo uploads get 60 s and go through React Native's XMLHttpRequest (Expo's fetch cannot send file parts).
  Photos are shrunk to 1200 px on their short side before upload: measured 2026-11-27 on Christina's receipt,
  Gemini took 42-62 s for the full 4032 x 2868 photo and 6 s for a 1600 px copy (same image tokens, no thinking
  tokens either way; a lower thinking setting did not help).

## D052: Review's USD / LBP switch converts the receipt

- **Status:** Accepted, 2026-11-27. Christina scanned a 130,000 LBP receipt and pressed USD, which relabelled it
  $130,000 (the switch meant "printed in"). She chose conversion.
- **Decision:** Picking the other currency converts the total and every item at the receipt's rate (else today's):
  130,000 LBP becomes $1.45; dollars keep cents, pounds are whole. If the items added up, the total becomes the
  converted items' sum, so rounding never trips the warning. Switching back to the currency it was read in
  restores the printed amounts exactly. A converted receipt says "Converted from LBP at 89,500 LBP per $" under the
  total, and is saved in the currency shown. A pound total shows "≈ $" under it.
- **Consequences:** A receipt the reader got wrong (dollars read as pounds) is now fixed by editing the amounts, not
  by the switch.

## D053: Items show their printed name, not the reader's clean name

- **Status:** Accepted, 2026-11-27. Christina saw "RIM SPARKLING WATER" shown as "water" and "TEREA" as "tobacco".
- **Decision:** The receipt page, Split items and Review show an item's printed text (`description`) in sentence
  case when printed in capitals ("Rim sparkling water"), without a size the QTY column shows ("LABNEH 1KG" ->
  "Labneh", "EGGS X12" -> "Eggs"). Arabic and mixed-case names stay as printed. The reader's `normalized_name`
  ("water") is unchanged and stays what the assistant uses to compare products across shops and brands; it is
  shown only when nothing was printed.
- **Consequences:** None for saved data; display only.

## D054: Search looks through every month and every item

- **Status:** Accepted, 2026-11-29. Christina chose all four options below (the design has no search results
  screen, DESIGN.md §6). Replaces D050's simple search, which matched shops and categories in the month shown.
- **Options considered:** this month first with a "Search every month →" link; the usual row only; the whole
  receipts' totals or a count only above the results; showing a close name's results straight away, or exact
  matches only.
- **Decision:**
  - **Scope:** typing replaces the month's roll with matches from every month (`GET /receipts/search`), newest
    first, under a cap heading per month ("NOVEMBER 2026"). The chips and month switcher hide while searching;
    clearing the field brings the month back. The search is sent once typing pauses (300 ms).
  - **What matches:** every word typed, ignoring case, in the shop, the category or an item (its printed name,
    generic name, brand or own category). Words found in the shop or category narrow the receipts and the rest
    pick the items, so "spinneys labneh" is the labneh bought at Spinneys.
  - **Rows:** the usual receipt row, with the matching items under the subline in ink ("Labneh · 6.20"), at most
    two, then "+ 3 more items".
  - **Total line:** the quoted query in caps on the left, "3 receipts · $18.60" on the right: the matching items
    added up (whole receipts for a shop or category), in dollars at each receipt's own rate.
  - **Nothing found:** "No receipts match “terrea”." and, when the user has a similar name, a cobalt link
    "Did you mean terea? →" that searches it. Nothing is shown until it is tapped.
  - The newest 100 matches are listed ("Showing the newest 100. Type more to narrow it down."); the count and
    total cover them all.
- **Consequences:** The search rules live in the backend (`backend/app/domain/receipts/search.py`), so the
  assistant or another screen can reuse them. A row with matching items gets 10 px of padding above and below.

## D055: Review's items can be corrected

- **Status:** Accepted, 2026-11-29. Christina tapped "Tap to edit" expecting to fix items; in the design it is
  only a hint (Store, Date and Total are edited in place) and items could not be edited. She chose to make
  items editable over making the hint focus the Store field or leaving it as designed. Not in the design: built
  from the sheet's own parts, as her chosen preview showed.
- **Decision:**
  - Tapping an item row opens it under the row: an **Item name** field and an **Amount** field (mono, 110 wide),
    the same cap-label fields as Store and Date, then **Remove item** in red text. Tapping the row again closes
    it; one item is open at a time. "Tap to edit" stays a plain hint, as designed.
  - A name typed for an item the reader could not name also becomes its generic name, so CHECK THIS clears and
    the assistant can find it; correcting a name keeps the generic one ("TEREA" stays "tobacco").
  - Saving checks each item as the backend does: a name, and an amount from 0 up with at most two decimals
    (none for pounds). The first item with a problem opens with the message under it.
  - The USD / LBP switch keeps corrections: switching back restores the amounts last read *or typed* in that
    currency (D052 restored only the amounts as read).
- **Consequences:** Amounts typed with thousands commas ("1,200") are read as 1200 everywhere on Review.

## D056: A photo that is not a receipt says so

- **Status:** Accepted, 2026-11-29. Tried on the real reader: a blank page and a chat screenshot came back empty
  (Review opened blank), and a Budgets screenshot came back as a made-up $320.90 receipt that could be saved.
- **Decision:** The reader also answers whether the image is a receipt. If not, the receipt fails at once (not
  retried) and Reading shows "This doesn’t look like a receipt. Retake it with the whole receipt inside the
  corners, or fill it in by hand." with **Retake** and **Fill it in by hand**, the same buttons as an
  unreadable photo, so a real receipt the reader misjudges can still be saved.
- **Checked:** 7 of 7 right on the real reader: the four non-receipts were refused, and Christina's three
  receipts (Atyab Farooj, New Foodies twice) still read with their shops, totals and items.
- **Consequences:** The backend flags such a receipt `not_a_receipt`; the reason is kept in its
  `raw_extraction` (no migration).

## D057: Signing in happens on Microsoft's page

- **Status:** Replaced by D059 (2026-11-29), which brings the forms back. Was accepted 2026-11-28.
- **Context:** Accounts moved to Microsoft Entra External ID (docs/auth-migration-plan.md), whose own page asks
  for email, password and the profile, and handles password reset.
- **Options considered:** one button; one button with a hint line; two buttons (Sign in, Create an account).
- **Decision (Christina):**
  - The sign-in screen keeps the slips, the SIGN IN label, the heading and "Welcome back. Your receipts are where
    you left them.", with **one cobalt button, "Continue"**. No fields, no create-account screen or link.
  - Settings shows **first name and surname** as the name line.
  - Sign out also **opens Microsoft's sign-out page**, which the person closes.
- **Consequences:** Microsoft's pages have their own look. GenderChoice and the form checks are removed.
  Closing the sign-in page says nothing.

## D058: Settings shows the profile and can delete the account

- **Status:** Accepted, 2026-11-29. Replaces D057's name line on Settings. D059 removes its sign-out page.
- **Context:** Christina asked for the name, family name and gender on Settings, and a delete account button.
  iPhone signs in in a private browser session, so Microsoft's sign-out page had no session to end there.
- **Decision (Christina asked for the above; the details were chosen while building it):**
  - Settings shows a labelled row each for **First name, Family name, Gender and Email**. What the account lacks is
    left out.
  - **Delete account** asks first. It deletes the Fatourati data (receipts and their files, budgets, chats), then
    signs out. It does **not** delete the Microsoft sign-in, and the question says so.
  - Sign out opens Microsoft's sign-out page **on Android only**.
- **Consequences:** Signing in again after deleting starts a new, empty account.

## D059: Sign in and create account in the app, with Microsoft Entra behind them

- **Status:** Accepted, 2026-11-29. Replaces D057, and D058's sign-out page.
- **Context:** Christina wants the app's own screens, as before Entra, not Microsoft's web page, mainly for the
  demo. Accounts and passwords stay in Entra.
- **Options considered:** Microsoft's hosted page (D057); the app's own screens on Entra's Native Authentication
  API; our own accounts again.
- **Decision (Christina asked for the old screens on Entra; the details were chosen while building it):**
  - Sign in: email and password, as in D040.
  - Create account: the old form plus **Family name** (Entra's sign-up collects it), then a second step on the same
    screen for the **code Entra emails**, with "Send a new code" and "Change your details".
  - The password hint asks for a mix of characters, because Entra refuses weak passwords.
  - **Confirm password** under the password, on create account and on reset (Christina, 2026-11-29), as Microsoft's
    page had it.
  - No Apple. "Forgot password?" was added by D060, Google by D061.
  - Sign out forgets the tokens; there is no browser session to end.
- **Consequences:**
  - The app handles the password and sends it to Entra. Microsoft and RFC 8252 recommend the system browser
    instead; this is a deliberate choice for this project.
  - Google cannot sign in on these screens; it opens a browser (D061).
  - Native authentication has to be switched on for the app registration.

## D060: Forgot password

- **Status:** Accepted, 2026-11-29.
- **Context:** D059 left the app without a password reset; Christina asked for it.
- **Decision (Christina asked for the reset; the details were chosen while building it):**
  - **"Forgot?"** beside the Password label on Sign in, as in the design.
  - One screen in the sign-in frame, three steps: email; the code Entra emails ("Send a new code"); the new
    password. Then the person is signed in.
  - The reset does not tell which emails have an account (changed 2026-11-29 after the security review; first it
    said "No account uses this email"). Every email goes on to the code step, which says "If an account uses …, we
    sent it a code"; for an unknown email nothing is sent and no code is accepted. Create account still says when an
    email is taken, as Entra does.
  - If Microsoft never confirms the change, the screen says so and points to Sign in, without claiming either way.
- **Consequences:** Email one-time passcode must be enabled for all users in the tenant.

## D061: Continue with Google, in the browser

- **Status:** Accepted, 2026-11-29.
- **Context:** Christina set up Google sign-in and asked for a button. Entra's native authentication does not offer
  Google, and Google does not allow signing in on another app's own screens.
- **Decision (Christina asked for the button; the details were chosen while building it):**
  - An outlined **"Continue with Google"** under Sign in, where the design had Apple.
  - It opens the system browser (authorization code + PKCE) with `domain_hint=Google`, which goes straight to
    Google. Closing it says nothing.
  - Sign out forgets the tokens and opens no sign-out page.
- **Consequences:**
  - The browser code, its packages and the Expo Go workarounds with the return page are back, for Google only.
  - A first Google sign-in may show Microsoft's page asking for the details Google does not give (gender).
  - The same person with email and with Google may get two separate accounts.
  - Apple's App Store asks for a further sign-in choice when Google is offered (not relevant to the demo).

## D062: The Android return page looks like the app

- **Status:** Accepted, 2026-11-29.
- **Context:** The return page that sends Expo Go on Android back to the app after Google sign-in (D061,
  `deploy/auth-return/index.html`) was a plain black-and-white page. Christina asked for it to look like the usual
  "signed in, return to the app" pages and to match Fatourati.
- **Options considered:** a creased sign-in slip in the invoice style (Account / Next step / Status rows), or the
  usual plain layout of such pages. Error icon: cobalt, an ink outline, or red.
- **Decision (Christina chose the standard layout and text and a red error icon; the rest follows DESIGN.md):**
  - Grey background, the "Fatourati فاتورتي" wordmark, then the layout of the Scan "Filed" screen: a 56px icon
    circle, a 26/600 heading, one sentence, a full-width cobalt button, a backup link and a note under a dashed rule.
  - Signed in: cobalt check, "You're signed in", "Return to Fatourati to continue.", **Open Fatourati**, "App didn't
    open? Try again", "You can close this tab after returning to the app."
  - Failed: red `#B3261E` "!", "Sign-in failed", "Return to Fatourati and try again.", the same button (the app
    shows the error itself).
  - Opened directly: red "!", "Something went wrong", "This page can only be opened during sign-in. Return to
    Fatourati and try again.", no button.
  - No slip, and the return address is not shown on the page. Light only (D044).
- **Consequences:** Red is no longer only for over-budget: it is also the error icon on this page. The page loads
  Geist and Noto Naskh Arabic from Google Fonts and falls back to the system font without them.

## D063: Delete account deletes the Microsoft sign-in too

- **Status:** Accepted, 2026-11-29. Changes D058's delete question.
- **Context:** The backend now also deletes the person's account in Entra through Microsoft Graph
  (docs/auth-migration-notes.md), so D058's text ("Your Microsoft sign-in is not deleted") became wrong. Christina
  asked for the standard wording of high-quality apps for this question.
- **Options considered:** say what is deleted and that the same email can sign up again; a short paragraph only;
  a line for Google sign-in.
- **Decision:** the usual destructive-confirmation pattern. The title stays "Delete your account?". The body says
  it is permanent, names what goes and what happens next, and ends on its own line with "This can't be undone.":
  "This permanently deletes your account and all your data, including receipts, budgets and chats. You'll be
  signed out and won't be able to sign in with this account again." The buttons stay **Cancel** and a red
  **Delete**.
- **Consequences:** Signing up again with the same email works (tested 2026-11-29) and starts a new account. If
  Microsoft cannot be reached, the backend retries the sign-in deletion later, so for a short time signing in may
  still work.
- **Amended 2026-11-30:** the text follows the backend. `GET /auth/me` says whether deleting also deletes the
  Microsoft sign-in (`deletes_sign_in`). When it does not (the Graph settings empty, for example because it is
  billed), or the app does not know yet, Settings says instead: "This permanently deletes your Fatourati data,
  including receipts, budgets and chats, and signs you out. Your Microsoft sign-in is kept: signing in with it again
  starts a new, empty account." followed by "This can't be undone.". The app never promises a deletion the backend
  will not do.

## D064: A receipt's photo can be seen, and the total gets its own line

- **Status:** Accepted, 2026-11-30. Christina wanted to see the actual receipt without replacing anything. She
  compared mockups: on the receipt page a thumbnail beside the shop (A), a Photo row at the end of the sheet (B),
  or a top-bar button (C); on Review a Details / Photo switch (D). She chose A. Before agreeing she asked how a
  long shop name and a pound total fit ("Atyab Farooj" had wrapped, the total was huge). Of three ways shown with
  four receipts (A1 the total on its own line, A2 the total drops only when it does not fit, A3 the total shrinks),
  she chose A1. She left Review's entry to me: the switch, since checking the reader's lines is what Review is for.
- **Decision:**
  - **Receipt page, header (A1):** a 44×58 photo thumbnail (no radius, 1px `ruleSoft` border, the camera's
    `cameraFrame` behind it, the photo cropped to fill) beside the shop name, which wraps to two lines at most.
    The total has its own line under them, right-aligned like the Amount column, mono 500 34 (it only shrinks for
    an amount too long for the line). This holds for every receipt, with or without a photo, dollars or pounds.
  - **≈ dollars under a pound total** on the receipt page (mono 12 `inkSoft`), as DESIGN.md §5 asks for pound
    amounts.
  - **The Amount column is 86 wide** (was 70) on the receipt page and Review, so "1,800,000" fits on one line.
  - **No photo, no thumbnail:** a receipt typed in by hand, or uploaded as a PDF, shows none; the name starts at
    the left.
  - **The photo, full screen:** the thumbnail opens it, dark like the camera (`cameraBg`, the photo on
    `cameraFrame`): Close, the shop over "18 Nov 2026 · 18:42" (mono 11.5 `cameraHint`), the photo fitted whole,
    "Pinch to zoom" under it (iPhone only; Android shows it fitted). If it cannot load: "The photo could not be
    loaded." and Try again.
  - **Review (D):** a Details / Photo switch under the top bar, drawn like the USD / LBP switch (Geist 13). Photo
    swaps the sheet for the photo (508 tall, "Pinch to zoom" over its foot); edits are kept, the category chips and
    Save stay. A receipt without a photo has no switch.
- **Consequences:** The backend serves `GET /receipts/{id}/photo` to the receipt's owner only, and receipts carry
  `has_photo`. Photos stay on the laptop's disk (`backend/uploads`); moving them to a cloud bucket is parked.

## D065: Subscriptions, entered by hand, with a reminder and a question on the day

- **Status:** Accepted, 2026-12-01. Christina wanted to enter subscriptions by hand and be told "your X is due in
  2 days". She compared mockups (the "Subscriptions options" canvas): next payments on Home (A), a Due row inside
  the invoice (B), or a slip on Budgets (C), and on the payment day either asking or adding it automatically with
  Undo. She chose A and asking, a new Subscriptions category, and a reminder set per subscription.
- **Decision:**
  - **Home, "Coming up" (A):** between the invoice and Recent receipts, a cap heading "Coming up" with "See all",
    then the next two payments as rows like the recent receipts: the date block (day over month), the name over
    "Tomorrow · every month" / "In 2 days · every month" (cobalt when due within the reminder), the amount right
    (pounds with "≈ $" under). Shown only when a subscription exists.
  - **Subscriptions page** (from See all or a row): Back, SUBSCRIPTIONS, the black +. One creased sheet:
    "SUBSCRIPTIONS · N" (cobalt) / "EVERY MONTH", "$59.91 a month" (mono 40) with the dollars + pounds line under
    it, a ruled NEXT / NAME / AMOUNT table (rows due soon tinted cobalt), a double rule and "TOTAL A MONTH". A
    weekly or yearly subscription counts as its monthly share. Cobalt "Add a subscription" at the bottom; tapping a
    row edits it.
  - **Add / edit** is a sheet like the budget form (D046), on clean paper: NEW SUBSCRIPTION / Cancel, "Add something
    you pay for regularly.", NAME, AMOUNT with USD / LBP, REPEATS (Every week / Every month / Every year), NEXT
    PAYMENT (dd/mm/yyyy), CATEGORY (chips; **Subscriptions**, a new default category, chosen first), REMIND ME
    (On the day / 1 day before / **2 days before**, the default / Don't remind me), Save subscription. Edit adds an
    outlined Remove subscription that asks first.
  - **The reminder:** a phone notification at the chosen time before: "Your Netflix is due in 2 days" / "$9.99 on
    Wednesday, 2 December." It also appears on a new **Notifications page**, opened by the bell (until now the
    bell did nothing), with the budget and receipt-read notices the backend already makes: TODAY / EARLIER groups
    on one paper roll, a cap label per kind (DUE IN 2 DAYS cobalt, OVER BUDGET red, RECEIPT READ), the time right,
    a cobalt dot on unread ones, and on the bell.
  - **On the payment day, ask:** "Did Netflix renew today?" with "$9.99 · every month · Subscriptions", outlined
    **Not this time** and cobalt **Yes, add it**, and "Yes adds $9.99 to your December invoice. Changed price? Tap
    the amount first." Yes saves the payment like a receipt (shop = the name, the category, the amount and date),
    so totals, budgets and the assistant count it; Not this time adds nothing. Either way the next payment date
    moves on.
- **Open:** the app has no icon yet; the phone notification uses a placeholder until it does. The assistant does
  not know subscriptions as such in this version (its prompt is being fine-tuned); it sees the payments as receipts.
  Update 2026-12-01: the Standard assistant now reads them (its get_subscriptions tool: next payment, amount, monthly
  cost); Beta still sees only the payments, as receipts (teaching it would need new training data).
- **Consequences:** New backend parts (subscriptions, their payments and the day-of question, a Subscriptions
  default category, notifications listed for the bell) and phone notifications scheduled by the app.

## D066: An invite on Home to add the first subscription

- **Status:** Accepted, 2026-12-01. Testing D065, Christina could not add her first subscription: the
  Subscriptions page opened only from Coming up, which showed only once a subscription existed. Options: a quiet
  invite in Coming up's place on Home, a Subscriptions row in Settings, or both. She chose the Home invite.
- **Decision:** while there are no subscriptions, Home shows the cap heading "Coming up" (no See all) over the ink
  rule, then "Pay for something every month?" (14, ink muted) and the cobalt link "Add a subscription", which
  opens the new subscription form, then the dashed rule like a row's. With one subscription or more it is the
  normal Coming up (D065). It stays hidden if the subscriptions could not be loaded.
- **Consequences:** the first way into subscriptions is from Home; after that, See all and the rows open the page.

## D067: Receipts change month in the header, like Budgets

- **Status:** Accepted, 2026-12-01. Replaces D050's month button and the roll's "Older receipts →" ending.
  Christina found the Receipts page's navigation confusing. The month switcher was hidden behind a calendar
  button, and the roll's end offered a second way to the month before. Options for where the switch goes: in the
  header like Budgets, as arrows on the month line, or a scrolling strip of months. For the roll's end: remove it,
  or keep it as a "‹ October 2026" shortcut. She chose the header and removing it.
- **Decision:**
  - The header is the Budgets one: "Receipts" on the left. On the right are the chevron ‹, the month in mono
    500 13 ("Nov 2026") and ›, then the search button. The calendar button is gone. › is faded and does nothing
    on the current month.
  - The roll just ends after the month's last receipt: no double rule, no month before, no "Older receipts →".
    The header is the only way to change month.
  - While a search is typed, the switcher hides (search covers every month, D054); clearing it brings it back.
- **Consequences:** The month list no longer works out whether older receipts exist (`hasOlder` is gone).

## D068: Users make their own categories, from a + New chip on every category row

- **Status:** Accepted, 2026-12-01. Christina asked the Standard assistant to "set a transportation budget for
  $100" and it could only offer the shared category "Transport". The backend already keeps private categories per
  user (1 to 40 characters, no clash with the shared ones, the user's own or the reserved view names, at most 50),
  so no migration is needed. Options for the app: a "+ New" chip at the end of every category row, a Categories
  page in Settings, or only the assistant making them. She chose the chip on every row, plus the assistant (below).
  Create only: no rename and no delete in this version.
- **Decision:**
  - Every row of category chips where the user picks a category ends with an outlined chip, "+ New": the budget
    form, the subscription form, a receipt's Change category sheet, each item's row in Split items, and Review.
    The Receipts tab's filter chips are filters, not a choice of category, so they do not get it.
  - It opens a small sheet on the budget form's clean paper (D046): cap `NEW CATEGORY` in cobalt with a cobalt
    "Cancel" link, a "Name" field, a full-width "Create category" button. On the phone it slides up as a page
    sheet over the screen it was opened from, so what was typed there (an amount, an item's name) is kept.
  - The backend's own sentence for a refused name (a clash, too long, too many) shows in red under the field, like
    the other forms; an empty name is asked for before anything is sent. The sheet stays open on an error.
  - On success the sheet closes, the new category is added at the end of the row (before + New) and is selected
    right away. In Split items it is added to every item's row but chosen only for the item whose chip was used.
  - The Standard assistant offers the same through two tools, `propose_category` and `confirm_category`, confirmed
    first like budgets: when the user names a category that is only a near match of one they have, it offers the
    existing one or a new one with their name, creates only after a clear yes, and can then go on to propose the
    budget in it. Beta is unchanged: it already reads the user's categories, private ones included.
- **Consequences:** a new `categories` feature (create only) feeds the chip. There is no way yet to rename or
  delete a category, so a mistyped one stays. The new category's name is used as typed (capitals kept, repeated
  spaces made one).

## D069: Add a receipt you don't have, by hand

- **Status:** Accepted, 2026-12-01. A Bolt or Uber ride has no paper receipt, and the app offered hand entry only
  after a scan failed. Christina chose to add it on the Scan camera screen and nowhere else.
- **Decision:**
  - The camera has the cobalt link "No receipt? Add it by hand" under the shutter. It opens a form in the scan
    flow, in the subscription form's style (D065): cap title "ADD WITHOUT A RECEIPT" with Cancel; Shop; Date
    (dd/mm/yyyy, today); Amount with the USD / LBP switch; Category chips; "What was it? (optional)"; a primary
    Save.
  - It saves a confirmed receipt with one item. The item is "What was it?", or the shop's name when that is empty,
    and its amount is the receipt's. Saving opens Filed (D051), as a scan does, and Cancel saves nothing.
  - The item's name goes through the user's own item names, as a subscription's payment does: "Ride" reuses an
    existing "ride". Names typed in Review's own item fields stay as typed.
  - The category is guessed while the shop is typed, until the user taps a chip: the category of the user's latest
    confirmed receipt from the same shop (ignoring case and spaces); else Transport for a ride app or taxi (the
    words bolt, uber, careem, taxi and service, which is the Lebanese shared taxi); else nothing, and Save asks to
    "Choose a category." as Review does. A guess shows "Suggested from the store", as on Review.
  - A receipt's page says "Added by hand" (12.5, ink muted) under the shop name when no file (photo or PDF) was
    kept for it, in place of the photo thumbnail (D064).
- **Since D080 and D081:** "What was it?" became ITEMS (D080), and the category chips became one row that opens the
  Category page (D081).
- **With D068:** the form's category row ends with the + New chip, like every other category row; a
  category made there is selected. A delivery service ("Bolt Food", "Uber Eats") is not taken for a ride.
- **Consequences:** no database column: the app reads `has_file` from the receipt, and the backend gives a typed
  item with no name the user's existing spelling of it.

## D070: The ف logo, and colour on Home from category inks

- **Status:** Accepted, 2026-12-01. Christina found the app had almost no colour (only over-budget red) and asked
  for variations with a logo, on Home first. On the "Home colour options" canvas she compared where colour comes
  from: category inks (A), more cobalt (B) or shop colours (C), and chose A. She then compared the top of the page:
  a receipt mark, a ف tile with a "vs last month" line and a labelled colour bar (T2), a letterhead and a cobalt
  cover. She chose T2. Of six ways to draw the ف and four with فاتورتي written in full, she chose the typeset ف
  tile ("logo 1"). She approved the whole page, the inks for the five categories the mockups had not shown, and
  that a user's own category takes one of the nine inks by its name (over one slate for all, or picking an ink).
- **Decision:**
  - **Logo:** a cobalt tile, corners 24 of 100, with the white ف of Noto Naskh Arabic Bold, drawn as the letter's
    outline (taken from the font) and centred on its ink. A typeset letter centres on the font's box, and the ف's
    dot and tail then sit it off-centre. In Home's header it is 30 px, with "Fatourati" (Geist 600 18) beside it.
  - **Category inks:** Groceries #1D6B3F, Dining #A64300, Transport the cobalt #2340C8, Subscriptions #0E6E73,
    Utilities #55606E, Health #9B2C5E, Shopping #6A3D9A, Entertainment #0F6A9A, Household #6B6421, and #7A7974 for
    no category and "Other" (bars and squares only). All pass 4.5 : 1 as text. Dining's orange was darkened from
    the mockup's #B84A00 to pass on the grey. Red stays the only over-budget colour.
  - **Invoice top:** "+$32.10" over "vs 1–23 Oct" beside the total: this month so far against last month up to the
    same day (my call: half a month against a whole one would mislead), hidden when last month has no receipt.
    Then a colour bar of the three biggest categories and "Other" (my call: named "Other", because "Everything
    else" already means "not in a budget" in the table), with a legend of whole percents that add up to 100.
  - **Budget table:** an ink square before each name, and the bar in the ink.
  - **Rows on Home** (Recent receipts, Coming up): a letter tile in the category's ink after the date; the
    category word in its ink.
- **Consequences:**
  - The design handoff gains reference/14-home-colour.html, so the token test still checks every added colour.
  - The Receipts tab and other screens keep their rows unchanged for now.
  - The sign-in screens keep the wordmark.
  - The app icon on the phone is still open; the logo could become it.

## D071: An over-budget bar keeps its ink, and the rate is fine print under TOTAL

- **Status:** Accepted, 2026-12-01, after Christina saw D070 on her phone.
  - **The bar:** an over-budget Shopping row had a purple square over an all-red bar, two colours that disagreed.
    Options: ink up to the limit and red past it; the whole row red; or an ink bar with only the numbers red. She
    chose the first.
  - **The rate:** "$412.60 + 3,150,000 LBP · 89,500" was too many numbers. Options for the rate: fine print under
    TOTAL, beside the month at the top, or only in Settings. She chose fine print under TOTAL.
- **Decision:**
  - **Over the limit:** the bar is the category's ink for the limit's share of what was spent (60 of 63.00 is
    95.2%), then red for the rest. The numbers stay red as before.
  - **The line under the total** is "$412.60 + 3,150,000 LBP", or "3,150,000 LBP" with pounds only.
  - **Under the TOTAL row,** right-aligned in mono 11 `inkSoft`: "1 $ = 89,500 LBP". It shows only when the month
    has pounds in it.
- **Consequences:** Home only. The Subscriptions page's line ("$50.97 + 800,000 LBP · 89,500") still has its rate.

## D072: One way to add what you pay for, and a subscription opens its own page

- **Status:** Accepted, 2026-12-01, after Christina used D065 and D069 together.
  - **Two ways to add:** she added Uber Eats by hand from Scan. It had no way to say it repeats, so it never
    reached Coming up, and the hidden Subscriptions page and the Scan form drifted apart.
  - **Rows did different things:** a Recent receipt opened its receipt, but Netflix in Coming up opened the list
    of all subscriptions.
  - **A double save:** on a bad connection a Save was sent twice and saved twice.
  - **Options for adding:** a Repeats row in the hand form, one form for both, or a link between them. She chose
    the Repeats row.
  - **Options for a tapped subscription:** its own page like a receipt's, or straight to its edit form. She chose
    its own page.
  - **Options for finding them:** a Subscriptions chip on Receipts, leaving them under Coming up, or a row in
    Settings. She chose the chip on Receipts.
- **Decision:**
  - **Repeats:** the hand form gets REPEATS: Just once (the default), Every week, Every month, Every year.
    - Choosing one saves the payment as a receipt and makes the subscription from it, with the next payment one
      period later and a reminder 2 days before, in one step on the backend (POST /subscriptions/paid). It then
      shows in Coming up.
    - Under the row: "Saved as paid on this date, and added to Coming up from the next payment."
    - A repeating payment is dated today or before; otherwise: "Add a payment that repeats on the day you pay it."
    - With no better guess from the shop, the category is Subscriptions.
  - **One Save, one receipt:** the form makes a one-time key when it opens and sends it with every Save. The
    backend keeps it on the receipt (migration 0020), and a Save sent again returns what the first one made.
  - **A subscription's page,** in the receipt page's style:
    - Back and SUBSCRIPTION;
    - one creased slip with "Category · every month" in the category's ink (D070), then the name and amount;
    - NEXT PAYMENT (cobalt when due soon), REMINDER, and A MONTH for a weekly or yearly one;
    - PAYMENTS, newest first: a paid one shows what it cost then and opens its receipt; a skipped one says "Not
      this time";
    - Remove (asks first) and Edit at the bottom.
    - Coming up, the Subscriptions page and the Receipts chip all open it.
  - **The Subscriptions chip** comes right after All on Receipts, when the user has subscriptions. It shows "Your
    subscriptions" (each opening its page, See all to the Subscriptions page), then the month's payments under
    "Paid in November": receipts in the Subscriptions category or from a shop that is one of the subscriptions.
    The Subscriptions category's own chip gives way to it.
- **Consequences:**
  - The Subscriptions page's form stays the way to edit.
  - Rows on the Receipts tab are otherwise unchanged; tiles stay on Home (D070).

## D073: Budgets in the invoice's look, and a budget opens its own page

- **Status:** Accepted, 2026-12-01. Christina found that the Budgets tab did not match Home's invoice (D070,
  D071), and that tapping a budget opened its edit form instead of what was bought in it.
  - **Options for the look:** keep a slip per budget in the invoice's language, or one ruled sheet like Home's
    table. She chose the slips.
  - **Options for a tapped budget:** its own page, or the Receipts tab filtered to the category. She chose its own
    page.
  - **Options for the pencil:** on each slip and on the page, only on the page, or only on the slips. She chose
    both.
  - **The pencil icon:** I draw it in the app's line style (as the account icon, D045), and she can swap in her own.
- **Decision:**
  - **Slips:**
    - the category's ink square before the name;
    - spent / limit;
    - a pencil (a 44 px button, an 18 px line icon) that opens the edit form;
    - the bar in the ink, and over the limit the ink for the limit's share then red (D071).
    - Tapping the slip opens the budget's page.
  - **The budget sheet's bar:** each budget's spending in its ink, as a share of what is budgeted (or of what is
    spent, once more), 2 px apart, the rest empty.
  - **A budget's page,** like a receipt's or a subscription's:
    - Back, BUDGET and the pencil;
    - one creased slip with the category in its ink and the month, the spent amount (mono 34, red when over) "of"
      the limit, its bar, what is left and the pace;
    - then PURCHASES: the month's receipts with spending in the category, newest first. Each shows its part in the
      category (its lines, or the whole receipt when it has none, in its own currency with "≈ $" under pounds) and
      opens its receipt.
    - A double rule and "Total · N receipts" with the spent amount close it.
    - The parts are counted exactly as the budget's spending is (a line with no category follows its receipt; tax,
      discounts and rounding stay out), so they add up to it. GET /budgets/{id}/purchases gives them.
    - With nothing yet: "Nothing in Groceries in November 2026 yet."
- **Consequences:** The pencil joins the line icons as the second one not in the design (with the account icon).

## D074: A receipt can be deleted from its page

- **Status:** Accepted, 2026-12-01. Christina noticed there was no way to delete a receipt (the backend could
  already). The look follows the app's existing pattern for removing something (D065's Remove subscription), so
  no new choice was needed.
- **Decision:**
  - At the end of a receipt's page, under the slip: an outlined "Delete receipt" button.
  - It asks first: "Delete this receipt?" / "It comes off your invoice and budgets. This cannot be undone." with
    Cancel and Delete.
  - Deleting removes the receipt and its photo, then goes back to where it was opened.
  - A subscription payment whose receipt was deleted stays paid on the subscription's page, as "Paid · receipt
    deleted" with no amount, and opens nothing.
- **Consequences:** none.

## D075: A receipt's page switches between its details and its photo, like Review

- **Status:** Accepted, 2026-12-01. Replaces D064's thumbnail on a receipt's page. Christina wanted a saved
  receipt's page to work like Review, where Details / Photo swaps the receipt's values for the photo it was read
  from, instead of a small thumbnail beside the shop that opened the photo full screen.
- **Decision:**
  - A receipt with a photo has the Details / Photo switch above its sheet, the same component as Review's (now
    shared: `DetailsPhotoSwitch`).
  - Photo shows the zoomable photo in the sheet's place, 508 tall, with "Pinch to zoom" where pinching works.
  - Change category, Split items and Delete stay.
  - A receipt with no photo (typed by hand, or a PDF) has no switch.
- **Consequences:**
  - The thumbnail is gone. The shop's name keeps its line (two lines at most) and the total its own line under it
    (D064's A1).
  - The full-screen photo page stays in the app but nothing opens it from a receipt for now.

## D076: The Standard assistant adds something paid with no receipt, confirmed first

- **Status:** Accepted, 2026-12-01. The assistant part of D069, planned with Christina when she asked for adding
  receipts by hand (a Bolt ride, a delivery). It follows the budget and category tools' confirm-first pattern
  (2026-11-25, D068), so the details below are my calls. Beta does not change (its prompt is a training contract).
- **Decision:**
  - **`propose_receipt`** takes the shop, the day paid (today or earlier), the amount and currency, one of the
    user's categories (exact name), "what was it" and whether it repeats. It checks them and saves nothing. The
    answer must show the shop and the amount and ask; an answer that does not is sent back.
  - **`confirm_receipt`** works only in the user's next message, with exactly the values shown, as the hand form
    does (D069): one item, the user's own item name. It uses a one-time key, so confirming twice saves once (D072).
    One that repeats (weekly, monthly, yearly) is saved as a receipt and its subscription together, as the form's
    Repeats does (D072), reminded 2 days before.
  - **An answer saying it added or saved something** without a confirm_receipt that succeeded is sent back. The
    memory and category checks no longer mistake "I've added the receipt" for their own claims.
  - **The Standard prompt** gets one routing line: pick the category from the user's (a ride is Transport), and
    ask when none fits.
- **Consequences:** Prompt standard-2026-12-01.3, tools standard-tools-2026-12-01.3. Receipts added by hand become
  the fourth kind of write the assistant can make (after memories, budgets and categories).

## D077: Yes / No buttons under an answer that asks to confirm

- **Status:** Accepted, 2026-12-01. Christina asked for confirm buttons instead of typing "yes" when the Standard
  assistant asks to confirm (D076, and the budget and category tools). The first build reused the Notifications
  question's full-width buttons; she found them huge and blue, so the look was chosen on the canvas.
- **Decision:**
  - When the last answer asks the user to confirm something, two chips show under it, the size of the suggestion
    chips (look A1, chosen on the canvas over full-width buttons, chips with a cobalt Yes, links on the slip, a
    receipt slip with its answer, and quick replies, then over an outlined black Yes): **Yes, add it** (a receipt),
    **Yes, set it** (a budget), **Yes, create it** (a category) or **Yes** (more than one), filled ink like the
    user's own bubble, then an outlined **No**. No blue.
  - A tap sends "Yes" or "No" as the next question. The assistant still does the confirming, so its checks and the
    one-time saves stay as they are.
  - While the buttons show, the suggestion chips hide.
  - They come back when the conversation is reopened, and go once anything else is asked.
  - The backend says what an answer waits for: `awaiting_confirmation` on the answer and on the conversation (for
    its last answer), worked out from the proposals the answer saved.
- **Consequences:**
  - A tap is a question like any other: it counts toward the daily Standard limit.
  - "Yes" is English, so the reply to it comes in English even in an Arabizi conversation (the reply follows the
    latest message's language).

## D078: Merchant logos from logo.dev, on a paper tile

- **Status:** Accepted, 2026-12-01.
  - **The request:** Christina asked for merchants' logos instead of initials, from logo.dev, for a catalogue of 246
    merchants she made (Fatourati-Merchant-Catalog.pdf); she added Carrefour and Atyab Farooj and took out Barbar after. She checked that logo.dev finds each one by its name, and
    her free plan has 500,000 requests.
  - **Options for the tile:** a paper tile, the logo filling the tile, or round. She chose the paper tile.
  - **Options for unmatched rows on the Receipts tab:** keep an empty space, no space, or initials. She chose the
    empty space, then, after trying it on the phone, no space; then, from a mockup of five looks (empty space, no
    space, a paper letter tile, an ink letter tile, no tiles), B: the paper letter tile (2026-12-01).
  - **Options for a receipt's page:** beside the shop name, or small on the top line. She chose beside the name.
    For a shop without a logo (nothing, a paper letter tile, an ink letter tile) she chose B, the paper letter tile,
    and asked for the same on Home in place of D070's ink letter tiles.
- **Decision:**
  - **The catalogue** is in the backend (`app/domain/merchants`), with the names exactly as she checked them.
  - **Matching** compares a receipt's shop name with the catalogue as words: no case, no accents, no apostrophes,
    "&" as "and", "+" as "plus". The rules:
    - a name of two words or more matches anywhere in the shop name;
    - a one-word name matches only as the first word of the name, or of a part after " - ", "|", "/" or ","
      ("Jnah - Dunkin" finds Dunkin');
    - a one-word name that is an ordinary word or a person's name (Happy, Enab, Babel, Mounir, Loris, Reserved)
      matches only the whole shop name; brand words (Claude, Zoom, Mango...) match as the first word, so "Claude
      Max" finds Claude;
    - "Lebanon" at the end may be left out;
    - the longest match wins.
  - Each receipt and subscription carries its `merchant` (or null).
  - **The app loads the logo** from `img.logo.dev/name/<merchant>` with the publishable key
    (`EXPO_PUBLIC_LOGO_DEV_TOKEN`), as a PNG at twice its size, with `fallback=404`, so an unknown name falls back
    instead of showing a made-up monogram. Only the merchant's name leaves the phone.
  - **The tile:** the logo at 70% of the tile, centred on a clean-paper square with a hairline chip-grey edge and
    the initial tile's corners: 32 px in rows, 40 px beside a name.
  - **Where it shows:**
    - **Look B, everywhere a shop has a tile:** the logo on the paper tile, or, for a shop not in the catalogue or a
      logo that cannot load, the shop's first letter on the same paper tile, 600 weight in the cap-label grey (14 px
      in a 32 px tile, 18 px in a 40 px one). One kind of tile, so the logos are the only colour in it.
    - Home (Recent receipts, Coming up) and the Receipts tab (the roll, search results, the Subscriptions list):
      32 px after the date. This replaces D070's letter tiles in the category ink; the category keeps its ink in
      the row's second line on Home.
    - A receipt's page and a subscription's page: 40 px beside the name.
    - The other lists (a budget's purchases, a subscription's payments) stay without tiles.
- **Consequences:**
  - Without the key, no logo is asked for, and everything looks as before.
  - The free plan's credit link to logo.dev is needed only for a commercial project, on its website or store
    listing.

## D079: The monthly summary email, sent from the assistant

- **Status:** Accepted, 2026-12-01.
  - **The request:** Christina asked for a Standard assistant tool that emails a summary of a month ("email me a
    summary of my spending for this month"), sent with Resend.
  - **Options for the email (a canvas of three):**
    - E1, the invoice: Home's paper, header and budget table.
    - E2, a till slip: one narrow monospace receipt.
    - E3, a letter: a few sentences, then a short table.
    - She chose E1.
  - **Options for sending:**
    - C1: send right away and say so.
    - C2: ask first with the Yes / No chips (D077).
    - She chose C1. It only ever goes to her own address, so there is nothing to undo.
- **Decision:**
  - **The email (E1):**
    - The ف tile and "Fatourati" on the grey.
    - A paper sheet with SUMMARY and the month.
    - "Billed to <first name>", the month's total in dollars, and the change from the month before.
    - Home's fine print (dollars + pounds · rate) and the number of receipts.
    - Then four parts, each shown only when it has something: Budgets (each with its ink, budget, spent, left or
      over, and the bar: ink, then red past the limit, as D071), Everything else (categories without a budget), Where
      you spent most (the top four shops), and Coming up (the next two subscription payments).
    - A line saying she asked for it, and that Fatourati emails only when asked.
  - **Built for email apps:**
    - Tables with inline styles in the phone's own fonts, since web fonts are not loaded.
    - The ف is a letter in a cobalt cell, not an image, so there is nothing to block.
    - A plain-text copy goes with it.
  - **Where it goes:**
    - Only to the address the user signed in with; the tool has no address field.
    - At most 5 a day per user.
    - A month with no confirmed receipts is not sent, and neither is a month that has not started.
- **Consequences:**
  - Without a domain verified on Resend, the sender is Resend's test address, and Resend delivers only to the
    Resend account owner's address. Other users need a verified domain first.
  - The email's figures come from the same services as Home, the Budgets screen and the Subscriptions page.

## D080: Items on a receipt added by hand

- **Status:** Accepted, 2026-12-02.
  - **The request:** Christina asked why a receipt added by hand could not have items. D069 gave it one item, made
    for a Bolt ride; a delivery or a market run without a receipt has several.
  - **Options for the amount and the items:**
    - (a) The amount is typed as now, the items are optional, and a check says when they do not add up.
    - (b) The amount is worked out from the items.
    - She chose (a).
  - **Options for an item:** a name and a price (a), or also a quantity (b). She chose (a).
  - **Options for the rows (canvas "Adding by hand: items with their prices"):**
    - I1: each item as two fields, underlined like the form's other fields.
    - I2: a small ruled table with an empty row.
    - I1 was recommended; she approved the set without naming one, so I1 was built.
  - Review does not get "+ Add an item" (her call).
- **Decision:**
  - **ITEMS (optional)** replaces "What was it? (optional)", after the category.
    - Each item is a name and a price, with PRICE over the prices and × to remove the row.
    - "+ Add an item" adds an empty row and puts the cursor in its name.
    - With no rows: "None for a ride? It is saved as one item named after the shop."
  - **Under the items, the same check as Review (D051):**
    - "✓ Items add up to the amount", or in red "The items add up to $7.00, not the amount. Check the amount."
    - It never stops Save, and the amount stays the receipt's total.
  - **A row:**
    - A row left blank is ignored.
    - Otherwise it needs a name ("Enter the item’s name.") and a positive price the currency allows ("Enter the
      price, like 2.50.", "Use at most two decimals.", "Pounds have no decimals."), shown under the row.
  - **Saving:**
    - Each item is saved as a line with quantity 1. Its name goes through the user's own item names, as D069's one
      item did.
    - With no items, the receipt has one item named after the shop, with the whole amount.
  - **A payment that repeats (D072) has no items:** the section hides, and its payment is named after the
    subscription, as every later payment is.
- **Consequences:**
  - No backend change: POST /receipts/manual already took any number of lines.
  - The assistant's confirm_receipt (D076) still adds one item.

## D081: The category as one row that opens the Category page

- **Status:** Accepted, 2026-12-02.
  - **The problem:** Christina found that the category chips (about ten, plus + New) overwhelmed the add-by-hand
    form and Review, though the app has usually guessed already: the reader's suggestion on a scan, the shop on the
    hand form, Subscriptions for a payment that repeats.
  - **Options for the row:**
    - R1: a field, with the category's ink square, its name and ›.
    - R2: the chosen chip with Change beside it.
    - She chose R1.
  - **Taps:**
    - A right guess still takes none.
    - A wrong guess or none takes two, where the chips took one.
    - If that proves tiring, the fallback is the three most used categories as chips beside the row.
- **Decision:**
  - **The row:**
    - The cap CATEGORY (with "Suggested from the store" on the right while the guess stands).
    - Then the chosen category's ink square (D070), its name and a › chevron, on a 46 px row underlined like a field.
    - With nothing chosen it reads "Choose a category" in cobalt. After a Save that needs one, its line turns 2 px
      red with "Choose a category." under it.
  - **The Category page,** opened by the row, full screen on the clean paper:
    - A back chevron and the cap CATEGORY in cobalt.
    - "What was it for?" (25, 600), then what is being filed ("Zaatar w Zeit · $9.50").
    - Every category as a 54 px row with its ink square and name, ruled between. The chosen one has a cobalt ✓, and
      the guess says "Suggested".
    - A tap chooses it and goes back.
    - "+ New category" (a cobalt link) opens D068's NEW CATEGORY sheet; the category made there is chosen and the page
      closes.
  - **Where:** the add-by-hand form, Review and the subscription form.
  - **Not changed:** the budget form (where choosing the category is the point), a receipt's Change category sheet
    (already a page of its own) and Split items' rows keep their chips.

## D082: Memories the assistant notices, listed in Settings

- **Status:** Accepted, 2026-12-05.
  - **The request:** Christina asked for a memory pipeline in the Standard assistant: Haiku reads each message and
    saves what is worth remembering about the user (an age, a goal, a preference). Until now a memory was saved only
    when the user asked for it (2026-11-23).
  - **Her answers:**
    - No topic is skipped, health included.
    - A Memories list in Settings, with forget on each.
    - A small "Noted" line under the answer.
  - **Labels:** a memory needs none. Everything noticed is one plain note; an alias stays its own kind, because it is
    how a short name is matched to a shop or item. The database keeps whether the user asked for it or Haiku noticed
    it, so the noticed ones can be counted or removed together.
  - **Options for the list (canvas "Memories: what the assistant remembers, in Settings"):**
    - M1: one ruled list, newest first.
    - M2: two groups, "Noticed in your chats" and "You asked it to remember", each memory with its day.
    - She chose M2 without the groups: one list, and each memory keeps its own line.
  - **Options for the Noted line:**
    - N1: inside the answer under a dashed rule, opening Memories.
    - N2: under the answer card, small and grey.
    - N3: like N1, with Forget.
    - She chose N2.
- **Decision:**
  - **Settings:** a second sheet, ASSISTANT, under ACCOUNT, with one row: "Memories", how many, ›. Under it, "What the
    assistant remembers about you, and what it noticed in your chats."
  - **The Memories page,** full screen on the clean paper:
    - A back arrow and the cap MEMORIES in cobalt.
    - "What the assistant remembers" (25, 600), then "It reads these before every answer. Arabizi Beta never sees
      them." in muted 14.
    - Every memory, newest first, on a ruled row of at least 54 px: its text (16), and under it in muted 12.5
      "From a chat · 5 Dec" or "You told it · 1 Dec".
    - × on each forgets it at once, without asking: if it was right, it will be noticed again.
    - "Forget everything" (red link) at the end asks first, like Delete account.
    - With none: "Nothing yet. When you mention something about yourself in a chat, like your age or that you’re
      saving for a car, it’s noted here."
  - **The Noted line (N2):** under the answer card, at its left edge: a cobalt ✓ and "Noted: Saving for a car" in
    muted 12.5, one line per memory. A tap opens the Memories page.
- **Consequences:**
  - Haiku 5.5 reads each Standard question while Sonnet answers, so the Noted line comes with the answer. Its cost
    counts toward the Standard monthly cap.
  - Beta never sees memories, and nothing is noticed in Beta conversations.

## D083: Receipt photos copied to Azure Blob Storage, and opened from there

- **Status:** Accepted, 2026-12-05.
  - **The request:** Christina asked whether receipt photos should live in Azure as blobs, then asked for research on
    keeping scans fast before anything was built.
  - **The test (pass mark fixed first: at most 0.5 s slower):** the same photo read by Gemini 5 times each way.
    - Sent inline, as today: 5.8 s median.
    - Saved to Azure first and read by Gemini from a link: 8.0 s median. Gemini runs in Google's cloud and fetches
      the photo across clouds, so this failed. The readings were identical; Gemini cannot run on Azure.
    - Downloading the photo from Azure on its own: 0.74 s median.
  - **Options:**
    - A (write-behind): the laptop keeps the file and Gemini reads it inline as now; once the reading is over, the
      backend copies the file to Azure and the phone opens photos from Azure links.
    - B (save to Azure first, the textbook claim-check): failed the test above.
    - C: the laptop only, as before.
  - She chose A.
- **Decision:**
  - After every reading, read or refused, the backend copies the file to the private container "receipts" in her
    personal Azure storage account, under the same path as on the laptop. A failed copy is logged and the file stays
    on the laptop; `python -m app.archive_files --copy` copies whatever is missing (also used once for the photos from
    before D083).
  - The phone asks `GET /receipts/{id}/photo-link` and loads the photo straight from Azure through a read-only SAS
    link. Links are cut at 6-hour boundaries and last until the end of the next window (6 to 12 hours), so the same
    photo keeps the same link and the phone's image cache keeps it. No link (not copied yet, a PDF, or the archive
    off): the photo loads from the backend as before.
  - If the laptop copy is gone, the backend reads the Azure copy instead.
  - Deleting a receipt or an account removes both copies; the orphan clean-up looks in both places.
  - The setting `FILE_ARCHIVE` in backend/.env: `azure` turns it on, `off` (the default) keeps everything on the
    laptop. Tests always run with it off and never reach Azure.
- **Consequences:**
  - No change on screen.
  - The account key stays in backend/.env; the phone only ever sees one-photo, read-only links that expire.
  - Migration 0023 adds `receipts.file_archived_at`.
  - The personal Azure trial ends on 2026-12-27, after the demo; to keep the photos past then, move them to a lasting
    account (copy the container, change the connection string).

## D084: The assistant's message field grows with the question

- **Status:** Accepted, 2026-12-05.
  - **The request:** Christina asked to change how typed text shows above the keyboard in the assistant chat. The
    field was one line, so a long question slid sideways out of sight.
  - **Options:**
    - The field grows upward as you type, up to about five lines, then scrolls inside itself (WhatsApp, iMessage).
    - The chat stays pinned above the keyboard, which can be dragged away.
    - Both.
  - She chose the field that grows.
- **Decision:**
  - The message field wraps and grows upward one line at a time (16 px text on 22 px lines) up to five lines, then
    scrolls inside itself. With one line it is 44 px tall, as before.
  - The send button stays at the bottom right of the field as it grows.
  - The return key still sends.
- **Consequences:** a question can no longer hold a line break (return sends). Arabizi Beta gets the same field.

## D085: The assistant's latest messages stay above the keyboard

- **Status:** Accepted, 2026-12-05.
  - **The request:** Christina: the messages on screen hid behind the keyboard when it opened. The conversation got
    shorter but stayed where it was, so the latest question and answer ended up out of view. It should work like
    every chat app: whatever is above the field stays above it when the keyboard opens.
  - **Options (asked with D084):** the chat pinned above the keyboard, which can be dragged away; the field that grows;
    both. She first chose the growing field, then explained this was what she meant: both are kept.
  - **A first attempt failed her test:** React Native's KeyboardAvoidingView with a scroll to the end on every
    resize was laggy and missed most times. The react-native-keyboard-controller docs (guide "Building chat app")
    say KeyboardAvoidingView is poorly suited to chats (dropped frames, double scrolls) and give chat components.
- **Decision:**
  - The conversation is react-native-keyboard-controller's KeyboardChatScrollView and the field sits in a
    KeyboardStickyView: both move with the keyboard frame by frame, by the keyboard's height above the tab bar. The
    messages above the field always lift with it (the library's "always", as in Telegram).
  - The field floats over the end of the conversation, which leaves room for it; as the field grows (D084) the
    conversation makes room for the extra lines.
  - Dragging the conversation down pulls the keyboard away with the finger (iPhone).
- **Consequences:** a new message still scrolls the conversation to its end. Tests use a small stand-in for
  react-native-reanimated (tests/mocks), as its own mock cannot load under Jest here.

## D086: "+ New category" opens in the Category page itself

- **Status:** Accepted, 2026-12-05.
  - **The problem:** Christina, adding a receipt by hand: the screen went dark when she made a new category. The
    Category page (D081) is a full-screen sheet, and its "+ New category" opened the NEW CATEGORY sheet on top of it.
    Making the category closed both at once, which the iPhone cannot do for two stacked sheets: the dimmed backdrop
    stayed.
- **Decision:** on the Category page, "+ New category" shows the NEW CATEGORY form in place of the list, on the same
  page: the cap and Cancel, the Name field, Create category, 30 px under the top as in the sheet. Cancel goes back to
  the list; Create category makes the category, chooses it and closes the page. The "+ New" chip on rows of chips
  (budget form, Change category, Split items) keeps its own sheet: nothing else is open under it.
- **Consequences:** only one sheet is ever open on the add-by-hand form, Review and the subscription form.

## D087: A shop's category is guessed across its branches

- **Status:** Accepted, 2026-12-06.
  - **The gap:** on the add-by-hand form, typing "Spinneys" did not pick up the category of an earlier "Spinneys
    Achrafieh": the guess needed the exact shop name (ignoring case and spaces).
  - **The real names (23 users, 105 confirmed shop names):** only one name was another with words added, "Uber" and
    "Uber eats", a ride and a food order. Others to keep apart or together: "Dunkin" and "Jnah - Dunkin", and five
    "Pharmacie ..." names.
- **Decision:** the guess, in order:
  1. The latest receipt from the exact shop, as before.
  2. Transport for a ride app or taxi, as before, now ahead of the looser match, so "Uber" never takes the category
     of an "Uber Eats" order.
  3. The latest receipt from the shop spelled with words added or left out, as whole words in the same order
     ("Spinneys" and "Spinneys Achrafieh", "Dunkin" and "Jnah - Dunkin"), unless the added words are delivery words.
     "Sp" or "Achrafieh Spinneys" match nothing.
- **Consequences:** replaying all 1,661 confirmed receipts, each guessed from the user's earlier ones, changed no
  guess: nothing that worked before breaks.

## D088: The forecast on Home: the usual day, and the sum written out (Z1)

- **Status:** Accepted, 2026-12-06: the method, the look (Z1) and Coming up under it (C2).
- **Context:** Home shows where the month should end. The method was settled by a test fixed before it ran: on 64
  complete months of 6 users, a forecast on day 7, 14 and 21 against what the month came to. A way replaces this
  month's own pace only if its median error is lower on all three days.

  | Median error | Day 7 | Day 14 | Day 21 |
  |---|---|---|---|
  | This month's own pace | 56.0% | 21.6% | 17.2% |
  | Big purchases (over 3x the usual receipt) left out of the pace | 52.8% | 29.0% | 11.3% |
  | The usual day from the 3 months before | 18.7% | 18.0% | 11.6% |

  With only 1 or 2 earlier months the usual day still won on all three days. The look: after rounds A to Y
  (2026-12-02, none chosen), round Z tried four layouts; Christina chose Z1.
- **Decision:**
  - **Method:** month end = spent so far + the usual day x the days left after today + the subscription payments
    still due this month (unanswered, from today on). The usual day is what the user spent a day over the 3 months
    before this one, from their first receipt for a newer user, without the receipts saved as subscription payments.
    A big one-off purchase needs no rule: it counts once in spent. No forecast in the user's first month.
  - **Look (Z1):** its own section under the invoice, on the invoice's paper and shadow, square, no torn edge. Title
    "Forecast", cap "BY 30 NOV" on the right. Ruled rows, label left (Geist 14) with a mono 11.5 subline, amount
    right (mono 15): "Spent so far / 1-22 Nov", "8 more days / at your usual $15.40 a day", one row per
    subscription still due ("Netflix / due 25 Nov"). A double rule, then "November should end at" (Geist 600 16)
    and "≈ $581" (mono 30). Fine print, right: "Usual day: what you spent a day in Aug-Oct". No "How?": the sum
    is the explanation.
  - **Coming up (C2) and Recent receipts:** each on its own sheet like the forecast's, with the same title (Geist
    600 18) and "See all" on the right, a rule, then the rows as they were (date block, letter tile, name, subline,
    amount), dashed rules between them. Christina did not like the countdown columns (A4a) under Z1. The empty Recent
    receipts box and the invite to a first subscription keep their words; the invite sits on a sheet too.
  - **First month:** the section says "Your first forecast comes on 1 December" and "It needs a month of your
    receipts to learn what you usually spend a day." (draft wording).
- **Consequences:** backend `GET /spending/forecast` (null in a first month), with each subscription payment still
  due by name; its figures add up exactly as shown. Home's sections below the invoice are all sheets now
  (shared/ui SectionSheet). The first-month section shows only when the month already has receipts.

## D089: Launch and sign in in Home's look (L2, S1)

- **Status:** Accepted, 2026-12-06.
- **Context:** Home moved to the logo (D070), the invoice's paper and section sheets (D088), but Launch kept its own
  white screen, darker sheet (`launchPaper`), cobalt and the big فاتورتي, and sign in the old wordmark (Fatourati
  فاتورتي) and slips in capitals. On the design canvas: Launch L0 (now) to L4, sign in S0 (now) to S3. Christina
  chose L2 and S1.
- **Decision:**
  - **Launch (L2):** Home's grey, the logo at 88 px exactly in the middle, "Fatourati" (Geist 600 28) 18 px under
    it, the tagline (mono 13, centred, at most 260 px wide) 18 px under that, and "INVOICE Nº 0001 · USD · LBP" as
    a cap line 10 px above the bottom safe area. No sheet, no فاتورتي. Still static.
  - **Native splash:** the same grey (`#E3E4E6`) with the logo at 88 px in the middle (assets/splash-logo.png), so
    a build shows one screen from tap to ready instead of white, then the launch screen.
  - **Sign in, create account, forgot password (S1):** the layout stays; the wordmark becomes Home's (the 30 px
    logo and "Fatourati", 10 px apart) and the four slips read like Home's rows: the shop's letter tile and name
    (Geist 600 13), the category word in its ink (Geist 500 12; "Over budget" in red), the amount in mono. Spinneys
    (Groceries, $38.40), Zaatar w Zeit (Dining, 450,000 LBP), Bolt (Over budget, $63 / $60) and a Groceries budget
    slip (November, $186.40), at -9, 6, -4 and 11 degrees.
- **Consequences:** فاتورتي no longer appears in the app; the ف of the logo is the Arabic left. `launchPaper`, the
  launch tear (14 x 7) and the launch-only colours are no longer used. The slips' tiles are Home's neutral letter
  tiles, not the ink-tinted ones of the mockup, so they match Home's rows exactly.

## D090: The app stops refusing the fine-tune's answers on word lists (Beta)

- **Status:** Accepted, 2026-12-08 (her decision, after her ft10 chats of 2026-12-07).
  - **What she saw:** 102 messages, 45 wrong answers; the app's own checks stepped in 11 times, turned 3 right answers
    wrong ("hi" became "Sorry, ma 2deret se3dik!", "la kel 3and Pepsi", "cigs" refused) and fixed none.
  - **Every real Beta chat (24 times a check stepped in, ft6 to ft10):** the repeat check never helped (12 times, 2
    right answers broken); the "name the item" answer check helped 2 times and hurt 2; the name check never helped.
  - **The exam (3,950 answers):** the name checks refused 103 of ft10's 3,446 right answers. They judge meaning from
    word lists ("cigs", "sader djej" against "chicken"), which can never list every word people type.
- **Decision:**
  1. A reply the same as an earlier one is shown; it is no longer sent back for a stock line.
  2. An answer no longer has to name every shop, item or category it is about.
  3. A name the user never mentioned, or only some items of a kind word in the question, no longer stops the query:
     it runs, and the answer has to say the name it looked up, so a wrong pick shows and can be corrected. If the
     repair still leaves it out, the answer is shown anyway (never "Here are the results:").
  4. Kept: the safety guard (read-only, the user's own rows), dates, numbers from the result, the woman's and neutral
     forms, the kept period and currency, pharmacies, lists. Each of these fixed real mistakes and broke none.
- **Consequences:** on the exam the app now refuses 0 of ft10's right answers (was 103). Wrong picks of an item are
  shown with their name instead of being retried; they are fixed in training, not with more words in the app.

## D091: The rating row becomes a note after a tap

- **Status:** Accepted, 2026-12-14.
- **Context:** Under Beta's latest data answer, "Was this right?" with ✓ and ✗ stayed after a tap, only the chosen
  button turning ink (D047). After rating, the row still asked a question that was answered.
- **Options considered:**
  - **Keep the row:** the buttons stay, the chosen one in ink. Clear, but it keeps asking.
  - **Replace it with a note:** one small grey line, "Marked as right" or "Marked as wrong", that brings the buttons
    back on a tap.
  - **Hide it completely:** nothing after the tap. Quiet, but a mis-tap cannot be seen or changed.
- **Decision:** Replace it with a note (Christina, 2026-12-14). After a tap the row is one line in the same style as
  "Was this right?" (size 13, `noteText`) under the same dashed line. Tapping the line shows ✓ and ✗ again, with the
  chosen one in ink; tapping the chosen button again removes the rating, as before. The line is a button labelled
  "Marked as right. Change your rating" (or "wrong").
- **Consequences:** only the presentation changes (`AnswerCard`); the rating is stored as before and `useAssistant`'s
  rate logic is untouched. No new colours, sizes or styles.

## D092: Receipts read but not reviewed can be reached again

- **Status:** Accepted, 2026-12-14.
- **Context:** A scanned receipt that was read but not saved (status needs_review) could not be reached once the user
  left the scan flow: the Receipts tab and Home list only confirmed receipts, and tapping a "Receipt read"
  notification opened nothing. Found by Christina in her own use.
- **Options considered:**
  - A "Waiting for review" section or filter chip on the Receipts tab: a new element and a new look.
  - Listing the unreviewed receipts in the roll, tinted: they have no date, total or category yet, so they do not fit
    the rows or the month's total.
  - One line above the list, opening the review (chosen), plus tapping the notification.
- **Decision:**
  - **Receipts tab:** above the list, one tappable line, "1 receipt waiting for review" / "N receipts waiting for
    review", in the cobalt tint with a cobalt chevron (the tint of CHECK THIS on Review and of the renewal question
    on Notifications). It opens the review of the oldest waiting receipt (by created date) at /scan/review. Nothing
    is shown when none wait or while searching. It loads again whenever the tab comes into view, so it updates after
    a review is saved.
  - **Notifications:** tapping "Receipt read" or "Could not read" opens that receipt's review, or its page if it
    was saved meanwhile; a receipt that no longer exists shows the server's sentence in red on the page. The new
    kinds "Price up" (price_rise) and "Check total" (unusual_receipt) open the receipt page. The notification is
    marked read when tapped. Budget and subscription notifications are unchanged.
- **Review opened from outside a scan (Christina, 2026-12-14):** inside a scan, Back and Retake still delete the
  unsaved receipt and return to the camera. Opened from a notification or the waiting line, Review has no photo
  being taken: ← becomes Close, which only closes it and keeps the receipt waiting. Retake's place holds
  "Delete" (cobalt, like Retake), which asks "Delete this receipt? It has not been saved yet. This cannot be
  undone." and deletes it only on Delete. Reading marks the Review it opens as part of the scan (`fresh=1`); any
  other way in keeps the receipt unless she deletes it.
- **Consequences:** Saving goes to Filed as before, and Done returns to the tabs.

## D093: Notifications that matter (price up, unusual total, clearing receipt notifications)

- **Status:** Accepted, 2026-12-14.
  - **The gap:** "Receipt ready" notifications were noise: they stayed in the bell after the receipt was saved, and a
    scan whose "Could not read" she had already watched on screen kept a notification with no way back. Christina
    asked which notifications are worth sending.
  - **Options:**
    - Keep sending and only mark them read when handled: the bell still fills with old receipts.
    - Remove the "ready" and "could not read" notifications once the receipt is handled, and add two that tell her
      something she may not know (a price went up, a total looks wrong).
    - Daily or weekly summaries, nudges after days without a receipt, "set a budget" nudges: rejected, they say
      nothing about a receipt in hand.
    - A delayed "forgotten receipts" reminder: she chose not to build it.
- **Decision:**
  - **Clearing (removed, not just marked read):** when a receipt is confirmed for the first time, or deleted, its
    "ready" and "could not read" notifications are deleted, in the same step. Retake deletes the scan, so it clears
    its "Could not read". The bell then only holds receipts that really wait.
  - **Price up** (`price_rise`), checked on the first confirmation only, never on a later correction. For each line
    with an item name and an amount, the user's most recent earlier confirmed purchase of the same item at the same
    shop (same shop, same item words in any order, as item names are matched everywhere else) is found. Unit prices
    (line total / quantity) are compared in dollars, each receipt at its own saved rate. A rise counts from 10%. One
    notification per receipt, for the biggest rise. Title "Price up", body "Labneh at Spinneys is up 20%: $4.20, was
    $3.50 on 2 Dec." (whole percent, dollars with two decimals, the earlier purchase's day and month).
  - **Unusual total** (`unusual_receipt`), also on the first confirmation only. With at least 3 earlier confirmed
    receipts at the same shop, a total in dollars of at least 3 times their median. Title "Check total", body "$180
    at Zaatar w Zeit, about 6 times your usual there. Check the total?" (whole dollars from $10, cents below; "about N
    times" rounded to a whole number).
  - Both open the receipt (`receipt_id`) and are sent once per receipt. A check that cannot be made (no shop, a
    pound amount with no saved rate, no earlier purchase) sends nothing and never stops a confirmation.
- **Consequences:** two new notification kinds (migration 0025 widens the allowed list); the app must show their
  titles and open the receipt from them. A receipt entered by hand, and a subscription payment saved as a receipt,
  are checked like a scanned one. No summaries, inactivity nudges, "set a budget" nudges or forgotten-receipt
  reminders exist.

## Open (not decided)

From Christina, to discuss later:
- **Printed look for the rest of the app** (the wordmark is settled by D010). Christina asked to see the type itself roughed up like receipt print (specimen option D and three
  strengths: light = ragged edges, medium = + patchy fading, heavy = + dropouts). To decide: which strength, on
  what (wordmark only, big numbers, all Mono text), and how it is built in React Native, which has no filters
  (a roughed copy of the font renamed e.g. "Fatourati Print", Figma artwork, or a grain texture over text).

- **Arabic on the iPhone:** confirm DejaVu's Arabic looks acceptable on the phone (D006).

Proposed earlier, still to discuss:
- Interface language: English screens, Arabizi in the assistant only (proposed).

## D094: A category picked on Review moves every line to it

- **Status:** Accepted, 2026-12-14.
  - **The bug:** a scanned line gets its own category when it is read (category memory, else the reader's guess),
    and a line's own category counts before the receipt's. Review shows only the receipt's category, so Christina
    picked "Akel khara", the Filed screen said "Filed under Akel khara", and the money was counted under Dining and
    Groceries: her Akel khara budget showed 0. 51 of 1,517 confirmed receipts on the dev database had every line in
    another category than the receipt's.
  - **Options:** a category picked on Review moves every line to it; only lines that had the old category move; show
    each line's category on Review (a new design, too late for the demo).
- **Decision:** when the category on Review differs from the one the receipt had when Review opened (a fresh scan has
  none), every line is saved with the picked category. Left untouched, the lines keep theirs. A receipt can still be
  split across categories from its own page after saving. Lines saved with the picked category also teach category
  memory, so the same items are suggested in that category next time.
- **Consequences:** a scan no longer splits itself when its category is changed on Review. The 51 existing receipts
  on the dev database were moved the same way (every line to the receipt's category), with her approval.

## D095: Sign-in and create-account fields are checked as they are left

- **Status:** Accepted, 2026-12-14. Replaces "checked when the button is pressed, not while typing" (D040).
  - **The gap:** a too-short password, a mistyped email or a confirmation that did not match only showed after
    pressing CREATE ACCOUNT or SIGN IN. Christina asked for the checks to show as she types.
  - **Options:** check from the first keystroke (a half-typed email is called wrong before it is finished); check when
    a field is left, then at every keystroke while it shows a message; keep checking on the button only.
- **Decision:** a field is checked when it is left with something typed in it, and from then on at every keystroke, so
  its message goes as soon as it is fixed. A field already flagged by the button is re-checked the same way. An empty
  field is only flagged by the button. Changing the password re-checks a confirmation already typed. Sign in checks
  only the email this way; its password is only checked for being empty, as before. The messages, the error line and
  the password rules under the field are unchanged.
- **Consequences:** password reset keeps checking on its button for now.

## D096: The fallback table is drawn as the ruled table ("merge money")

- **Status:** Accepted, 2026-12-14.
  - **The problem:** when no written answer passes the number check twice, the assistant shows the query's rows as a
    table. It was drawn raw: database column names (`TOTAL_SPENT_USD`), timestamps (`2026-12-01T00:00:00+02:00`),
    long decimals (`138.5485363128491313`), and columns squeezed into the narrow card.
  - **Options (drafted side by side on a canvas):** A, merge money: one amount cell per row, LBP over `≈ $x.xx`, a
    TOTAL row when the rows add up; B, keep every column, only formatted; C, receipt lines, no table.
- **Decision:** A. The table reuses the ruled table of Home's invoice (§4): 1px ink rule on top, cap labels,
  `ruleSoft` dividers, numbers in Geist Mono on the right, LBP with `≈ $x.xx` (mono 11 `inkSoft`) under it, and a
  TOTAL row in USD under the double rule (mono 17/600) only when the figures add up (never prices or averages). Dates
  read as the answers write them ("2026", "December 2026", "7 December 2026"); column names in words ("Month",
  "Total", "Shop"). A card holding a table takes the card's full width (88%, 92% in Beta).
- **Consequences:** only the drawing changes; the saved columns and rows stay exact, so chats saved before are drawn
  the new way too. The layout lives in `features/assistant/ui/resultTable.ts`. A result with many columns still
  gets narrow columns; that has not been designed.

## D097: A Trends page, opened from Home's header

- **Status:** Accepted, 2026-12-14.
  - **The gap:** nothing showed how spending moves over several months, which items got dearer, or how much is paid in
    lira. Christina approved a mockup of a Trends page.
  - **Options for the entry:** a TRENDS row in the invoice (A); an icon button in Home's header (B); the word "Trends"
    in the header (C).
- **Decision:** Christina chose B. A third 44 × 44 button in Home's header, left of the account button, drawn like the
  account and bell (20 px line icon, 1.7 stroke, ink), VoiceOver label "Trends". The icon is not in the design: it was
  drawn in her line style at her request (a rising line with an arrowhead) and added to the line icons. It opens the
  pushed screen `/trends`, with the back arrow and cap title the Settings and Notifications pages use.
  - **Window and money:** the current month and the 5 before it. Only confirmed receipts, by their printed date, like
    budgets and Home. Everything in USD, each receipt at its own saved rate (today's rate for one with none).
  - **Three panels** on the grey, each on a paper sheet and each opening with one plain sentence that states the finding:
    - **Spent per month:** one bar per month with its short name under it; this month in cobalt, the others in ink; a
      dashed line at the average of the complete months that have any spending (this month is partial, so it is left
      out). "December so far: $308.65. Your monthly average is $387.80." With no complete month, no line and only the
      first sentence.
    - **Prices · same item, same shop:** an item (same words in any order, as the "Price up" notification, D093) bought
      at the same shop at least twice in the window; the unit price of the earliest purchase against the latest; rises
      of at least 10% only, biggest percentage first, in a ruled table ITEM · SHOP / WAS / NOW / %. The first 6 rows,
      then a cobalt "See all N" that shows the rest in place (absent with 6 or fewer). "8 items cost more than the first
      time you bought them in this period." (one: "1 item cost more than the first time you bought it in this
      period."). None: "No item got more expensive at the same shop in this period." and no table.
    - **Paid in lira vs dollars:** per month, the share of its USD-equivalent spending that was on receipts in pounds,
      as one split bar (USD in ink, LBP in `inkOther`, #7A7974) with "26% LBP" beside it; a month with no spending shows
      an empty bar and "–". "This month 26% was paid in lira."
  - **Empty:** with no confirmed receipt in the window, only "Trends appear once you have receipts." under the title.
  - No chart library and no new colour: the bars are plain views, and the figures are Geist Mono.
- **Consequences:** `GET /spending/trends` sends the months, the average and the price rises, already sorted; the screen
  only draws them. The price rules (`to_usd`, `unit_prices_usd`, the 10% rule) moved from the notifications code to
  `domain/receipts/prices.py` so the table and the notification cannot disagree. Values the design does not record,
  chosen for this page: bars 28 px wide in a 120 px tall chart, a whole-dollar figure over each bar, the split bars
  8 px tall with 2 px between the parts (the colour bar's), and "Nothing spent yet this month." for a month with no
  spending.
