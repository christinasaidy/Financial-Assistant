"""The full audit's language fixes (reports/full_audit/PROPOSED_CORRECTIONS.md, section B): lines that break a dated
ruling of hers, rewritten sentence by sentence. Her before -> after review: reports/ft11_arabizi_fixes_review.md (reviewed 2026-12-09, all approved).

Applied last in ft11_mix.finish (after the fixes keyed on the final question), to every question of a line: its final
"Question:", the earlier "Question:" lines of its chat and the "- " lines of an answer's earlier questions.
- B1 the user's own gendered word ("def3a / defe3", "sarfe / saref", "mahwouse / mahwous", "m2ademne / m2admin",
  "zbounet / zboun") against the user's gender (2026-11-14 / 16 / 19): keyed by the gender the prompt states.
  "khafif / khafef saref" (cutting down spending: a noun, no gender) is not one.
- B2 "7abe 2a3ref" (I'd like to know) from a man -> 7abeb / habeb 2a3ref, and "habbe aarf" the same (her answers of 2026-12-09).
- B3 adwiye -> edewye / 2edewye (2026-11-22); B4 kam for an amount of money -> aday (2026-11-20, "ahle aday sarafo");
  B5 aal / 3al before a named service -> aa / 3a (2026-11-16); B6 "can you" + an Arabizi verb -> fik (2026-11-28);
  B7 "heated tobacco device" -> iqos (2026-11-16: nobody says it). The question then names the brand, so its SQL
  filters the brand (the app's rule: brand = '<brand>' when the user names a brand), in the target and in the
  chat's earlier reply; B8 rateb -> retib (2026-11-22); B12 broken English.
- B11 glued shop names ("Furn Ibrahim Ibrahim"): the question now names the shop its SQL filters. The cause is fixed
  in shop_names.Swapper (one pass, 2026-12-09), but the swap runs when the base mix (data/mix) is built, so these
  entries stand until that is rebuilt; then they match no line and the build says so.
Every entry must find a line, or the mix is refused.

The assistant's own replies (her answers of 2026-12-09 to the audit's section C, part 2):
- "Ouf! Yala maaley, ntebhe tene mara" -> "Yala maaley, ..." (her 2026-11-25 ruling: "Ouf" is awkward there), in the
  targets and in the chats' earlier replies (REPLY_PREFIXES);
- "Sabah el nour" answering "hi again" -> "Ahlen";
- prices in shops in general, for a kind of thing ("wen el khodra arkhas bi beirut?"): her ask-back of 2026-11-22
  (genders.PRICES) instead of a refusal, in her edited words ("hasab fwatirak", "jebtiyon"); a user with no gender
  gets "hasab el fwatir" (TARGETS, keyed by the final question and the gender).
"""

import re

from research.dataset.ft10_mix import gender_of

