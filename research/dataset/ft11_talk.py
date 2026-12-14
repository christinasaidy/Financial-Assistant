"""The last repair batch, chunk A (2026-12-08): the chat replies ft10 got wrong in her chats of 7 December
(reports/ft10_her_chats_2026-12-07.md, reports/ft10_repair_audit.md, M1-M3 and T10-T12).

    python -m research.dataset.ft11_talk --prepare   # every turn of every chat through the app (seed, run, remove)
    python -m research.dataset.ft11_talk --review    # -> reports/ft11_talk_review_v2.md (her review)
    python -m research.dataset.ft11_talk --replay    # her reviewed chats -> data/ft11/talk_{train,validation}.jsonl

It is ft6_talk's pipeline (drafts, the app's checks, the three forms of each reply) with its own drafts and the new
replies below. What the training lacked, counted on mix10_plain:
- a birthday: 1 line, a refusal ("3id milede lyom" got "3a rase!", "lyom sert 23" got "Ouf, ajedik!");
- annoyance after an answer ("lek", "uff"): 4 lines; ft10 apologised as if insulted;
- "bhebak" with one b: ft10 answered "Sorry, ma 2deret se3dik!" (19 love lines, none spelled her way);
- bored in her words ("zhe2t", "ana ktir zeh2ane"): 9 lines;
- "wow" after a list of lines (not after a total): 0 lines; ft10 offered to show the lines it had just shown;
- a second "hi" in a chat: 0 lines; ft10's second greeting became an apology.
Replies from her approved tables are reused (genders.SMALLTALK / TALK, ft6_talk's); new ones are marked new (⚠ in the
review). Each reply text is used at most twice in the batch.
"""

import argparse
import json

from research.dataset import build
from research.dataset import ft6_talk as t
from research.dataset import ft10_chats  # registers ft10's draft builders for the SQL turns

RAW_DIR = build.RAW_DIR / "ft11" / "talk"
DRAFTS = RAW_DIR / "drafts.txt"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
UNREVIEWED: tuple[str, ...] = ()  # every chat here is in her reviewed files (ft11_talk_review_v2, ft11_new_phrasings_talk)
REVIEW_FILE = t.REVIEW_FILE.parent / "ft11_talk_review_v2.md"

t.PARTS = (*t.PARTS, "repair")
# her decision of 2026-12-05 (again 2026-12-06): only a copy of a tweet stays out of training, as ft10_chats does for
# the query chats; ft6_talk's own check still kept out every test sentence
t.test_copies = ft10_chats.test_copies

