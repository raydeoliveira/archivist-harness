# Lessons from real mistakes

This toolkit grew out of one family tree. The public copy has about 6,000 people, and the working file behind it more than twice as many. Along the way we got a lot wrong. Most of the mistakes looked like good work: a confident reading, a neat quotation, a parent who fitted.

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
*Check:* search your notes for the book code, the parish and the names. Then write down that you have started, so that the next one sees it.

**"Not in the book" is often wrong.** Five weddings were on record as absent from a book. Three of them were in it. Another search, marked as complete, had used small preview pictures and missed three burials.
*Check:* write down the first and the last image, the size you read them at, the names you looked for, and what you could not read. A search for one family does not count for another.

**A search that finds nothing may be broken.** One search index left out the whole family tree when the file grew too large. After that it answered "0 hits" for people who are in the tree.
*Check:* search the same place for a name that you know is there.

**A label is a claim.** A film called "confirmations" held baptisms. A cover said 1741 on a book of 1841.
*Check:* open the first and the last page before you use a book, or rule it out.

## Reading a page

The method is in [Reading old handwriting, step by step](HANDWRITING_STEP_BY_STEP.md). These are the mistakes that hurt most.

**You find what you are looking for.** We wanted the death of a man from a hamlet called Montinho. A burial of 1803 seemed to name it, and the reader was sure. The page says Fontinha. The same priest writes Fontinha in full on the facing page. Four months earlier he writes Montinho four times, with a different first letter. Even the small word before the name was different: *da* Fontinha, *do* Montinho.
*Check:* write down a second candidate before you decide, and find a sure example of each in the same hand.

**Quotations get invented.** We compared 39 quoted passages in our tree with photographs of the pages. In 23 of them some words are not on the page. They were the usual phrases: a will, a burial chapel, a round age, a godfather. In 11 the leaf number was wrong. One report had a section called "literal reading", and part of that was invented too.
*Check:* put quotation marks only around words you can point to. If one quotation from a report is wrong, check every other one from it. `archivist quote-check` compares a note with the text you typed from the page.

**The date does not fit between its neighbors.** A baptism of 1802 was read as 1810, with "94% confidence". The entry above it is dated 16 August 1802 and the one below 29 August 1802.
*Check:* write four dates on one line: the years of the book, the entry before, yours, the entry after.

**One short form is not another.** `Fr.a` was read as Francisca, so a woman called Maria Ferreira became Maria Francisca. The same priest writes Francisca as `Fran.ca`.
*Check:* look at how this priest shortens both names.

**The second reader already knew the answer.** In 74 of 77 requests for a second opinion we had named the event and the year. In 13 of them that year was wrong. A file name can give the answer away as well.
*Check:* hand over the picture and one question: what does it say?

**Looking harder does not settle it.** When good readers disagree about a word, asking again gives you a new guess, not a better one. What settled most disputes was another entry about the same family.
*Check:* keep both readings, stop, and look for a brother's baptism, a wedding or a burial.

## Deciding who somebody is

**The same name is not the same person.** In one parish 42 of every 100 couples shared both names with another couple married within 30 years. Inside a single hamlet it was between 4 and 9. In the summer of 1743 two women called Maria Gomes each had a son called Manuel, nine weeks apart.
*Check:* list everyone of that name, 30 years either way, and write why each of the others is not the person.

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

**A warning shows a conflict, not the culprit.** A child older than its mother: is the child's date wrong, the mother's, or the link? In 317 impossible pairs the link was wrong in half, the parent's date in two thirds, and the child's date in one third. An early clean-up took out birth dates that were right, and the wrong parents stayed for weeks.
*Check:* list all the facts that clash. Test the link first. Change only what an entry contradicts.

**A baptism is not a birthday, and "before 1700" is not 1700.** 40 of 373 date errors were a baptism entered as a birth. The birth often stands in the same entry, a week or two earlier, and nobody had copied it.
*Check:* give each event the date of its own record, and keep words such as "before" and "about".