# (family, the user's gender or None for any, the sentence, its rewrite)
PAIRS = [
    ('B1', 'man', '2ele aday def3a ekher sene', '2ele aday defe3 ekher sene'),
    ('B1', 'man', '2ele aday def3a el sene el madye', '2ele aday defe3 el sene el madye'),
    ('B1', 'man', 'Addesh soret sarfe hal shaher so far? 🙏', 'Addesh soret saref hal shaher so far? 🙏'),
    ('B1', 'man', 'Hal sene, shu sert sarfe?', 'Hal sene, shu sert saref?'),
    ('B1', 'man', 'aday def3a 3al donut?', 'aday defe3 3al donut?'),
    ('B1', 'man', 'aday sarli def3a 7a2 za3tar la halla2?', 'aday sarli defe3 7a2 za3tar la halla2?'),
    ('B1', 'man', 'adde sert sarfe so far hal shaher?', 'adde sert saref so far hal shaher?'),
    ('B1', 'man', 'ade def3a 3aleh in total', 'ade defe3 3aleh in total'),
    ('B1', 'man', 'ade sarfe aal crepe?', 'ade saref aal crepe?'),
    ('B1', 'man', 'ade sarfe el jem3a el madye?', 'ade saref el jem3a el madye?'),
    ('B1', 'man', 'aktar marra def3a aal espresso aymta kenet?', 'aktar marra defe3 aal espresso aymta kenet?'),
    ('B1', 'man', 'fik tshefle ekher yawmein aday def3a?', 'fik tshefle ekher yawmein aday defe3?'),
    ('B1', 'man', 'hala2 crepe bas aktar mara def3a', 'hala2 crepe bas aktar mara defe3'),
    ('B1', 'man', 'heda shaher shu sert sarfe?', 'heda shaher shu sert saref?'),
    ('B1', 'man', 'kif sert sarfe hal2ad aal dining', 'kif sert saref hal2ad aal dining'),
    ('B1', 'man', 'sert m2ademne 3al 7alib powder, kam mara shtrit hal shaher?', 'sert m2admin 3al 7alib powder, kam mara shtrit hal shaher?'),
    ('B1', 'man', 'sert m2ademne 3al 7alib powder, kam marra shtrit hal shaher?', 'sert m2admin 3al 7alib powder, kam marra shtrit hal shaher?'),
    ('B1', 'man', 'sert mahwouse bi Furn Rizk Allah, kam mara rehet el shaher li mara2?', 'sert mahwous bi Furn Rizk Allah, kam mara rehet el shaher li mara2?'),
    ('B1', 'man', 'sert mahwouse bi Pâtisserie Zein, kam mara rehet lshaher li mara2?', 'sert mahwous bi Pâtisserie Zein, kam mara rehet lshaher li mara2?'),
    ('B1', 'man', 'sert mahwouse bi halib el powder, 3edele kam mara jebt meno heda el shaher', 'sert mahwous bi halib el powder, 3edele kam mara jebt meno heda el shaher'),
    ('B1', 'man', 'sho seret def3a 7a2 mrabba Cortas men nisan la halla2?', 'sho seret defe3 7a2 mrabba Cortas men nisan la halla2?'),
    ('B1', 'man', 'sho soret sarfe?', 'sho soret saref?'),
    ('B1', 'man', 'shu aktar she def3a 3alay bhal fatoura?', 'shu aktar she defe3 3alay bhal fatoura?'),
    ('B1', 'man', 'shu def3a ha2o bl lira el shaher', 'shu defe3 ha2o bl lira el shaher'),
    ('B1', 'man', 'shu sarfe b hibou hal shaher', 'shu saref b hibou hal shaher'),
    ('B1', 'man', 'shu sarfe b petzone el shaher li mara2', 'shu saref b petzone el shaher li mara2'),
    ('B1', 'man', 'shu sarfe b spinneys heda shaher', 'shu saref b spinneys heda shaher'),
    ('B1', 'man', 'shu sarfe bi Cafe Younes el shaher el madi?', 'shu saref bi Cafe Younes el shaher el madi?'),
    ('B1', 'man', 'shu seret sarfe hal jem3a?', 'shu seret saref hal jem3a?'),
    ('B1', 'man', 'shu soret def3a 7a2 ton Dolly hal sene?', 'shu soret defe3 7a2 ton Dolly hal sene?'),
    ('B1', 'man', 'soret zbounet Wooden, kam marra ro7t la 3andon e5er shaher?', 'soret zboun Wooden, kam marra ro7t la 3andon e5er shaher?'),
    ('B1', 'man', 'soret zbounet Wooden, kam marra ro7t la 3andon ekher shaher?', 'soret zboun Wooden, kam marra ro7t la 3andon ekher shaher?'),
    ('B1', 'man', 'srt mahwouse bi Wooden Bakery, kam mara rehet el shaher li mara2? 🤣', 'srt mahwous bi Wooden Bakery, kam mara rehet el shaher li mara2? 🤣'),
    ('B1', 'man', 'srt mahwouse bi halib el powder, 3edele kam mara jebt meno heda el shaher', 'srt mahwous bi halib el powder, 3edele kam mara jebt meno heda el shaher'),
    ('B1', 'man', 'w aday def3a 3aleh?', 'w aday defe3 3aleh?'),
    ('B1', 'man', 'w aday def3a aalaya?', 'w aday defe3 aalaya?'),
    ('B1', 'man', 'w er ktir def3a mbayen', 'w er ktir defe3 mbayen'),
    ('B1', 'man', 'walaw, sarfe ktir hal shaher! 🤣', 'walaw, saref ktir hal shaher! 🤣'),
    ('B1', 'woman', '7esa hale m2admin 3l cake, aday dafa3et aalay heda el shaher?', '7esa hale m2ademne 3l cake, aday dafa3et aalay heda el shaher?'),
    ('B1', 'woman', 'aa shu defe3 aktar shi last week', 'aa shu def3a aktar shi last week'),
    ('B1', 'woman', 'aday defe3 3al crepe haydik el jemaa?', 'aday def3a 3al crepe haydik el jemaa?'),
    ('B1', 'woman', 'aday defe3 aal creme solaire heda el shaher?', 'aday def3a aal creme solaire heda el shaher?'),
    ('B1', 'woman', 'aday saref hal shaher?', 'aday sarfe hal shaher?'),
    ('B1', 'woman', 'aday seret defe3 3al cable charger men nhar el sabet la lyom', 'aday seret def3a 3al cable charger men nhar el sabet la lyom'),
    ('B1', 'woman', 'aday seret defe3 hal shaher?', 'aday seret def3a hal shaher?'),
    ('B1', 'woman', 'adey defe3 3a Toters w aymta?', 'adey def3a 3a Toters w aymta?'),
    ('B1', 'woman', 'adey defe3 khaye hal shaher aal akel', 'adey def3a khaye hal shaher aal akel'),
    ('B1', 'woman', 'ana aday saref aal akel hal shaher?', 'ana aday sarfe aal akel hal shaher?'),
    ('B1', 'woman', 'mn awal hal shaher la hadit hala2, adde sert saref?', 'mn awal hal shaher la hadit hala2, adde sert sarfe?'),
    ('B1', 'woman', 'mn awal hal shaher la hala2, adde sert saref?', 'mn awal hal shaher la hala2, adde sert sarfe?'),
    ('B1', 'woman', 'sert m2admin 3al tabekh, kam mara shtrit zet hal shaher?', 'sert m2ademne 3al tabekh, kam mara shtrit zet hal shaher?'),
    ('B1', 'woman', 'sert mahwous bi Burger House, kam mara rehet hal shaher?', 'sert mahwouse bi Burger House, kam mara rehet hal shaher?'),
    ('B1', 'woman', 'sert mahwous bi Medco, kam mara rehet hal shaher?', 'sert mahwouse bi Medco, kam mara rehet hal shaher?'),
    ('B1', 'woman', 'sert mahwous bi O&C, kam mara rehet el shaher li mara2?', 'sert mahwouse bi O&C, kam mara rehet el shaher li mara2?'),
    ('B1', 'woman', 'sert mahwous bi Shawarma Abou Jamil, kam mara rehet hal shaher?', 'sert mahwouse bi Shawarma Abou Jamil, kam mara rehet hal shaher?'),
    ('B1', 'woman', 'sert mahwous bi Snack Chidiac, kam mara rehet hal shaher?', 'sert mahwouse bi Snack Chidiac, kam mara rehet hal shaher?'),
    ('B1', 'woman', 'sho sert defe3 7a2 shokolata Cadbury men tammouz la halla2?', 'sho sert def3a 7a2 shokolata Cadbury men tammouz la halla2?'),
    ('B1', 'woman', 'sho sert saref 3al aghrad el bet hal sene?', 'sho sert sarfe 3al aghrad el bet hal sene?'),
    ('B1', 'woman', 'shu defe3 khaye hal shaher aal akel', 'shu def3a khaye hal shaher aal akel'),
    ('B1', 'woman', 'shu serit saref men ayloul la halla2?', 'shu serit sarfe men ayloul la halla2?'),
    ('B1', 'woman', 'shu serit saref men eylul la halla2?', 'shu serit sarfe men eylul la halla2?'),
    ('B1', 'woman', 'shu sert defe3 7a2 khass men nisan la halla2?', 'shu sert def3a 7a2 khass men nisan la halla2?'),
    ('B1', 'woman', 'shu soret defe3 7a2 vitamine men ab la halla2?', 'shu soret def3a 7a2 vitamine men ab la halla2?'),
    ('B1', 'woman', 'soret zboun Market Jaber, kam marra ro7t la aandun el shaher el madi?', 'soret zbounet Market Jaber, kam marra ro7t la aandun el shaher el madi?'),
    ('B1', 'woman', 'soret zboun Medco, kam mara ro7t la 3andon heda el shaher?', 'soret zbounet Medco, kam mara ro7t la 3andon heda el shaher?'),
    ('B1', 'woman', 'soret zboun O&C, kam marra ro7t la 3andon lshaher el madi?', 'soret zbounet O&C, kam marra ro7t la 3andon lshaher el madi?'),
    ('B1', 'woman', 'soret zboun Station Barakat, kam marra ro7t la 3andon heda lshaher?', 'soret zbounet Station Barakat, kam marra ro7t la 3andon heda lshaher?'),
    ('B1', 'woman', 'soret zboun Supermarché Hayek, kam marra ro7t la 3andon el shaher el madi?', 'soret zbounet Supermarché Hayek, kam marra ro7t la 3andon el shaher el madi?'),
    ('B1', 'woman', 'soret zboun medco, kam mara ro7t la 3andon heda el shaher?', 'soret zbounet medco, kam mara ro7t la 3andon heda el shaher?'),
    ('B1', 'woman', 'srt mahwous bi Supermarché Najem, kam mara rehet lshaher li mara2?', 'srt mahwouse bi Supermarché Najem, kam mara rehet lshaher li mara2?'),
    ('B1', 'woman', 'srt zboun Station Ghosn, kam marra ro7t la 3andon heda lshaher?', 'srt zbounet Station Ghosn, kam marra ro7t la 3andon heda lshaher?'),
    ('B1+B5', 'woman', 'adesh saref 3al Uber ana heda shaher?', 'adesh sarfe 3a Uber ana heda shaher?'),
    ('B1+B5', 'woman', 'adey saref aal Uber?', 'adey sarfe aa Uber?'),
    ('B5', None, 'aday dafa3et aal Uber bel dollar, bas li dafa3to dollar?', 'aday dafa3et aa Uber bel dollar, bas li dafa3to dollar?'),
    ('B5', None, 'ade sarafet 3al Uber, kel shi bel dollar?', 'ade sarafet 3a Uber, kel shi bel dollar?'),
    ('B5', None, 'adesh sarafet aal Uber heda shaher?', 'adesh sarafet aa Uber heda shaher?'),
    ('B5', None, 'fatourati habibi, ade sarafet aal Uber el shaher el madi?', 'fatourati habibi, ade sarafet aa Uber el shaher el madi?'),
    ('B5', None, 'how much did i pay aal Uber hal shaher', 'how much did i pay aa Uber hal shaher'),
    ('B5', None, 'kif 3am yetghayar masroufe 3al Uber kel shaher b shaher?', 'kif 3am yetghayar masroufe 3a Uber kel shaher b shaher?'),
    ('B5', None, 'kif 3am yetghayar masroufe 3al Uber men shaher la shaher?', 'kif 3am yetghayar masroufe 3a Uber men shaher la shaher?'),
    ('B5', None, 'ok ma ba3ref eza fik tsa3edne bas ana 3am 7ess eno 3am bedfa3 ktir aal Uber he l shaher, aday dafa3et 3alay bel majmou3?', 'ok ma ba3ref eza fik tsa3edne bas ana 3am 7ess eno 3am bedfa3 ktir aa Uber he l shaher, aday dafa3et 3alay bel majmou3?'),
    ('B3', None, 'kam mara shtrit adwiye mn awal el sene?', 'kam mara shtrit edewye mn awal el sene?'),
    ('B3', None, 'Kam mara shtrit adwiye mn awal el sene?', 'Kam mara shtrit 2edewye mn awal el sene?'),
    ('B3', None, 'sho el 7a2 li dafa3et 3al adwiye bi march men 9 l 20', 'sho el 7a2 li dafa3to 3al edewye bi march men 9 l 20'),
    ('B3', None, 'check my total for adwiye from the 9th to the 20th of march', 'check my total for 2edewye from the 9th to the 20th of march'),
    ('B4', None, 'Kam kalafetne el mascara bi teshrin el tene?', 'Aday kalafetne el mascara bi teshrin el tene?'),
    ('B4', None, 'kam sarfo ahle hal sene?', 'ahle aday sarafo hal sene?'),
    ('B6', None, 'can you tetloble a taxi la 3and el beit?', 'fik tetloble taxi la 3and el beit?'),
    ('B6', None, 'can you 7jezle a flight la Paris?', 'fik te7jezle flight la Paris?'),
    ('B7', None, 'Shu average lowest and highest price i paid for heated tobacco device across all receipts', 'Shu average se3er el iqos li shtarayto, w shu arkhas w aghla se3er bi kel fawatire'),
    ('B7', None, 'Shu average, lowest and highest price I paid for heated tobacco device across all receipts?', 'Shu el average lal iqos, w shu arkhas w aghla se3er dafa3to bi kel el fawatir?'),
    ('B7', None, 'Total my spending on heated tobacco device items from February 1 through today.', 'Total my spending on IQOS from February 1 through today.'),
    ('B7', None, 'Kam mara shtarayt heated tobacco device hal shaher?', 'Kam mara shtarayt iqos hal shaher?'),
    ('B7', None, '3ede el marat li jebt fiya heated tobacco device hal chaher 😂', '3ede el marat li jebt fiya iqos hal chaher 😂'),
    ('B7', None, 'What are my average, lowest and highest prices paid for a heated tobacco device?', 'What are my average, lowest and highest prices paid for an IQOS?'),
    ('B7', None, 'How much have I spent on heated tobacco device purchases since the beginning of February?', 'How much have I spent on IQOS since the beginning of February?'),
    ('B7', None, 'Using all my receipts, show the mean heated tobacco device price and the minimum and maximum I paid.', 'Using all my receipts, show the mean IQOS price and the minimum and maximum I paid.'),
    ('B7', None, 'Bel 3ade adesh dafa3et 7a2 el heated tobacco device?', 'Bel 3ade adesh dafa3et 7a2 el iqos?'),
    ('B7', None, "Count this month's receipts containing a heated tobacco device.", "Count this month's receipts containing an IQOS."),
    ('B7', None, 'Aday sarafet 3a heated tobacco device men awal shbat la halla2?', 'Aday sarafet 3a iqos men awal shbat la halla2?'),
    ('B7', None, 'el heated tobacco device 3adatan b 2adesh 3am jibo? w shu arkhas w aghla se3er?', 'el iqos 3adatan b 2adesh 3am jibo? w shu arkhas w aghla se3er?'),
    ('B7', None, 'hal shahr kam fetoura 3ande fiya heated tobacco device?', 'hal shahr kam fetoura 3ande fiya iqos?'),
    ('B7', None, 'How many times did I buy a heated tobacco device this month?', 'How many times did I buy an IQOS this month?'),
    ('B7', None, 'men awal february la halla2, shu majmou3 masroufe 3a heated tobacco device?', 'men awal february la halla2, shu majmou3 masroufe 3a iqos?'),
    ('B7', None, 'Sho dafa3et 3al heated tobacco device men feb la hll2?', 'Sho dafa3et 3a iqos men feb la hll2?'),
    ('B7', None, 'kam receipts include heated tobacco device this month?', 'kam receipts include iqos this month?'),
    ('B7', None, '7seble kel li dafa3to 3al heated tobacco device men shbet la hll2', '7seble kel li dafa3to 3a iqos men shbet la hll2'),
    ('B7', None, 'addeh moyenne se3er el heated tobacco device li shtarayto? w sho arkhas w aghla se3er bi fawatire?', 'addeh moyenne se3er el iqos li shtarayto? w sho arkhas w aghla se3er bi fawatire?'),
    ('B8', None, 'shu el rateb taba3e?', 'shu el retib taba3e?'),
    ('B8', None, 'shu el rateb li nezel ekher mara?', 'shu el retib li nezel ekher mara?'),
    ('B12', None, 'How many bread do I normally get per month?', 'How many packs of bread do I normally get per month?'),
    ('B12', None, 'How many cinema ticket units did I purchase on Monday?', 'How many cinema tickets did I purchase on Monday?'),
    ('B12', None, 'how many cinema ticket did I buy on Monday?', 'how many cinema tickets did I buy on Monday?'),
    ('B12', None, 'How many taxi ride do I normally get per month?', 'How many taxi rides do I normally get per month?'),
    ('B12', None, 'How many terea silver did I buy this year', 'How many terea silver packs did I buy this year'),
    ('B12', None, 'how many terea silver did I buy this year', 'how many terea silver packs did I buy this year'),
    ('B12', None, "How much do I think I'll spend next month", "How much do you think I'll spend next month"),
    ('B12', None, "How much do I think I'll spend next month?", "How much do you think I'll spend next month?"),
    ('B12', None, "how much do I think I'll spend next month", "how much do you think I'll spend next month"),
    ('B12', None, 'On average, how much t-shirt do I buy each month?', 'On average, how many t-shirts do I buy each month?'),
    ('B12', None, 'What did in 2025 cost me in total?', 'What did 2025 cost me in total?'),
    ('B12', None, 'how many fresh juice did i buy on wednesday', 'how many fresh juices did i buy on wednesday'),
    ('B12', None, 'how many vermicelli did i buy across all receipts', 'how many packs of vermicelli did i buy across all receipts'),
    ('B12', None, 'want to save this month which shop took most my money', 'want to save this month which shop took most of my money'),
    ('B11', None, 'kam fetoura 3ande men Furn Ibrahim Ibrahim el shaher li mara2', 'kam fetoura 3ande men Furn Ibrahim el shaher li mara2'),
    ('B11', None, 'hi, 3edele kam fatura 3ande mn Furn Jaber Jaber hal chaher', 'hi, 3edele kam fatura 3ande mn Furn Jaber hal chaher'),
    ('B11', None, 'Shefle 3ed kam fetoura sajalet mn Furn Dib Dib hal shaher', 'Shefle 3ed kam fetoura sajalet mn Furn Dib hal shaher'),
    ('B11', None, "I've gotten hooked on Furn Chahine Chahine. How many times did I go this month?", "I've gotten hooked on Furn Chahine. How many times did I go this month?"),
    ('B11', None, 'sho el ghrad li jebta mn Furn Fayad Fayad hal shaher?', 'sho el ghrad li jebta mn Furn Fayad hal shaher?'),
    ('B11', None, '2arenle as3ar el khebez bi Market Nassif w Furn Najem Najem', '2arenle as3ar el khebez bi Market Nassif w Furn Najem'),
    ('B11', None, 'ekher jem3ten, 7a2 el man2ouche li dafa3to bi Boulangerie Khattar a2al men Boulangerie Khattar Itani aw aktar?', 'ekher jem3ten, 7a2 el man2ouche li dafa3to bi Boulangerie Khattar a2al men Furn Itani aw aktar?'),
    ('B11', None, '2arenle se3er el 7abe lal mana2ish li jebton men Boulangerie Zogheib w Boulangerie Zogheib Nasr ekher jem3ten, aya awfar?', '2arenle se3er el 7abe lal mana2ish li jebton men Boulangerie Zogheib w Furn Nasr ekher jem3ten, aya awfar?'),
    ('B11', None, '3ende 2edmen aa man2oushit Furn Obeid Obeid, kam marra ro7t heda el shaher?', '3ende 2edmen aa man2oushit Furn Obeid, kam marra ro7t heda el shaher?'),
    ('B11', None, 'What did I buy at Furn Fares Fares last month?', 'What did I buy at Furn Fares last month?'),
    ('B11', None, 'aday sarafet 3and Furn Nehme Nehme hal shaher?', 'aday sarafet 3and Furn Nehme hal shaher?'),
    ('B11', None, 'what did I spend at Furn Moussa Moussa so far this month?', 'what did I spend at Furn Moussa so far this month?'),
    ('B11', None, 'count kam fatoura mn Furn Saber Saber this month', 'count kam fatoura mn Furn Saber this month'),
    ('B11', None, 'kam yom rehet fiyon aa Furn Jaber Jaber ekher jeme3tein?', 'kam yom rehet fiyon aa Furn Jaber ekher jeme3tein?'),
    ('B2', 'man', '7abe 2a3ref aday dafa3et bi Zaatar w Zeit heda el shaher?', '7abeb 2a3ref aday dafa3et bi Zaatar w Zeit heda el shaher?'),
    ('B2', 'man', '7abe 2a3ref wayn aam bi tiro el masare, shefle 3a shu dafa3et ekher shaher', 'habeb 2a3ref wayn aam bi tiro el masare, shefle 3a shu dafa3et ekher shaher'),
    ('B2', 'man', 'habbe aarf 3a sho sarafet ekher shaher', 'habeb aarf 3a sho sarafet ekher shaher'),
    ('B2', 'man', 'habbe aarf 3a shu sarafet el shaher el madi', '7abeb aarf 3a shu sarafet el shaher el madi'),
    ('B2', 'man', 'habbe aarf aday kallafne Shawarma Shehadeh hal shaher', 'habeb aarf aday kallafne Shawarma Shehadeh hal shaher'),
    ('B2', 'man', 'habbe aarf aday kallafne Zaatar w Zeit hal shaher', '7abeb aarf aday kallafne Zaatar w Zeit hal shaher'),
    ('B2', 'man', 'habbe aarf aday kallafne zaatar w zeit hal shaher', 'habeb aarf aday kallafne zaatar w zeit hal shaher'),
]  # fmt: skip
FIXES = {(gender, old): (family, new) for family, gender, old, new in PAIRS}
if len(FIXES) != len(PAIRS):
    raise ValueError("a sentence is listed twice")
