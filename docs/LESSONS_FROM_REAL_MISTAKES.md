# Lessons from real mistakes

This toolkit grew out of one family tree. The public copy has nearly 8,000 people, and the working file behind it about twice as many. Along the way we got a lot wrong. Most of the mistakes looked like good work: a confident reading, a neat quotation, a parent who fitted.

Each lesson below has a rule, what happened, and a check that would have caught it. The short form of all the rules is in [`config/lessons.json`](../config/lessons.json). `archivist lessons --step read` prints the ones for the work in front of you. The other steps are `search`, `link`, `write`, `publish` and `handoff`.

- [Before you search](#before-you-search)
- [Reading a page](#reading-a-page)
- [Deciding who somebody is](#deciding-who-somebody-is), with a table: is it the same person?
- [Changing the tree](#changing-the-tree)
- [Putting it online](#putting-it-online)
- [Working with AI helpers](#working-with-ai-helpers)
- [When you are stuck](#when-you-are-stuck)

## Before you search

**Somebody may have done it already.** Two AI helpers started the same survey of 177 villages, one minute apart. Another proposed two books that had been read a few hours earlier.
*Check:* search your notes for the book code, the parish and the names. Then write down that you have started, so that the next one sees it. `archivist before search` does the first, `archivist task claim` the second.

**"Not in the book" is often wrong.** Five weddings were on record as absent from a book. Three of them were in it. Another search, marked as complete, had used small preview pictures and missed three burials.
*Check:* write down the first and the last image, the size you read them at, the names you looked for, and what you could not read. A search for one family does not count for another.

**A search that finds nothing may be broken.** One search index left out the whole family tree when the file grew too large. After that it answered "0 hits" for people who are in the tree. Another tool said that no page was saved for 543 of 894 books. It was asked for `CNT07/4/8`, and the files are named `CNT07-004-0008`.
*Check:* search the same place for something that you know is there. `archivist held` knows both spellings.

**The search knew one spelling.** We compared 7,134 weddings from our own lists with 293 couples and thought we were done. Then we taught this search about 200 more spellings, and the same lists gave 110 more weddings in their families. Three of them were new to us. Another search asked for the name of the village, and so it missed the act that leaves the village out. The program that compares act lists with the tree had gaps of its own. `D.o` is short for Diogo. It had dropped these letters 364 times, because it took them for the little word *do*.
*Check:* before you search, write down how the clerks of those years wrote each name, and list in your note the spellings you tried. The [table of short forms](HANDWRITING_STEP_BY_STEP.md#short-forms) is a start. `archivist acts match` knows more than 400.

**A label is a claim.** A film called "confirmations" held baptisms. A cover said 1741 on a book of 1841.
*Check:* open the first and the last page before you use a book, or rule it out.

**Big questions bring little.** In our task log, a question about one person, one kind of record and one book brought a new fact 34 times out of 60. Going through a book for a surname did so 3 times out of 22.
*Check:* ask in a way that allows only three answers: yes, and where; no, and in which images; couldn't look, and why.

**The page was on our own disk.** A report said that 5 of the 31 images of a book were on the computer. There were 24, spread over the folders of other people's work. Two more reports copied the sentence.
*Check:* look in every folder, by book code and by film number, before you write "we don't have it".

**Failed searches go out of date.** Eight entries in our list of failed searches had looked for a wrong name or in the wrong years. Fourteen said that a record was missing, and it stands in the book.
*Check:* when you correct a name or a date, look for the old one in that list and open those searches again.

## Reading a page

The method is in [Reading old handwriting, step by step](HANDWRITING_STEP_BY_STEP.md). These are the mistakes that hurt most.

**You find what you are looking for.** We wanted the death of a man from a hamlet called Montinho. A burial of 1803 seemed to name it, and the reader was sure. The page says Fontinha. The same priest writes Fontinha in full on the facing page. Four months earlier he writes Montinho four times, with a different first letter. Even the small word before the name was different: *da* Fontinha, *do* Montinho.
*Check:* write down a second candidate before you decide, and find a sure example of each in the same hand.

**Quotations get invented.** We compared 39 quoted passages in our tree with photographs of the pages. In 23 of them some words are not on the page. They were the usual phrases: a will, a burial chapel, a round age, a godfather. In 11 the leaf number was wrong. One report had a section called "literal reading", and part of that was invented too.
*Check:* put quotation marks only around words you can point to. If one quotation from a report is wrong, check every other one from it. `archivist quote-check` compares a note with the text you typed from the page. `archivist same-facts` does it for the names, numbers and dates of a text that somebody shortened or translated.

**The same page, opened again and again.** Of 649 tasks that named exact pages, 358 named one that an earlier task had already named, mostly for another person. Then five books were listed entry by entry, by readers who didn't know the tree. The list has 3,664 entries. Comparing it with the tree changed 334 records and brought 37 new direct ancestors.
*Check:* when you open a page, write one line for every entry on it, with all the names. Keep one list for each book.

**The source was in our own lists.** 458 dates in our tree named no source. The acts stood in lists that we had made for other questions, so nobody had to open a picture. 77 of the dates turned out to be wrong or too exact, and 60 of these were birthdays that were really the day of the baptism.
*Check:* `archivist acts match --gedcom TREE` names the dates without a source that stand on the very day of an act. Do this again after each new list.

**Row 120.** A program had compared all our weddings with the couples we were looking for. One row of its table was the wedding of two ancestors, with the names of both pairs of parents. Nobody followed it up. Somebody else found the same act again by another way.
*Check:* a table of matches is a list of work. Every row gets a result: opened and right, opened and wrong, or waiting for somebody.

**The date does not fit between its neighbors.** A baptism of 1802 was read as 1810, with "94% confidence". The entry above it is dated 16 August 1802 and the one below 29 August 1802.
*Check:* write four dates on one line: the years of the book, the entry before, yours, the entry after.

**One short form is not another.** `Fr.a` was read as Francisca, so a woman called Maria Ferreira became Maria Francisca. The same priest writes Francisca as `Fran.ca`.
*Check:* look at how this priest shortens both names.

**The second reader already knew the answer.** In 74 of 77 requests for a second opinion we had named the event and the year. In 13 of them that year was wrong. A file name can give the answer away as well. Once a year of death was read ten years too late. The next reader knew that year and agreed. A third one, who knew neither, found the mistake.
*Check:* hand over the picture and one question: what does it say? If you already know the answer, write that beside your reading. It confirms nothing.

**Looking harder does not settle it.** When good readers disagree about a word, asking again gives you a new guess, not a better one. What settled most disputes was another entry about the same family.
*Check:* keep both readings, stop, and look for a brother's baptism, a wedding or a burial.

## Deciding who somebody is

**The same name is not the same person.** In one parish 42 of every 100 couples shared both names with another couple married within 30 years. Inside a single hamlet it was between 4 and 9. In the summer of 1743 two women called Maria Gomes each had a son called Manuel, nine weeks apart.
*Check:* list everyone of that name, 30 years either way, and write why each of the others is not the person.

**The same day is not the same wedding.** On 27 February 1718 a Manuel married in one parish and another Manuel in the next. The parents of both were called Manuel and Maria Francisca. Our program took the day as proof and didn't look at the brides. It was the last Sunday before Lent, and our lists have eight weddings on it.
*Check:* compare the bride too. A day says least just before Lent: 384 of 3,029 weddings in our lists were in the last ten days before Ash Wednesday.

**The child hangs on the wrong marriage.** This was our most common wrong link. Of 83 wrong parent links, 50 were children placed with the other wife or husband of a parent who had married twice. A right father beside a wrong mother is what it looks like.
*Check:* take both parents from that child's own baptism. Never pass the parents of one child on to its brothers and sisters.

**The baby you found may have died.** Families gave a name again when a child died, and sometimes while it lived. Children who had died as infants had husbands, wives and descendants in our tree.
*Check:* read the burials of the next ten years, and look for a younger child of the same name. If you can't tell which one grew up, the parents are proved and the birth date is not.

**Father, son and grandson.** Three men of one name, sometimes with wives of one name. A groom was placed a generation too late that way.
*Check:* put every entry with that name in a line by year. For each ask: which wife, whose father, which nickname?

**Surnames move.** One mother has three surnames in four entries. In one parish 9 of 15 brides and grooms used their father's first name as a surname.
*Check:* search by the first names of the parents and by the hamlet. A different surname proves nothing, for or against.

**A godfather is not an uncle.** A dozen notes repeated that one was. The entries name no kinship at all.
*Check:* write down the word on the page that states the kinship. No word, no link.

**Silence proves nothing.** People were entered as dead by a certain day because an entry did not mention them, and as alive because nothing said "deceased". After the names of a couple, *já defunta* means that the wife is dead. The husband may still be there. For both it would be *defuntos*.
*Check:* read ten entries by the same priest. Does he mark the dead at all?

**The answer was already in the file.** In one import, the text attached to 158 children named another father or mother than the link did. 111 of those links later turned out to be wrong.
*Check:* read what is attached to a person before you search anywhere else.

**The mistake sits between two cards.** Our checks looked at one person at a time. So nobody noticed that one wedding was entered with two different partners, that one death stood on nine cards, or that a man had other parents on his second card.
*Check:* put all cards of one name side by side and compare parents, husband or wife, and dates. `archivist tree-check` does that for you.

**The doubt was already written down.** A list announced 17 links as ready to enter. For 11 of them the notes in the tree already held a doubt.
*Check:* read the notes of both people before you link them.

**Ten copies are one witness.** Trees copy each other. Twice, the one tree that disagreed with all the others was right.
*Check:* ask of every fact who saw the page.

### Is it the same person?

Go from top to bottom and stop at the first answer.

**1. Does anything rule it out?** One line is enough for "no" or "not proved".

| What speaks against it | Check this first |
|---|---|
| Both entries name the parents, and the first names differ | a misread name, or a man called by his nickname |
| One died before the other married, had a child or signed | whether that death belongs to a namesake |
| Two husbands or wives at the same time | whether the first one had died |
| One was buried as a child | which of two children of that name was buried |
| Birth dates more than two years apart, both from entries | a baptism beside a birth, or a slip of a year |
| One is "the elder", the other "the younger" | whether a nickname passed from father to son |

**2. What agrees besides the name and the date?**

| What agrees | Is it enough? |
|---|---|
| Name and exact date | No. Dates get copied between brothers, sisters and namesakes. |
| Name, date and parish | No. See the 42 in 100 above. |
| Name and the first names of both parents | Not alone. One hamlet had several such households. |
| The same godparents or witnesses | It is a hint. They served many families. |
| Another tree, or a website's suggestion | It is a hint. |
| DNA | It shows that you are related, not through whom. |
| Name, husband or wife, and hamlet | Yes, if nothing speaks against it and no rival is left. |
| Name, both parents and hamlet | Yes for the parents. For the birth date only if no brother or sister had the same name. |
| An entry that links the two itself ("widow of", "son of" with grandparents) | Yes. |

**3. Write the answer.** "Same person" with the two facts and their entries. "Probable" with the name of the rival. "Possible" with the next record to look for. "Not the same" with the entry that shows it, so that nobody proposes it again.

In 755 cases where a look-alike was ruled out, the reason was another husband or wife 338 times and other parents 277 times. So look for the spouse first, and then for the parents. (Some cases had more than one reason.)

## Changing the tree

**A warning shows a conflict, not the culprit.** A child older than its mother: is the child's date wrong, the mother's, or the link? In 317 impossible pairs the link was wrong in half, the parent's date in two thirds, and the child's date in one third. Often more than one of them was wrong. An early clean-up took out birth dates that were right, and the wrong parents stayed for weeks.
*Check:* list all the facts that clash. Test the link first. Change only what an entry contradicts.

**A baptism is not a birthday, and "before 1700" is not 1700.** 40 of 373 date errors were a baptism entered as a birth. The birth often stands in the same entry, a week or two earlier, and nobody had copied it.
*Check:* give each event the date of its own record, and keep words such as "before" and "about".

**A correction needs proof too.** A burial of 13 May was "corrected" to March after readers were shown one word and the proposal. Every other entry on those two pages is of May. One leaf number was corrected twice before it was right.
*Check:* write the old value, the new value and the entry that decides. If you are about to change something back, first read why it was changed.

**The old value lives on.** After one round of corrections we searched 171 files that mention the same people. The wrong readings still stood in a guide, a chart and a summary.
*Check:* search for the old value everywhere: notes, second entries of the same person, other files, websites.

**So does the old date, on another card of the same name.** In one week we corrected 312 dates. For 137 of them a card with the same name still had the old date, and 118 of those had to change too.
*Check:* after every corrected date, look for the old one under that name.

**The note was right, and the date stayed.** A search had shown that the register has no baptism on the day we gave for a direct ancestor. That went into the title of a source. Our charts and public copies went on showing the day.
*Check:* change the date in the same step, or put it on hold. `archivist tree-check your-tree.ged --only given-up-date` lists the ones somebody forgot.

**Proven, reported, and never entered.** In nine days our helpers proved 21 dates of direct ancestors. All of them stood in reports, and none in the tree. When we looked further, eight more facts and 40 relatives waited in the same way. A program can't find them in sentences: it gave 970 hits and had 11 of 20 known cases among them.
*Check:* end every report with a table of its facts, one line for each. `archivist not-entered --gedcom your-tree.ged` compares the tables with the tree.

**The parents stood in an old report.** For 276 of our direct ancestors the tree has no parents. For 81 of them an earlier report names at least one. For 16 of these the evidence is strong and nothing speaks against it. Others have a reason to wait. Nobody knew the number until one helper read all reports for this question.
*Check:* before you look for new records, search the reports for the person, under every number the person ever had, and for the parent whom you suspect. Keep one list of all proposed parents, with the act and with what speaks against them.

**A man called Maria.** 22 people in our tree had the wrong sex, and in six couples husband and wife stood in each other's place. All 22 had come in with an online tree. Our own check had named 19 of them, and nobody had gone through that part of its list.
*Check:* `archivist tree-check your-tree.ged --only name-and-sex`. Go through a list to its end, then run the check again.

**A burial went to the uncle.** The entry names the wife of the dead man, and she was married to the nephew.
*Check:* match a burial by husband or wife and village, not by name.

**Join duplicates by household or not at all.** Copies come in families, so joining one person leaves the parents and children doubled. In one round we looked at 246 groups, joined 25, and left the rest until a record decides.
*Check:* before you join two people, compare their parents, their spouses and all their children.

## Putting it online

More about each website is in [Publishing and correcting online trees](PUBLISHING_AND_CORRECTING_TREES.md).

**Private things hide between the names.** One public file had clean names and dates. Three of its source titles did not.
*Check:* a person reads the titles, the notes and the file names before every upload.

**A new fact can make somebody public.** We added a death date to one old entry. The next public file had one person more, because the rule for living people now let that entry through. It was right in this case.
*Check:* before each upload list who is new, and look at them.

**The public copy lost its sources.** A program makes our public file and leaves out what is private. For 1,393 facts it had left out the source as well. We saw it only when we counted. 882 have their source back.
*Check:* count the facts with a source, before and after.

**A careful rule can cut a family apart.** The same program left out people without any date, because they might be alive. In families of the 1600s and 1700s that took away the parents. 629 people lost theirs.
*Check:* list the families without parents. If a child was baptized in 1720, the parents aren't alive.

**Dead for 300 years, and shown as living.** One website takes everyone without a birth or death date for living and hides them. In one upload that hid 86 people who had only a baptism.
*Check:* after the upload look at who is shown as living.

**Our list of changes was no comparison.** We corrected more than a thousand values on one website and read each of them again. Then we went up both trees from the same person, and 28 dates of direct ancestors still didn't fit. With the side lines it was 116. They had been wrong before our list began.
*Check:* compare the trees themselves. `archivist readback your-tree.ged export.ged --root PERSON` begins with the direct line.

**Called right, and never compared.** On a small website we had compared births, deaths, parents and places, and we called it right. Nobody had written down that weddings were left out. Of 80 weddings nine were wrong, inexact or missing, one of them by a year.
*Check:* keep a table with one row for each website and one column for each kind of fact. Write "not compared" where it is true.

**No right date, so the wrong one stayed.** Our own tree had given up 24 births, baptisms and deaths and seven weddings. They were impossible, or they belonged to somebody else. On one website they still stood, because nobody knew the right dates and we had nothing to write in their place.
*Check:* an empty field is a correction too. Take the wrong date off every website, and the place that came with it.

**The old date fitted the new one.** We had taken exact birthdays out of our tree, because those acts belonged to somebody else, and had written a limit such as "before 1690" in their place. Two websites still showed the old days. Our comparisons passed them by, because 7 April 1688 doesn't contradict "before 1690". 16 people stood there like that, after we had written that everything wrong was corrected.
*Check:* keep the old date, in the note or in a line `2 _PREVIOUS_DATE`. `archivist readback` then says that your tree has given it up. Without it, look at every date that is more exact on the website than in your tree.

**A baptism as a birthday.** On the website with more than a thousand corrections 44 birthdays were still wrong, and 29 of them were the day of the baptism. Then we counted in our own tree. 182 people had birth and baptism on one day. Only seven children were baptized the day after birth, and about 1,800 later. Our check had listed the 182 all along, but it called them only "advice", so nobody went through the list.
*Check:* `archivist tree-check your-tree.ged --only birth-is-baptism`. It now looks at the whole tree before it decides how serious the list is. Then open the acts, because some children really were baptized at once. `archivist readback` marks such birthdays on a website.

**The click on an empty spot.** A helper wanted to close a list of places and clicked beside the form. On that spot stood "Delete this individual". A safety check stopped the click, so nothing happened.
*Check:* before the first click, look where Delete, Remove and Merge stand. More is in [Filling in web forms safely](PUBLISHING_AND_CORRECTING_TREES.md#filling-in-web-forms-safely).

**Nobody else had done it.** We told the owner of a tree that somebody had added 108 people to it. The website's page of recent changes named the accounts: 98 came from a relative's own account, ten from an AI helper of ours.
*Check:* look up who did it and when before you say so.

**The tree was new, the welcome text wasn't.** One site keeps an introduction beside the tree. It still gave an old number of people, and claims that we had withdrawn since.
*Check:* read everything on the site that isn't the tree: title, description, welcome text, captions.

**Hiding a warning is not fixing it.** 2,350 warnings on one website went down to zero in two days. 719 of them were only hidden. The next day we found nine real mistakes in the same trees.
*Check:* give two numbers, open and hidden, and a reason for every hidden one.

**A false alarm costs something as well.** Our own check took microfilm numbers for telephone numbers. People stop reading an alarm that cries wolf.
*Check:* repair a false alarm the day you see it.

## Working with AI helpers

**The report never came.** A usage limit stopped 41 of 393 helpers, and not one of them delivered its report. 171 of 4,702 tasks had to be closed by somebody else, and for 30 of them nothing had been saved.
*Check:* create the findings file before the first search, and add each result when you see it. Note a planned run with `archivist task expect`. Then `archivist steward audit` tells you when its result is missing.

**The run that was planned and never came.** Two second readings were approved and planned. Both ended at once, because the week's allowance was used up. Four days later nobody had noticed.
*Check:* write down what should arrive and when. Look at that list first when you start.

**A short file may be a broken file.** A cloud folder handed over an empty file without any error. A helper saved it back. Three shared files were lost, and nobody noticed for four days.
*Check:* compare the size of what you read with the size on the disk before you write.

**"All checks passed" proves little.** One tree had no conflict left in its checks. The reading that came after changed or added 373 dates and changed 276 parent links. Almost half of the wrong parents break no rule that a program can see.
*Check:* say what you tested and what the test cannot see. Don't write "verified" because a program is silent.

**Our own tests passed, and 18 faults were left.** We wrote a program that compares two trees, with 21 tests, and tried it on real exports. Then an agent that hadn't written it built small invented trees to break it. In one, father, grandfather and great-grandfather had the same name, and the program skipped a generation. In another it showed the birth date of somebody who may be living. We had tested only what we had thought of.
*Check:* let somebody who didn't write a check try to break it, with small invented cases, before you rely on it.

**The next program passed 770 tests and had 49 faults.** It looks for facts that stand in a report and not in the tree. A line marked "not entered yet" was taken for a rejection, and it disappeared from the answer. In another report a `|` was missing at the end of a line. That line was gone, with every line below it, and the program said that there was nothing to do. It also printed the birthday of somebody who may be living.
*Check:* count. A program or a helper that goes through a list says how many lines there were and what became of each. If the numbers don't add up, something was lost.

**A father called "unknown".** Those 49 faults were repaired, and each one had a test. Still the program said "in the tree" when a report named a father and the tree had only a card called *incógnito* for him. We found that with a simple trick. We wrote out every date and every parent of our own tree, 42,678 lines, and compared them with the same tree. Then nothing may be missing. After that we made each line wrong on purpose, with another day or another father. Then nothing may be there. Six more faults came out.
*Check:* give a program that compares things one list that fits completely, and one in which every line is wrong.

**The form was clear to the people who wrote it.** Small models filled in our new table for an invented page. They told the people of one name apart. But one of them wrote the husband into the column for the date, and the program hid most names, because a line without a date can be about somebody living. Another one left out the parents of a new child, so nobody could have said where it belongs. And most of them took a burial for certain that doesn't name the mother. We improved the form and the program after each round.
*Check:* let a small model try a new form or command on an invented case. Ask it what it had to guess.

**Good advice hid eight of nine mistakes.** A new check told people to write "born before 6 June 1730" when they had only the baptism of 5 June. That is right. But such a birth has no beginning, and the other checks left it out. In nine invented families with a plain mistake, eight mistakes were no longer found after somebody had followed the advice. The same check could also have printed the wedding date of a living couple. An agent that hadn't written it found both, and 23 more faults. We repaired them all. Three more reviews found 15, 17 and 30 others. Now the program writes its advice into a copy of the tree and runs the other checks there before it says anything.
*Check:* do what a check advises, and run all the others again. What they found before must still be there.

**A rule that fits your own tree may accuse others.** We counted birthdays that are copies of the baptism, and made a rule from the numbers of our tree. Then we tried it on invented trees without a single copy. It accused 18 of 100, most of them from places where children were baptized at once. The rule that we use now accuses two of 100 when most families waited as ours did. Where many weak children were baptized at once and hardly any on the next day, it still accuses most trees. So it only asks, and the act decides.
*Check:* try a new rule on trees that are right, and with other customs than your own.

**It should have kept quiet.** A new check names dates that a public file still shows although the tree has given them up. We gave it our public file and the very tree that the file was made from, so it should have named hardly any. It named 19, and 17 of those dates were right: they belonged to a namesake. The program went by name and dates alone, and for every fifth person it took a namesake along. For the same reason the check before publishing had found only 73 of the 220 people who had lost their parents in that file. Now it finds 217.
*Check:* try a new check on files whose answer you know, and also on a pair where it has hardly anything to say.

**Hidden, and still easy to work out.** Our list of findings hides the dates of people who may be living. All the examples that we had thought of were clean. Then we made thousands of invented families, moved every hidden date by a few years, and compared the two lists. They should have been the same. They weren't: an age beside a known date gave the hidden year away, and the order of two children said who was older. In another case two harmless lines together named the day. And "on the same day as" needs no number at all.
*Check:* change what has to stay secret, and run the program again. If the answer changes, it tells something. Also make it equal to something known, and then one day apart.

**One wrong link made a living woman dead.** To break our check, an agent built a small tree. A woman in it had married in 1970. She had no birth date, and by mistake her mother was born in 1700. So the program took her for long dead, and the check before publishing let her name through.
*Check:* when dates contradict each other, a recent one counts more than an old one. Nobody is dead because of one relative or one old date, if anything shows that person alive in the last 110 years.

**A few good examples proved nothing.** We repaired that rule, and it passed every example that we had. Then we invented thousands of families, put one mistake into each, and counted. Of about 74,000 living people the repaired rule still took 1,541 for dead, and the next one only five. Then another agent thought of two more kinds of mistakes, such as somebody living who was linked into an old family of the same name. With these two the rule took 873 of 21,000 living people for dead. It was rebuilt once more, and now it misses seven of 95,000.
*Check:* judge a rule that protects somebody by many invented cases, and count what it misses. Let somebody else choose the mistakes, because you invent only those that you have thought of.

**The name was there, in another form.** We searched our texts for the names of living people as the tree writes them. But texts write *Ventoinha, Lia*, *Lia M. Ventoinha* or `lia-ventoinha.html`. When we searched for these forms too, we found a real relative in our own test data, before it went out. A search for first names alone would have stopped at every old text.
*Check:* `archivist before publish --made-from your-tree.ged`, also for your guides, web pages and examples.

**The warning repeated the secret.** Our check before publishing looked for telephone numbers, e-mail addresses and names of living people. When it found one, it printed it, so that the reader could find the place. But such an answer gets copied into reports and chats. And when an AI model runs the check, the answer goes to the company behind the model. So the warning itself spread the secret.
*Check:* an answer names the record and the line, never the value. Search the answers of your own tools for what they have to hide.

**Nothing was found, because nothing was read.** The same check went through a page in an old encoding, a PDF and a tree without people, and found no living person in any of them. It hadn't been able to read them, and didn't say so.
*Check:* before you believe a "nothing found", put one name into the file that the program must find.

**The gap hid the mistake.** A man who "died in 1994" had a son born in 1703. A woman born in 1847 had a grandson born in 1868. Our checks were silent about both. A birth date was missing each time, so nothing was compared. We found 19 such places in one tree. It is the same with couples: he had died before she was born, and no test said a word, because the day of the wedding was missing.
*Check:* when somebody has no date, compare the people on both sides. A missing date is no reason to skip a family.

**Each check believed that another one had looked.** We wrote a second calculation that shares no code with our checks. It works out whether the dates of an invented family can be right at all. In 8,000 families they couldn't, and 34 of these got no warning. In one, a mother was born "about 1571", baptized in 1575, and had a child in 1585. One test went by the vague birth and was content. The other one left the pair out, because comparing mothers and children was the work of the first.
*Check:* let a second calculation judge the same cases. It must not use the code or the examples of the first.

**Two people fitted, and their families didn't.** Before two records are joined, our program compared the two: name, sex, birth, death. Of 635 invented pairs that can't be one person it let 158 through. After such a join a woman had married at the age of two, and a man was younger than his own child. Nobody had looked at the families. Now the program makes the change in a copy, runs the tests on it and tells what is new. It stops all 635.
*Check:* try a change in a copy before you make it. Run every check before and after, and read only what is new.

**A stricter check stops right things too.** The first version of that trial also stopped records that were surely one person, because a wife or a child stood in the tree twice as well. We noticed it only because we had tried it on pairs from our real tree. Then we took true links out of 4,000 invented families and asked for them again. None of the 5,536 may be stopped.
*Check:* when you make a check stricter, count what it stops wrongly, not only what it finds.

**The example was wrong, not the program.** To see whether a check accuses anybody without reason, a helper invented families that were meant to be right. The check accused some. In these a man had married a woman who was born after his death. The helper's program had never compared couples.
*Check:* when a check accuses an example that should be right, look at the example first.

**Every new sentence can be wrong.** Ten rounds of review of one large clean-up found 97 errors. About four in five were sentences in notes and reports, not links in the tree.
*Check:* put each sentence next to its record, and delete the ones you can't point to.

**The writer doesn't see it.** Seven large changes were checked by somebody who hadn't written them, before they went in. Of about 950 joined double entries only 2 were wrong. But all seven had wrong or doubtful sentences in their notes. The largest had 40 errors in the first round and 12 in the second, some of them made by the corrections.
*Check:* let somebody else compare every new line with its source, and once more after each correction.

**The same model twice is one opinion.** So are two models that saw the same hint. A newer or more expensive model was not always right either: where other entries could decide, a newer reading won one case in five.
*Check:* look for another record, not for another vote.

## When you are stuck

The cheap steps come first. In our logs a baptism (of the person, a brother, a sister or a child) settled about one question in five, and a wedding one in six.

1. **What is there already.** Your own pictures, notes and list of empty searches, in every folder. One missing wedding of 1664 lay in our own files. `archivist held CODE PAGE` looks in all your picture folders and says where it looked. Search your own reports for the parent whom you suspect, not only for the ancestor. Then look for a volunteer's index of the parish.
2. **The page you are citing.** Open it again at full size, with the entries around it and the next page.
3. **The person's own weddings, all of them,** and the later weddings of the widow or widower. They often name both sets of parents, the hamlet and an earlier spouse. The third wedding of one widower named the parents of his first wife. In our tree 35 of 48 widowers married again within two years of their wife's death, 21 of them within one. Look in the parish they came from, too. The second act can name the parents whom the first one left out. Try the bride's parish first. `archivist before search` lists such acts when you give it `--gedcom TREE` and the ID of the person.
4. **The baptisms of all the children.** In the parishes we worked in almost all of them name the four grandparents from about 1770 on, and some parishes began around 1730.
5. **The baptism of everyone with that name.** Then the burials of children.
6. **The burials,** also of the husband or wife. Look in the other books, too: we found a leaf of burials in a book of baptisms, and two baptisms in a book of weddings.
7. **The whole small book, page by page.** Sort the families by parents and hamlet, not by surname. Write one line for every act (`archivist acts new CODE`). Then `archivist acts match --gedcom TREE` compares them all with the tree ([how often it was right](HANDWRITING_STEP_BY_STEP.md#the-list-of-a-book)). Compare the list by hand with the parents who are only proposed and not in the tree yet. Priests wrote one hamlet in several ways, such as Balças and Balsas, so treat ç, s and z as one letter.
8. **The next parish.** The hamlet may have belonged to it.
9. **Nicknames and trades,** as a way to the next record. "De" with a first name often points to a parent: Manuel *de Simão* may be the son of a Simão. We had read it as *de Cima*, from the upper village.
10. **Words of kinship beside other people.** Priests often say who a godparent, a witness or a dead person was: "António, single, son of José of the mill". Search the lists of acts for them. Read lists of witnesses, and of people who were questioned, for every name and not only for yours. One such line, about a witness at somebody else's wedding, was the first act to name the father of an ancestor. Expect many false hits: 152 of 298 people had at least one, and only a few were useful.
11. **The godparents, as a test.** List the godparents of all the children, and find out which family each one came from. If several of them, independent of each other, belong to one family, look at that family first. Test the rival family in the same way. A landowner or an officer who was godfather in many hamlets doesn't count. We tried it on six people without known parents. For three it pointed clearly to one family, for two weakly, for one to none. It is never a proof on its own.
12. **The candidates you put aside.** When a new book or index has been listed, test them again. That cost us no new picture and made two lines likely, each two generations further back.
13. **Marriage licenses, wills, land and notary books.** Some are older than the church books. When cousins married, the license file can hold their whole family tree, drawn by the priest. Look at the files of the whole village: the couple may descend from your ancestor's brother. For Coimbra these files can be searched by the words in them ([how](REGIONAL_ARCHIVE_PLAYBOOKS.md#marriage-license-files)). Read the document, not the catalog's summary.
14. **One letter to the archive,** with one or two exact questions.

Before each step write a sentence that could turn out false: "If they are one man, a child is baptized in this hamlet between 1674 and 1680." Then give the pages and the names to a reader who doesn't know what you hope for. We found a baptism of 1677 that way in one pass, after ten days of spot checks had missed it.

Stop when three rounds in a row change nothing. Write down what would open the question again.

## What these numbers rest on

They were counted in the logs of one tree, mostly Portuguese parish books from 1600 to 1890. In another country, or with better books, your numbers will be different. The kinds of mistake will probably look familiar.

If you have a lesson of your own, [send it in](https://github.com/raydeoliveira/archivist-harness/issues). Please leave out the names of living people.