**A correction needs proof too.** A burial of 13 May was "corrected" to March after readers were shown one word and the proposal. Every other entry on those two pages is of May. One leaf number was corrected twice before it was right.
*Check:* write the old value, the new value and the entry that decides. If you are about to change something back, first read why it was changed.

**The old value lives on.** After one round of corrections we searched 171 files that mention the same people. The wrong readings still stood in a guide, a chart and a summary.
*Check:* search for the old value everywhere: notes, second entries of the same person, other files, websites.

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

**Hiding a warning is not fixing it.** 2,350 warnings on one website went down to zero in two days. 719 of them were only hidden. The next day we found nine real mistakes in the same trees.
*Check:* give two numbers, open and hidden, and a reason for every hidden one.

**A false alarm costs something as well.** Our own check took microfilm numbers for telephone numbers. People stop reading an alarm that cries wolf.
*Check:* repair a false alarm the day you see it.

## Working with AI helpers

**The report never came.** A usage limit stopped 41 of 393 helpers, and not one of them delivered its report. 171 of 4,702 tasks had to be closed by somebody else, and for 30 of them nothing had been saved.
*Check:* create the findings file before the first search, and add each result when you see it.

**A short file may be a broken file.** A cloud folder handed over an empty file without any error. A helper saved it back. Three shared files were lost, and nobody noticed for four days.
*Check:* compare the size of what you read with the size on the disk before you write.

**"All checks passed" proves little.** One tree had no conflict left in its checks. The reading that came after corrected 373 dates and 276 parent links. Almost half of the wrong parents break no rule that a program can see.
*Check:* say what you tested and what the test cannot see. Don't write "verified" because a program is silent.

**Every new sentence can be wrong.** Ten rounds of review of one large clean-up found 97 errors. About four in five were sentences in notes and reports, not links in the tree.
*Check:* put each sentence next to its record, and delete the ones you can't point to.

**The same model twice is one opinion.** So are two models that saw the same hint. A newer or more expensive model was not always right either: where other entries could decide, a newer reading won one case in five.
*Check:* look for another record, not for another vote.

## When you are stuck

The cheap steps come first. In our logs a baptism (of the person, a brother, a sister or a child) settled about one question in five, and a wedding one in six.

1. **What you already hold.** Your own pictures, notes and list of empty searches. One missing wedding of 1664 lay in our own files.
2. **The page you are citing.** Open it again at full size, with the entries around it and the next page.
3. **The person's own wedding.** It often names both sets of parents, the hamlet and an earlier spouse. Try the bride's parish first.
4. **The baptisms of all the children.** In the parishes we worked in they often name the four grandparents from about 1750 on.
5. **The baptism of everyone with that name.** Then the burials of children.
6. **The burials,** also of the husband or wife.
7. **The whole small book, page by page.** Sort the families by parents and hamlet, not by surname.
8. **The next parish.** The hamlet may have belonged to it.
9. **Nicknames, trades and godparents,** as a way to the next record.
10. **Marriage licenses, wills, land and notary books.** They are slow, but some are older than the church books. Read the document, not the catalog's summary.
11. **One letter to the archive,** with one or two exact questions.

Before each step write a sentence that could turn out false: "If they are one man, a child is baptized in this hamlet between 1674 and 1680." Then give the pages and the names to a reader who doesn't know what you hope for. We found a baptism of 1677 that way in one pass, after ten days of spot checks had missed it.

Stop when three rounds in a row change nothing. Write down what would open the question again.

## What these numbers rest on

They were counted in the logs of one tree, mostly Portuguese parish books from 1600 to 1890. In another country, or with better books, your numbers will be different. The kinds of mistake will probably look familiar.

If you have a lesson of your own, [send it in](https://github.com/raydeoliveira/archivist-harness/issues). Please leave out the names of living people.