REPLY_PREFIXES = {"REPLY: Ouf! Yala maaley, ": "REPLY: Yala maaley, "}
_PRICES = "CLARIFY: ma fiye {tell} 3an kel {place}, bas fiye shuf wen {got} arkhas hasab {receipts}. 3an aya {thing}{ask}?"
TARGETS = {  # (final question, gender): (the old target, the new one)
    ("hi again", "man"): ("REPLY: Sabah el nour! bi shu se3dak?", "REPLY: Ahlen! bi shu se3dak?"),
    ("wen el khodra arkhas bi beirut?", "not given"): ("UNSUPPORTED", _PRICES.format(
        tell="2oul", place="beirut", got="kenet", receipts="el fwatir", thing="khodra", ask="")),
    ("wen el skincare arkhas bi beirut?", "woman"): ("UNSUPPORTED", _PRICES.format(
        tell="2elik", place="beirut", got="jebtiyon", receipts="fwatirik", thing="skincare", ask=" badik ta3rfe")),
    ("wen el dawa arkhas bi lebnen?", "man"): ("UNSUPPORTED", _PRICES.format(
        tell="2elak", place="lebnen", got="jebto", receipts="fwatirak", thing="dawa", ask=" badak ta3ref")),
    ("wen fie le2e arkhas tyeb bi Beirut?", "man"): ("UNSUPPORTED", _PRICES.format(
        tell="2elak", place="beirut", got="jebton", receipts="fwatirak", thing="tyeb", ask=" badak ta3ref")),
    ("shu el ma7allet li 3endon best prices 3al baby stuff bi beirut?", "not given"): ("UNSUPPORTED", _PRICES.format(
        tell="2oul", place="beirut", got="kenu", receipts="el fwatir", thing="baby stuff", ask="")),
    # her answer of 2026-12-10: a subscription that isn't there is "ishtirak", not "fatoura"
    ("my beIN Sports subscription emta 7a tekhlas?", "man"): ("CLARIFY: ma la2ayt fatoura bi beIN Sports, 2asdak Spotify?",
                                                             "CLARIFY: ma la2ayt ishtirak bi beIN Sports, 2asdak Spotify?"),
}
# Her rulings of 2026-12-10 on counted receipts: 11 or more take the singular ("17 fatoura"; 3 to 10 stay "fwatir"),
# and the noun the receipts belong to joins it ("62 fatourit mat3am"). Whole answer targets: old -> her approved one.
ANSWERS = {
    "He el shaher ken 3endak 10 fwatir bel lira, m3adal 1,062,300 LBP (ya3ne ta2riban $11.87) w 12 fwatir bel dollar, m3adal $22.66.":
        "He el shaher ken 3endak 10 fwatir bel lira, m3adal 1,062,300 LBP (ya3ne ta2riban $11.87) w 12 fatoura bel dollar, m3adal $22.66.",
    "Dafa3te 870,000 LBP w $264.05, ya3ne ta2riban $273.77 bel majmou3, 3ala 12 fwatir.":
        "Dafa3te 870,000 LBP w $264.05, ya3ne ta2riban $273.77 bel majmou3, 3ala 12 fatoura.",
    "Men awal el sene ken 3endik 41 fwatir bel lira, m3adal 1,485,756 LBP (ya3ne ta2riban $16.60) w 77 fwatir bel dollar, m3adal $17.60.":
        "Men awal el sene ken 3endik 41 fatoura bel lira, m3adal 1,485,756 LBP (ya3ne ta2riban $16.60) w 77 fatoura bel dollar, m3adal $17.60.",
    "3endik 62 fwatir mata3em.": "3endik 62 fatourit mat3am.",
    "El shaher el madi ken 3endik 4 fwatir bel lira, m3adal 2,162,500 LBP (ya3ne ta2riban $24.16) w 18 fwatir bel dollar, m3adal $25.15.":
        "El shaher el madi ken 3endik 4 fwatir bel lira, m3adal 2,162,500 LBP (ya3ne ta2riban $24.16) w 18 fatoura bel dollar, m3adal $25.15.",
    "Ekher shaher ken 3endik 10 fwatir bel lira, m3adal 1,932,300 LBP (ya3ne ta2riban $21.59) w 17 fwatir bel dollar, m3adal $21.80.":
        "Ekher shaher ken 3endik 10 fwatir bel lira, m3adal 1,932,300 LBP (ya3ne ta2riban $21.59) w 17 fatoura bel dollar, m3adal $21.80.",
    "30,728,000 LBP w $837.60 men awal teshreen el awal la lyom, ya3ne ta2riban $1,180.93, 3ala 47 fwatir.":
        "30,728,000 LBP w $837.60 men awal teshreen el awal la lyom, ya3ne ta2riban $1,180.93, 3ala 47 fatoura.",
}  # fmt: skip
ANSWER_KEYS = {("answer", old) for old in ANSWERS}
_EARLIER_ANSWER = "Earlier answer: "  # the app's prompt for "ma fhemet, wade7le" quotes the answer it explains again
_REPLY_LINE = re.compile(r"^(Reply: )(.*)$")