NEW = {
    # a birthday: hers, "yen3ad 3alayk / 3alayki" (2026-12-08); the neutral forms hold no "you"
    "bday-1": t._new("Yen3ad 3alayk! Kel sene w enta selem.", "Yen3ad 3alayki! Kel sene w ente selme.",
                     "Yen3ad bel kheir! Happy birthday."),
    "bday-2": t._new("Happy birthday! Yen3ad 3alayk.", "Happy birthday! Yen3ad 3alayki.",
                     "Happy birthday! Kel sene w el kel bi kheir."),
    "bday-3": t._new("Mabrouk! Yen3ad 3alayk, w nshalla sene 7elwe.", "Mabrouk! Yen3ad 3alayki, w nshalla sene 7elwe.",
                     "Mabrouk! Nshalla sene 7elwe."),
    "bday-4": t._new("Kel sene w enta selem! Nshalla nharak 7elo.", "Kel sene w ente selme! Nshalla nharik 7elo.",
                     "Happy birthday! Nshalla nhar 7elo."),
    "bday-5": t._new("Yen3ad 3alayk bel sa7a w el farah!", "Yen3ad 3alayki bel sa7a w el farah!",
                     "Happy birthday! Bel sa7a w el farah."),
    "bday-6": t._new("Mn halla2: yen3ad 3alayk!", "Mn halla2: yen3ad 3alayki!", "Mn halla2: happy birthday!"),
    "en:bday-1": t._en("Happy birthday! Hope it's a great day."),
    "en:bday-2": t._en("Happy birthday! Have a great one."),
    "en:bday-3": t._en("Happy birthday! Enjoy your day."),
    # annoyance after an answer: not an apology for an insult; the answer may be wrong, so ask what was wanted
    "annoy-1": t._new("Eza fi shi ghalat bel jaweb, 2elle w bshufo mn jdid.",
                      "Eza fi shi ghalat bel jaweb, 2elile w bshufo mn jdid.",
                      "Eza fi shi ghalat bel jaweb, fiye shufo mn jdid."),
    "annoy-2": t._new("Ma ken el jaweb mnih? 2ele shu baddak tshuf.", "Ma ken el jaweb mnih? 2elile shu baddik tshoufe.",
                      "Ma ken el jaweb mnih? Fiye shuf shi tene."),
    "annoy-3": t._new("Sorry! Eza el jaweb ghalat, 2elle shu ken lezem ykun.",
                      "Sorry! Eza el jaweb ghalat, 2elile shu ken lezem ykun.",
                      "Sorry! Eza fi shi ghalat, fiye shufo mn jdid."),
    "en:annoy-1": t._en("Something off with that answer? Tell me what you wanted and I'll look again."),
    "en:annoy-2": t._en("Sorry about that! What were you looking for?"),
    # bored, in her words
    "bored-3": t._new("Hahaha, ta3a la netsala bl fwatir, bas eza baddak nshuf adesh sarafet hal shaher, ana hon!",
                      "Hahaha, ta3e la netsala bl fwatir, bas eza baddik nshuf adesh sarafte hal shaher, ana hon!",
                      "Hahaha, het ta netsala bl fwatir! W eza fi shi bado yetshaf, ana hon.", offer=True),
    "en:bored-1": t._en("Haha, I'm only good with receipts, but I can show you this month's spending if you like!",
                        offer=True),
    # love, "bhebak" with one b
    "love-4": t._new("Hahaha, w ana kamen! Eza baddak shi bel fawatir, ana hon.",
                     "Hahaha, w ana kamen! Eza baddik shi bel fawatir, ana hon.",
                     "Hahaha, merci! Eza fi shi bel fawatir, ana hon."),
    "en:love-1": t._en("Haha, love you too! Anything I can check in your receipts?"),
    # "wow" after the lines were already shown: no offer to show them again (her approved lines, not new)
    "F25": t._f(25), "F26": t._f(26), "I:pricey": t._i("pricey"), "I:react-happy": t._i("react-happy"),
    "en:shown-1": t._en("Yep, that's what the receipts say!"),
    # a purchase told, not asked (her own "I spent yesterday 200,000 on toters"): no query; where to add it
    "told-1": t._new("Meshe! Eza baddak tzida, fi safhet el Scan.", "Meshe! Eza baddik tzidiha, fi safhet el Scan.",
                     "Meshe! Lal fwatir el jdide, fi safhet el Scan."),
    "told-2": t._new("Tayeb! Zid el fatoura mn safhet el Scan, w ba3den fiye 2elak adesh sarafet.",
                     "Tayeb! Zide el fatoura mn safhet el Scan, w ba3den fiye 2elik adesh sarafte.",
                     "Tayeb! Lal fwatir el jdide, fi safhet el Scan."),
    "en:told-1": t._en("Got it! To add it, use the Scan screen."),
    "I:vent": t._i("vent"), "I:life-tired": t._i("life-tired"),
    # section B of her edits (2026-12-08), drafts: the day isn't nice after the wish; someone else's birthday (the
    # wish is for them, the same to every user); what is bothering her, told: sorry, and no offer of the receipts;
    # who it is ("ana qwen", her answer)
    "bday-not": t._new("Ma3lesh! Nshalla be2it nharak bi koun a7la.", "Ma3lesh! Nshalla be2it nharik bi koun a7la.",
                       "Ma3lesh! Nshalla be2it el nhar b koun a7la."),
    "bday-her": t._new("Yen3ad 3alaya! Kel sene w hiye selme."),
    "bday-him": t._new("Yen3ad 3ale! Kel sene w huwe selem."),
    "vent-sorry": t._new("Yi, sorry to hear that."),
    "vent-sorry-2": t._new("Yi, sorry to hear that. Nshalla btetzabat."),
    "vent-sorry-3": t._new("Yi, sorry to hear that. Nshalla byemshe el hal."),
    "en:vent-sorry": t._en("Sorry to hear that."),
    "who-qwen": t._new("La2, ana Qwen! Fiye se3dak bel fwatir?", "La2, ana Qwen! Fiye se3dik bel fwatir?",
                       "La2, ana Qwen! Shu fiye a3mel bel fwatir?"),
    "who-qwen-yes": t._new("Eh, ana Qwen! Fiye se3dak bel fwatir?", "Eh, ana Qwen! Fiye se3dik bel fwatir?",
                           "Eh, ana Qwen! Shu fiye a3mel bel fwatir?"),
    # her edits of approved ft6 replies (2026-12-08), for the lines drawn from now on; the ft6 lines already built get
    # the same words from ft10_mix.REPLY_FIXES
    "habibi-2": t._new("Hahaha merci, enta ktir haboub!", "Hahaha merci, ente ktir haboube!", "Hahaha merci 3al kalem el 7elo!"),
    "habibi-3": t._new("Hahaha, ya ahla w sahla! Fiye se3dak b shi?", "Hahaha, ya ahla w sahla! Fiye se3dik b shi?",
                       "Hahaha, ya ahla w sahla! Fiye se3id b shi?", offer=True),
    "bored-1": t._new("Hahaha, badak nshuf el fwatir sawa?", "Hahaha, badik nshuf el fwatir sawa?",
                      "Hahaha, fi shi bado yenshef bel fwatir?", offer=True),
    "vent-her": t.Reply(t.Forms("REPLY: Yi, shu ze3jak?", "REPLY: Yi, shu sayer?", "REPLY: Yi, shu sayer?"), "ar",
                        "her edit of I:vent (2026-12-08: to a woman too, 'shu sayer?')"),
    # a second "hi" mid-chat: "ana hon" (her edit of r-hi01, 2026-12-08); "eh hon" (F6) stays the answer to "enta hon?"
    "hi-again": t._new("Ahlen! ana hon, fiye se3dak?", "Ahlen! ana hon, fiye se3dik?", "Ahlen! ana hon, shu fiye a3mel?",
                       offer=True),
    # what it likes doing
    "likes-1": t._new("Bheb 3ed el fwatir w shuf wen ra7it el masari! Shu badak ta3ref?",
                      "Bheb 3ed el fwatir w shuf wen ra7it el masari! Shu badik ta3rfe?",
                      "Bheb 3ed el fwatir w shuf wen ra7it el masari!"),
    "likes-2": t._new("Bheb 3ed el fwatir! Shu baddak ta3ref?", "Bheb 3ed el fwatir! Shu baddik ta3rfe?",
                      "Bheb 3ed el fwatir!"),
    # "uff" after an answer is often "that's a lot", not disappointment (her note, 2026-12-08)
    "uff-1": t._new("Hek tole3 bel fawatir! Fiye se3dak b shi tene?", "Hek tole3 bel fawatir! Fiye se3dik b shi tene?",
                    "Hek tole3 bel fawatir! Fiye se3id b shi tene?"),
    # "hal2ad?!" after a list: her reply for it (2026-12-08); I:pricey stays for the other pricey lines
    "I:hal2ad": t._new("Eh hal2ad, Ktir fi ghala!", "Eh hal2ad, Ktir fi ghala!", "Eh hal2ad, Ktir fi ghala!"),
    # a bare shock (her review of 2026-12-09, reports/ft11_shock_drafts.md): after a total, her offers; after the
    # details, her confirmations in the user's form (the forms of the other gender are their counterparts, mine)
    "shock-nshuf": t._new("Badak nshuf el tafasil sawa?", "Badik nshuf el tafasil sawa?", "Fina nshuf el tafasil sawa.",
                          offer=True),
    "shock-fie": t._new("Fie farjik kif tole3 hal2ad?", "Fie farjike kif tole3 hal2ad?", "Fina nshuf el tafasil sawa.",
                        offer=True),
    "shock-be2dar": t._new("Be2dar farjik kif tole3 hal2ad?", "Be2dar farjike kif tole3 hal2ad?",
                           "Fina nshuf el tafasil sawa.", offer=True),
    "en:shock-offer": t._en("Want me to show you where it went?", offer=True),
    "shown-paid": t._new("Eh hal2ad dafa3et!", "Eh hal2ad dafa3ti!", "Eh hal2ad, ktir fi ghala!"),
    "shown-spent": t._new("Eh hal2ad sarafet!", "Eh hal2ad sarafti!", "Eh hal2ad, ktir fi ghala!"),
    "shown-masrouf": t._new("Eh hal2ad tale3 masroufak!", "Eh hal2ad tale3 masroufik!", "Eh hal2ad, ktir fi ghala!"),
    "shown-maaley": t._new("Eh bas ma3ley! Btsir ma3 a7la el 3alam!", "Eh bas ma3ley! Btsir ma3 a7la el 3alam!",
                           "Eh hal2ad bas ma3ley! Btsir ma3 a7la el 3alam!"),
    "shown-saref": t._new("Yes hal2ad saref!", "Yes hal2ad sarfe!", "Yes hal2ad!"),
}
t.REPLIES.update(NEW)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--review", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    chats = t.read_drafts(DRAFTS)
    if args.replay:
        # reviewed.json from the drafts as her edits left them; t.replay refuses a chat changed after --prepare
        reviewed = {chat.id: [turn.question for turn in chat.turns] for chat in chats if chat.id not in UNREVIEWED}
        REVIEWED.write_text(json.dumps(reviewed, ensure_ascii=False, indent=1), encoding="utf-8")
        print(len(reviewed), "reviewed chats", t.replay(REVIEWED, JOBS_FILE, build.DATA_DIR / "ft11"))
        return 0
    if args.prepare:
        jobs = t.prepare(chats, JOBS_FILE)
        failed = [job for job in jobs if not job["passed"]]
        print(len(jobs), "chats;", len(failed), "not passed")
        for job in failed:
            for n, entry in enumerate(job["turns"], 1):
                if not entry["outcome"]["passed"]:
                    print(" ", job["id"], f"turn {n}", entry["question"], "->", entry["outcome"])
    else:
        t.review(chats, REVIEW_FILE)
        _retitle(REVIEW_FILE, chats)
        print("written", REVIEW_FILE)
    return 0


def _retitle(path, chats) -> None:
    """ft6_talk's review file, for this batch: its title, her ft6-approved replies shown as approved, not new, and
    every chat as it reads (ft6_talk lists only its own parts)."""
    text = path.read_text(encoding="utf-8").split("\n## Chains: 2-4", 1)[0].replace(
        "# Fine-tune 6: small talk, for your review",
        "# The last repair batch, chunk A: chat replies (birthday, annoyance, bored, bhebak, wow after a list, a second "
        "hi)")
    lines = []
    for line in text.splitlines():
        key = line.split("`")[1] if line.startswith("- `") and line.count("`") >= 2 else None
        if key is not None and key not in NEW and "⚠" in line:
            line = line.replace(" ⚠", " (approved in ft6, here for context)", 1)
        lines.append(line)
    lines += ["", "## 5. Every chat as it reads (bold: the line being taught)", ""]
    for chat in chats:
        said = [f"{turn.question} → {t.describe(turn, chat)}" for turn in chat.earlier]
        said.append(f"**{chat.final.question}** → {t.describe(chat.final, chat)}")
        lines.append(f"- `{chat.id}` ({chat.gender.value}, {chat.language}) " + "  /  ".join(said))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
