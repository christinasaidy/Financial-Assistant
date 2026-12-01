# Checks test cases and extra test questions: Arabizi lines I am not sure of

Only the lines I am unsure of are listed (all marked ⚠). Name only the wrong ones; silence = approved.
Files: `checks_cases.json` (K..., tests for the four app checks) and `ft5_extra.json` (E... / XC..., new test
questions). Both are tests: none of this goes into training. Every other Arabizi line in them was built from your
approved forms.

## ⚠ checks_cases.json (14)

- ⚠ **K1-011** `adesh dafa3et 3al ba2dounes hal jemaa?`  
  why: 'baadounes' (the 2 typed as a): do people type parsley this way?
- ⚠ **K1-024** `aday sarafet 3al banzine hal shaher?`  
  why: 'banzine' as a typo of benzine: real?
- ⚠ **K1-031** `aday sarafet 3al 7aloumi hal shaher?`  
  why: '7aloumi' for halloumi (7 for h, one l)
- ⚠ **K1-022** `adde defe3 7a2 benzin bi kanoun l awal?`  
  why: 'defe3 7a2 benzin' (paid for fuel) without sert
- ⚠ **K1-010** `kam rabtit ba2dounis jebet el shaher el madi?`  
  why: built from your 'kam rabtit na3na3'
- ⚠ **K1-112** `aday sarafet 3al wled hal shaher?`  
  why: 'el wled' for the kids (a user category Kids)
- ⚠ **K1-106** `aday sarafet 3al eshtiraket hal sene?`  
  why: 'eshtiraket' (subscriptions) from the word list
- ⚠ **K1-108** `aday def3a 3al moteur hal shaher?`  
  why: 'moteur' alone for the generator subscription
- ⚠ **K1-140** `aday sarafet bel furn hal jemaa?`  
  why: 'bel furn' for at the bakery (no name)
- ⚠ **K1-206** `w tnayneton sawa?`  
  why: after two items (burger, then tawouk): 'and both together?'
- ⚠ **K2-233** `aday def3a ajar el beyt hal sene?`  
  why: 'def3a ajar el beyt' (paid the house rent), no 3al
- ⚠ **K3-270 reply** `CLARIFY: ma la2ayt wala fatoura mn saydaliye. ayya ma7al bel zabt?`  
  why: the model's CLARIFY when the user has no pharmacy: 'mn saydaliye' (from any pharmacy)
- ⚠ **K4-305** `w kel shi, msh bas hal shaher?`  
  why: meant as 'and everything, not only this month?' = all time
- ⚠ **K4-309** `w bel majmou3?`  
  why: after an item question: 'and in total (all spending)?'

## ⚠ ft5_extra.json (16)

- ⚠ **E01** `adesh def3a ajar lal/el beyt hal shaher?`  
  why: rent, as K2-233
- ⚠ **E02** `aday kalafne el ajar el sene el madye?`  
  why: 'kalafne el ajar' (the rent cost me)
- ⚠ **E04** `how much did I pay for el ajar this year?`  
  why: mixed: 'el ajar' inside an English sentence
- ⚠ **E05** `shu nesbit el rent mn masroufe hal sene?`  
  why: 'nesbit el ajar mn masroufe' (rent's share of my spending)
- ⚠ **E06** `aday ken ma3ashe hal shaher?`  
  why: 'how much was my salary this month'
- ⚠ **E07** `aday be2e mn el retib ba3d masarif hal shaher?`  
  why: 'how much is left of the salary after this month's spending'
- ⚠ **E09** `how much do I earn bel shaher?`  
  why: mixed: 'bel shaher' = a month
- ⚠ **E10** `shu nesbit masroufe mn el ma3ash el shaher el madi?`  
  why: 'my spending as a share of the salary'
- ⚠ **E13** `tar ma3ashe kello hal shaher, wayn sarafet?`  
  why: 'my whole salary flew this month, where did I spend?' (built from your 'tar el ma3ash')
- ⚠ **E14** `2abadna el ma3ash wa2akhiran! aday sarafet men awal el shaher?`  
  why: 'men awal el shaher' (since the start of the month) with your '2abadna el ma3ash / wa2akhiran'
- ⚠ **E16** `aya mat3am rehet 3alay aktar shi hal shaher?`  
  why: 'which restaurant did I go to most', singular mat3am with 3alay
- ⚠ **E23** `w aday sarafet ekhte 3al akel barra hal shaher?`  
  why: 'sarafet' for SHE spent (my sister). The lead's example was 'w kam sarfet ekhte 3al akel?', but you
  ruled kam is only for counting and 'sarfet' is wrong, so I wrote aday ... sarafet
- ⚠ **E29** `kam mara ra7et emme 3a Bou Khalil hal shaher?`  
  why: 'ra7et' for SHE went (my mom); rehet is I went
- ⚠ **E31** `shu jebo ref2ati mn Wooden Bakery el jem3a li ra7et?`  
  why: 'jebo' for THEY bought (my friends)
- ⚠ **XC01.2** `w aday sarafet ekhte honik?`  
  why: after 'aday def3a 3and Carrefour hal shaher?': 'and how much did my sister spend there?'
- ⚠ **XC02.2** `w adde saraf bayye 3al benzine bi nafs el fatra?`  
  why: 'bi nafs el fatra' (in the same period)