def _reply(text: str) -> str:
    for old, new in REPLY_PREFIXES.items():
        if text.startswith(old):
            return new + text.removeprefix(old)
    return text


def replies_fixed(row: dict) -> tuple[dict, str | None, str | None]:
    """(row, the TARGETS key it used, the family) for the assistant's own replies; the row as it is if none applies."""
    prompt, gold = row["messages"][0]["content"], row["messages"][-1]["content"]
    final = prompt.rsplit("\nQuestion: ", 1)[-1].removesuffix("\nReply:").strip() if prompt.endswith("Reply:") else None
    key = (final, gender_of(row))
    family, used = None, None
    if key in TARGETS and gold == TARGETS[key][0]:
        gold, used, family = TARGETS[key][1], key, "C-target"
    elif (new := _reply(gold)) != gold:
        gold, family = new, "C-reply"
    lines = prompt.split("\n")
    for i, line in enumerate(lines):
        if (m := _REPLY_LINE.match(line)) and (new := _reply(m.group(2))) != m.group(2):
            lines[i], family = m.group(1) + new, family or "C-reply"
    if family is None:
        return row, None, None
    labels = {**row["labels"], "reply_fix": family}
    if used is not None:
        labels["kind"] = gold.split(":", 1)[0].lower()
    return ({"messages": [{**row["messages"][0], "content": "\n".join(lines)}, *row["messages"][1:-1],
                          {**row["messages"][-1], "content": gold}], "labels": labels}, used, family)


