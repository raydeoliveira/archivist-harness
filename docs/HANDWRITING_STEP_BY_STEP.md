# Reading old handwriting, step by step

This page is for anyone who reads an old church book or a printed clan genealogy: a cousin, a volunteer, or an AI model. Follow the steps in order. Each step tells you when to stop.

Three words used here:

- An **act** is one entry in the book: one baptism, one wedding, one burial.
- A **leaf** has two sides. Books number the leaves (`f. 86v` is the back of leaf 86). Websites number the **images**. The two numbers are different.
- A **crop** is a piece cut out of the picture so that you can enlarge it.

## Why so careful?

We checked 77 pages that our own family tree cited. Of 772 facts that could be tested, 198 were wrong. That is about one in four.

Three careful readers then read the main date on those pages. They gave 191 dates, and 55 had a wrong day, month or year. The readers had marked only 12 of the 55 as doubtful. So a reading that feels certain can still be wrong.

What most often settled a dispute was not a better look at the word. It was the acts around it, or another act about the same family.

## The 15 steps

1. **Look it up.** Has somebody read this page before? Search your notes by image number, leaf number and file hash (a fingerprint of the picture file). *Stop if the page is marked as closed.* Report the reading that is on record.
2. **Open the full page at reading size.** Write down the book, the image number, the leaf and the side, as you see them on the page. *Stop if this isn't the page that was cited.* Open the images next to it. If you save a picture, name it by book and image, such as `CNT14_3_7_m0012.jpg`. Then `archivist held` finds it again.
3. **List every act on the page:** its order, the name in the margin, the kind of act, the date. *Stop if the act you want isn't there.* Write "not on this image". Don't describe another act in its place. [The list of the book](#the-list-of-a-book) is the place for all of them.
4. **Write the time frame.** Note the first and last year of the book. Then find a dated act at least three leaves before yours and one at least three leaves after. *Stop if you can't find both.* Mark your date "not checked against its neighbors".
5. **Make the crop.** Take the whole act, from the last line of the act above to the first line of the act below, with both margins. Use a plain gray picture at about three times the size. *Stop if a line or an edge is cut off.* Make the crop larger.
6. **Copy the text line by line.** Keep the line ends, the short forms, the crossed-out words and the word *digo* ("I mean"). Put unsure letters in [brackets]. *Stop at every word you can't point to.* Write [unreadable]. Never fill it in from memory.
7. **Read the margin and the signatures by themselves.** *Stop if they differ from the text.* Write down both and don't choose.
8. **Read the date.** Copy the words. Look them up in the tables below and write the look-alike beside them. Compare both with step 4. If the act says "same day", go to the act before it. *Stop if neither fits between the neighbors.* Read the neighbors' dates again. If that doesn't help, leave the date open.
9. **Write out the short forms** on a separate line, the way this priest writes them elsewhere. *Stop if you have no second example.* Give two possible meanings.
10. **Test every surname and title** against the list of ordinary words below. *Stop if an ordinary word fits the letters.* Take the ordinary word and note the surname as the second choice.
11. **For each doubtful word, find a sure example of every candidate** in the same hand. *Stop if one candidate has no sure example.* Leave the word open and list the candidates.
12. **Check what the act leaves out:** child, parents, grandparents, bride, witnesses, will, sacraments, place of burial. *Stop before you fill an empty field.* Write "not in the act".
13. **Do the sums.** Entry numbers, ages, weekday, church season, birth before baptism. *Stop if something doesn't fit.* Read that one word once more. If it still doesn't fit, report both facts. A weekday can decide: in one act of 1662 only the end of the month was clear, *-bro*, but the act said "26, a Sunday". Of September, October, November and December only the 26th of November was one. In five of our wedding books 4 in 100 weddings were in Lent, and 13 in 100 in the ten days before it. That helps to choose between two readings. It doesn't make a clear date wrong.
14. **Only now open the family tree and older readings.** Write "agrees", "differs" or "can't compare". *Stop if you want to change your text at this point.* Don't. Write down the difference.
15. **Record it and leave.** Enter the reading, all candidates, and what could decide the open points. If it matters, ask one other reader, who gets only the crop and the request "Write down everything you see." *Stop here.* If the answer is the same, write "agreed, not settled". If it is different, write "open".

### The form

```text
IMAGE        book / image no. / leaf and side / act no. on the page
SEEN BEFORE  nothing | tree | catalog | earlier reading
TIME FRAME   book from-to | act 3+ leaves before | act above | act below | act 3+ leaves after
TEXT         line by line, | at each line end, [unsure], [unreadable], digo and struck words kept
MARGIN       ...             SIGNATURES  ...
EVENT        baptism | burial | marriage | other       DATE OF EVENT  ... (look-alike: ...)
BIRTH/DEATH  stated | worked out from ... | not stated
NAMES        as written -> written out (reason)
NOT IN ACT   ...
DOUBTFUL     word | candidates | a sure example of each candidate, and why it is sure
CHECKS       entry numbers | ages | weekday and season | birth before baptism
TREE         agrees | differs in ... | can't compare
STATUS       open | agreed, not settled | settled by (other act / page order / sharper image): reference
WOULD DECIDE ...
```

### The list of a book

`archivist acts new CODE` makes the empty list of a book, a table with tabs between its columns. Each act gets one line, written while the page is open. The first lines of the file explain the columns. Two filled lines, shown here with `|` instead of tabs:

```text
picture | side | act | date | kind | person | partner | father | mother | partner_father | partner_mother | place | sure | reader | remark
12 | left | 1 | 3 MAY 1701 | baptism | Zita | | Bras Melro | Roza Papoila | | | Vila Nova | yes | ana | godmother Ines Cotovia
12 | left | 2 | 9 MAY 1701 | wedding | Thome Lagarto | Ines Cotovia | Rui Lagarto | Eva Melro | Bras Cotovia | [..] | Vila Nova / Moinho | yes | ana | widower of Maria Pisco
```

These cases came up again and again when we listed whole books:

| On the page | In the list |
|---|---|
| Groom and bride come from two villages | both in `place`, his first: `Vila Nova / Moinho` |
| A widower or a widow marries | the parents stay empty if the page names none. `remark`: `widower of NAME` or `widow of NAME` |
| A figure of the date is only a guess | `date`: what is sure, `MAY 1701`. `remark`: the guess |
| The act began on the page before | it belongs to that page. If nobody has listed that page, write it here as act `0` |
| Twins in one act | two lines with the same act number |
| A child or a mother is mentioned without a name | `[..]`, and in `remark` "no name given" |
| A trade or a farm behind the name | behind a comma: `Rui Melro, miller`. The comparison leaves it out |
| Dead parents, witnesses, a dispensation | `remark`. It helps a reader. The program compares only a dead husband or wife |
| A cover, an empty page, or one that you may not open | one line with the picture, the kind `no acts` or `closed`, and your name |

Then `archivist acts check CODE` names the lines that a search would miss. `archivist acts match --gedcom TREE` compares the list with a family tree. We tried it on 3,870 acts of real books and a large tree, and compared samples of the answers with the tree and the list by hand:

- **Probable:** 77 of 80 were right, and 3 could not be decided. Still open the page first, because the list itself can be misread.
- **Possible:** 37 of 55 were right, 4 were wrong, and 14 could not be decided. Look for one more fact, such as the village.
- **Nobody found** is no proof. For a test we took the wedding dates of 312 couples out of the tree. Then 19 of them were not found and 8 were taken for another couple, mostly couples with two very common names and no other fact. So search the tree by hand before you add somebody.
- A burial that names only the dead person is rarely matched.
- If the tree has a couple twice, the answer says so. Look at that first.
- If the tree has the same man with another wife on the very day of the act, the answer asks: did a namesake marry on that day, or is a name in the tree wrong? Compare the parents and the village.
- **Dates that name no source** and stand on the very day of an act have a list of their own. In our tree there were 60 of them for these books. Open the page, and cite it when it is their act. The list names only those whom the act is about. A birth can be earlier than the baptism, and a death earlier than the burial.

## Words that look alike

Every row comes from a real mistake or a real dispute in our files. "What helped" tells you where to look. It isn't proof. Proof is the order of the acts, or another act.

### Number words and months (Portuguese, about 1600 to 1890)

| Word | Also written | Mixed up with | What helped |
|---|---|---|---|
| *sessenta* 60 | *sesenta, secenta* | *setenta* 70 | 60 has a tall *s* in the middle without a cross-bar. 70 has a *t* with a cross-bar. |
| *cincoenta* 50 | *sincoenta* | *oitenta* 80 | order of the acts |
| *annos* (years) after the decade | | *e um* (and one) | "sixty years" is not "sixty-one" |
| *dois* 2 | *dous, doys, doiz* | *dez* 10 | the middle of the word; the long tail at the end is the same in both |
| *doze* 12 | *deze, dore* | *dous* 2, *dezoito* 18 | count the letters: *dous* has four |
| *seis* 6 | *seys, sey, sij* | *sete* 7, *tres* 3, *dois* 2 | a *t* with a cross-bar means *sete* |
| *tres* 3 | *trez* | *sinco* 5, *treze* 13 | *treze* has a second syllable |
| *dezaseis* 16 | *desaseis* | *seis* 6 | look to the left of *seis* for *desa-* |
| *vinte e …* 20 + | *uinte, binte* | 22/27, 24/27, 25/26, 28/29 | read the last part as a word of its own |
| *seiscentos, setecentos, oitocentos* | *ses sentos* | one another | the years that the book covers |
| `7bro` September | *setebro* | December | 7, 8, 9 and X stand for the Latin numbers |
| `8bro` October, `9bro` November, `X.bro` December | *oitobro, actubro* | one another | the figures in the days by the same hand |
| *Abril* | | *Junho, Maio* | order of the acts |
| *Maio* | | *Março, Abril* | order of the acts |
| *d'outubro* October | | *de agosto* August | order of the acts, ages |
| *Janeiro, Fevereiro, Junho, Julho* | `Jan.ro`, `Fevr.o` | one another | order of the acts |

### Figures

| True | Was read as | Why |
|---|---|---|
| 1695 | 1693 | a 5 with a flat top looks like 3 |
| 1665 | 1668, 1661 | 5 looks like 8 or 1 |
| 1668 | 1660, 1665 | an 8 with a flat top looks like 0 or 5 |
| 1664 | 1654 | 6 looks like 5 |
| 1691 | 1671 | 9 looks like 7 |
| 1688 | 1676 | 8 looks like 7 or 6 |
| 1709 | 1749 | 0 looks like 4 |
| 1697 | 1690 | 7 looks like 0 |
| `xxbij` 27 | `xxbiij` 28 | b stands for v; count the strokes |

Check the decade first. The last figure is often right when the decade is wrong.

### Short forms

| Form | Usual meaning | Danger |
|---|---|---|
| `Fr.co`, `Fran.co` | Francisco | Francisca, Fernandes |
| `Fr.ca`, `Fran.ca` | Francisca | Francisco, Fernandes, Ferreira |
| `M.el` / `M.a` | Manuel / Maria | each other: this decides son or daughter |
| `Ant.o` / `Ant.a` | António / Antónia | each other, and `M.el` when blotted |
| `m.er` | *mulher*, wife | *mãe*, mother |
| `f.o` / `f.a` | son / daughter | each other; `f.a` and `q ficou` (widow of) |
| `Frz`, or `Fr` with a bar | Fernandes | Francisco; `Fr.a` is Ferreira |
| `Roiz`, `Rz` | Rodrigues | *Roza*, `Glz` |
| `Glz`, `Gz` | Gonçalves | `Fr.co`, `Roiz` |
| `Piz` | Pires | Dias, `Riz` |
| `D.os` | Domingos | `D.es` is Domingues; `D.s` can be *Deus*, God |
| `D.o` at the head of a name | Diogo | the little word *do*; in some hands Domingos |
| `L.ca` | Lourença | in some hands Luzia |
| `Mor.a` | Moreira | Moura |
| `C.a`, `Cat.ra` at the head of a name | Catarina | `C.a` at the end is Cunha or Costa |
| `Y.o`, `I.o`, `Jam`, `Jhoam` | João | passed over |
| `Iz.a`, `Alu.o`, `Ign.o` | Isabel, Álvaro, Inácio | passed over |
| `Enes`, `Alures`, `Friz`, `Priz`, `Jorie` | Anes, Alves, Fernandes, Pires, Jorge | taken for other families |
| `-.ra`, `-r.a`, `-r.o` at the end | *-eira*, *-eiro*: `Camarn.ra` is Camarneira, `Pinhr.o` is Pinheiro | `Pedr.a` is Pedra, `Barb.ra` is Bárbara |
| `P.e` / `P.o` / `P.or` | *Padre*, priest / Pedro / *Prior* | one another |
| `testam.to` | will | the word before it decides: *sem* without, *tem* has, *fez* made |
| `soltr.o`, `soltr.a` | unmarried | taken for a surname |
| `m.or`, `m.ores` | resident(s) | taken for a rank |
| `V.a`, `V.o` | town, widow / *velho*, the elder | one another |

Always copy the short form first. Then write it out on a second line.

Use the table for searches as well. An index that has `Enes` shows nothing for *Anes*. `archivist acts match` and `archivist before search` try both meanings of `D.o`, `L.ca` and `Mor.a`. When the second one fits, the answer says so, and only the page can decide.

### Ordinary words that were taken for names or ranks

| On the page | Meaning | Was read as |
|---|---|---|
| *solteiro, solteira* | unmarried | Silva, Oliveira, Afonso, Álvares |
| *menor* | a child, in a burial | "the younger brother" |
| *viuvo* | widower | a surname |
| *defunta* | deceased | "da fonte", and the other way round |
| *se receberão* | they were married | Sebastião |
| *alfayate* | tailor | Alferes, an officer |
| *Baptizou* | he baptized | *Baptizey*, I baptized |
| `L.co`, `C.a`, `g.o` | Lourenço, Catarina, Gonçalo | passed over, or read as Manoel |
| `galuaõ` | Galvão | not recognized, so a search missed it |
| `Joaff` | João | a surname |
| `Fiz` | Fernandes, by one priest | `Piz`, Pires |
| `frz` and `fr.ca` | Fernandes and Francisca | one for the other; this made a mother who never lived |
| `D.or` and `P.e` | *Doutor* and *Padre* | one for the other |
| *cazado pr.a ves com* | married the first time to | passed over; it names the first wife |
| *do mês findo* | of the month before this note | the month in which the note was written |

### Letters

| Look alike | What helped |
|---|---|
| P, T | P has a closed bowl (Pereira / Teixeira) |
| P, D | compare with a sure *Domingos* and *Pedro* (Pires / Dias) |
| R, N, B | compare with a sure *Rosa* in the same hand |
| F, T, H | F has a long bar above the letter |
| C, S, L | some hands use one looped capital for C and S |
| b for v, B for V | a spelling, not a mistake: *binte* is *vinte* |
| z like t or r | *Jote* is Joze, *onte* is onze |
| n, u | often the same; only another act decides |
| strokes from the line above or below | follow the stroke to its own line before you count it |

## The mistakes behind the steps

- **Wrong year, high confidence.** A baptism of 1802 was read as 1810 with "94% confidence". The act above it is dated 16 August 1802 and the one below 29 August 1802. The first act of 1810 comes 59 leaves later. *(Steps 4 and 8)*
- **Everyone wrong together.** Three readers gave 1693 for a year that is 1695. Two readers of one picture count as one witness. *(Step 15)*
- **"Absent" acts that were there.** Three of five weddings reported as absent stood in the very book that had been searched. One search of small pictures missed three burials. Write which images you opened, at what size, and which names you looked for. *(Step 3)*
- **Invented quotations.** On 6 of the 77 pages our tree "quoted" words that aren't on the page, such as "left no will". When we checked 39 quoted passages word by word, it was so in 23. Put quotation marks only around words you can point to. *(Steps 6 and 12)*
- **A "blind" reader who wasn't.** In 74 of 77 requests we had told the second reader the event and the year. In 13 of them the year was wrong. A file name can also give the answer away. *(Step 15)*
- **The wrong act.** A crop began in the middle of an act, and a wedding was taken for a baptism. *(Step 5)*
- **A groom who existed only in a file name.** The text and the margin both name another man. Name your files by book and image, never by person. *(Step 14)*
- **Leaf and image exchanged.** Leaf 86v was wanted and image 86 was opened. In that book leaf 86v is image 174, so the baptism was missed. *(Step 2)*
- **Half a word.** *Ma-/rianna* at a line end was read as Maria. *Sem tes-/tam.to*, "without a will", became "with a will". Join the last letters of a line to the next line and look again. *(Step 6)*
- **"I mean."** *Digo* cancels what stands before it. "*Aos uinte digo aos sinto dias*" is the 5th, not the 20th. *(Step 6)*
- **The wrong day.** A death was entered on the day it was registered, the 22nd. The man had died on the 15th. Baptism days stood in the tree as birthdays. Write down which event the date belongs to. *(Steps 8 and 12)*
- **An uncle who was a godfather.** Twelve notes called a godfather "uncle". The acts name no kinship. Write a family tie only if the act uses the word. *(Step 12)*
- **A captain who wasn't.** One man called "the Captain" was a pauper with a nickname. A title needs a second record. *(Step 10)*
- **Pages bound out of order.** A "gap" of several years didn't exist: parts of the book had been bound in the wrong place. Note every jump in the dates. Read the first and last leaves and the notes in the margins. *(Step 4)*

## When the ink shows through from the back

Start with a plain gray crop. Don't read from a pure black-and-white version, because it makes the strokes from the back as dark as the text.

If strokes lean the wrong way or stand between the lines, open the picture of the other side of the leaf. Mirror it, lay it over your page, move it until the strokes match, and color those strokes. Don't erase them, because that also removes real letters. This made names on a page of 1675 readable. It doesn't help where the ink has soaked right through: of four pages tried, one could be solved.

How to do it with an image program or a short script:

1. **Find the other side.** When one image shows two pages, the back of the right page of image N is the left page of image N+1. The back of the left page of image N is the right page of image N−1.
2. **Even out the light.** Subtract a strongly blurred copy (radius about 25 pixels) from each picture and add a middle gray.
3. **Mirror the back, then align it twice.** First the whole page: shift it, change its size by at most 2 percent, turn it a little. Then small tiles of about 130 by 105 pixels, each moved by at most 4 pixels. Paper is never flat.
4. **Color the ink of the back**, for example orange, and keep the plain picture beside it. What stays dark was written on your page.

## Printed Chinese genealogies

- **One shared character isn't the person.** Accept a person only when the full name, the generation, the father and the branch all agree. In one file of 113 crops, four labels named the wrong person because of one shared character.
- **One surname isn't one clan.** Two clans with the same surname had been treated as one. The chain of founders and the sentence about the first settlement told them apart.
- **Follow the line.** On one chart the note stands beside one man, but the line to the next generation comes down from the man next to him. Look at the whole chart before you crop.
- **Copy the character as printed.** Write its parts if it is rare, because fonts and text recognition replace it. Search with the traditional form, the simplified form and every known variant.

| Characters | Note |
|---|---|
| 山 / 仙, 奀 / 天, 熙 / 溪 | mixed up in small print |
| 壁 / 璧, 之 / 芝, 諒 / 亮, 良 / 男 | the same person can be written both ways, even in one book |
| 煏 (火 + 畐), 蕠 (艹 + 如 + 糸), 奀 (不 over 大) | rare characters |
| 乳名 | childhood name; the register name can stand in another place |

## How far this goes

The tables come from Portuguese parish books of about 1600 to 1890, mostly from the district of Coimbra and the district of Aveiro. We have little on notaries, on books before 1600 and on other languages. If you find a new look-alike, please [send it in](https://github.com/raydeoliveira/archivist-harness/issues).

What to do when two readings still disagree: [When readings disagree](PALEOGRAPHY_3X_AND_FREEZE_GUIDE.md).