ITEM, BRAND = "item_name = 'heated tobacco device'", "brand = 'iqos'"  # B7: the question names the brand
_LINE = re.compile(r"^(Question: |- )(.*)$")


class FixError(ValueError):
    pass


def _lookup(gender: str | None, sentence: str):
    if (gender, sentence) in FIXES:
        return (gender, sentence), *FIXES[gender, sentence]
    if (None, sentence) in FIXES:
        return (None, sentence), *FIXES[None, sentence]
    return None


def _sql(text: str, where: str) -> str:
    if ITEM not in text:
        raise FixError(f"B7: no {ITEM} in {where}: {text[:120]}")
    return text.replace(ITEM, BRAND)


def fixed(rows: list[dict]) -> tuple[list[dict], set, dict]:
    """(rows, the FIXES keys used, lines changed per family)."""
    out, used, counts = [], set(), {}
    for row in rows:
        row, target_key, reply_family = replies_fixed(row)  # first: TARGETS are keyed by the final question as it was
        if target_key is not None:
            used.add(target_key)
        if reply_family is not None:
            counts[reply_family] = counts.get(reply_family, 0) + 1
        prompt, gold = row["messages"][0]["content"], row["messages"][-1]["content"]
        gender = gender_of(row)
        lines = prompt.split("\n")
        families, gold_too = set(), False
        prefix = "ANSWER: " if gold.startswith("ANSWER: ") else ""
        if (old := gold.removeprefix(prefix)) in ANSWERS:
            gold = prefix + ANSWERS[old]
            used.add(("answer", old))
            families.add("D-count")
        for i, line in enumerate(lines):
            if line.startswith(_EARLIER_ANSWER) and (old := line.removeprefix(_EARLIER_ANSWER)) in ANSWERS:
                lines[i] = _EARLIER_ANSWER + ANSWERS[old]  # "ma fhemet, wade7le": the answer it explains again
                used.add(("answer", old))
                families.add("D-count")
                continue
            match = _LINE.match(line)
            found = match and _lookup(gender, match.group(2))
            if not found:
                continue
            key, family, new = found
            lines[i] = match.group(1) + new
            used.add(key)
            families.add(family)
            if family == "B7" and match.group(1) == "Question: ":
                if i + 1 < len(lines) and lines[i + 1].strip() == "Reply:":  # the final question: its target
                    gold_too = True
                elif i + 1 < len(lines) and lines[i + 1].startswith("Reply: "):
                    lines[i + 1] = "Reply: " + _sql(lines[i + 1].removeprefix("Reply: "), "an earlier reply")
        if not families:
            out.append(row)
            continue
        if gold_too:
            gold = _sql(gold, "the target")
        for family in families:
            counts[family] = counts.get(family, 0) + 1
        out.append({"messages": [{**row["messages"][0], "content": "\n".join(lines)}, *row["messages"][1:-1],
                                 {**row["messages"][-1], "content": gold}],
                    "labels": {**row["labels"], "arabizi_fix": sorted(families)}})
    return out, used, counts
