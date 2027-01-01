# Changelog

## 0.3.9

**If you checked a file with `before publish` in an older version, check it again.** One wrong link could make somebody who may be living count as dead. A woman had married in 1970, and by mistake her mother was born in 1700. Then the check let her name through. Now a recent date counts more than an old relative, and one old date that nothing else supports doesn't make anybody dead. We tried the rule on invented families with one mistake in each. Of about 95,000 living people version 0.3.8 took 4,260 for dead, our first repair still 2,504, and the new rule seven. A wrong date that is possible beside everything else can't be seen.

New checks:

- `archivist tree-check --only birth-is-baptism` now looks at your whole tree. In ours 182 people had birth and baptism on one day. Only seven children were baptized the day after birth, and about 1,800 later. So many of these birthdays may be copies of the baptism, and the test says "review". Until now it said "advice", and nobody went through the list, although 29 of 44 wrong birthdays on one website had come from there. A note such as "born and baptized the same day" clears a person, in seven languages. `archivist before publish` asks about the others.
- `archivist tree-check --only loose-limit` finds "before" and "after" dates that a later find has made closer, and says what to write. A bride who was "born before 1700" and married in 1673 was born before 1662. In our tree 54 of 1,351 limits could be closer, 16 of them by ten years or more. Before it gives this advice, it writes the limit into a copy of the tree and runs the other tests there. If one of them finds a contradiction, it asks instead.
- `archivist tree-check --only undated-between` finds dates in a family that contradict each other although a birth date is missing between them. A man who "died in 1994" had a son born in 1703, and nobody had noticed. There were 19 such places in our tree, and no other strong test had seen 14 of them. It also finds a husband who died before his wife was born, when nobody knows the day of the wedding.
- `own-ancestor` finds links that make somebody their own ancestor. `lifespan` no longer needs a birth date: a man who married in 1835 didn't die in 1959. `kin-couple` calls it an error when husband and wife have a parent in common. There are 45 tests now.
- `archivist before link` makes the link, or joins the two records, in a copy of your tree. Then it runs the tests for dates and relatives there and tells you what is new. Before, it compared only the two people, and said "go" for 158 of 635 invented pairs that can't be one person. Now it stops all 635. It tries a child in each marriage of the parent, and it stops when two records of "one person" have fathers with different first names. It asks when husband and wife were born more than 50 years apart. Of 5,536 true links in 4,000 invented families it stops none.
- A birth such as "before 6 June 1730" has no beginning, so most checks left it out. They go by the baptism of 5 June now. In our own tree that showed four contradictions that had been hidden.
- With `--made-from` and your own tree, `archivist before publish` looks in every note, title, web page and file name for the names of people who may be living. It knows many ways to write a name: surname first, a middle initial, a table, a list of first names below the surname, a web address, Chinese characters. It stops when it is sure, and asks when it isn't. It also says for how many people it can't tell, because somebody dead has the same name or the tree has no full name. And it says when it can't read a file: a PDF, a picture, an old encoding, or your own tree when it has faults. [What it can't find](docs/PUBLISHING_AND_CORRECTING_TREES.md#names-of-living-people-in-notes-and-texts) is a first name alone, an initial in place of a name, a nickname that your tree doesn't have, or a misspelled name.
- The same command reads in your own tree who was really baptized on the day of birth.

Lists of acts:

- `archivist acts match` names the dates in your tree that cite no source and stand on the very day of an act. 458 dates in our tree got a source from lists that we already had, without opening a picture. 77 of them turned out to be wrong or too exact.
- It knows 102 more short forms from old Portuguese parish books, 453 in all. We counted them in 54,000 lines of our own lists. `D.o` for Diogo stood there 364 times, and the program had dropped it as the little word *do*. It also reads raised endings, so `Camarn.ra` is Camarneira and `Pinhr.o` is Pinheiro, and it compares villages in the same way. In 3,870 real acts it finds 18 more probable matches and loses none. `archivist tree-check` uses the same table and found three more people who stand in our tree twice.
- In some hands `D.o` is Domingos, `L.ca` is Luzia and `Mor.a` is Moura. `archivist acts match` and `archivist before search` try both meanings. When only the second one fits, they say so.
- A shared wedding day is no longer a proof. Two men of one name, with parents of the same names, had married on the same day in neighboring parishes. The program looks at the bride now. If her name is quite another one, it asks whether a namesake married on that day. It also asks when a person would have married twice within 400 days. In three trees with 400 second weddings the shortest time between two was 17 months.

Privacy:

- The list of findings hides the dates of people who may be living. Some of them could still be worked out: from an age beside a known date, from the order of two children, from two lines together, from the words "on the same day", or from the key of a finding. We closed every way that we found. One new test moves each hidden date in 300 invented families, and another one copies dates from the dead to the living. The answers must stay the same.
- Answers don't repeat what they find. For an e-mail address, a telephone number or the name of somebody who may be living they give only the record and the line. When you compare two versions of a tree, whoever was hidden in the old one stays hidden in the new one, unless it shows a death.
- Something can be equal in the record of somebody dead and in one of somebody who may be living. The report only says how many such pairs there are, because beside other lines a pair gives the living person away. `archivist tree-check --only compare-with-living` lists them alone.
- `archivist not-entered` also hides a line that names a child, a husband or a godfather whom your tree doesn't have and who may be living. In a line about somebody dead it leaves out the words that name somebody living.
- The keys of such findings are new. So are those of double cards that share the birthday of one and the baptism of the other. If you have one in your `--ignore` file, look at the finding again.

Also changed:

- `archivist before publish` takes `--ignore FILE`, the same list of accepted findings as `tree-check`.
- Names in notes end with their sentence now. "Widower of Rosa Papoila. He came from ..." gave the name *Rosa Papoila. He*, and so it was with 482 of 18,890 names in our tree.
- A convert who was baptized as a grown-up is no longer taken for a baby, if the age or a note says so. `ADOP` alone is enough for an adopted child who has only one family. A year such as 10000 no longer stops the check. `archivist not-entered` also finds a marriage that only the family record names.
- A helper that hadn't written these checks found 25 faults in them, although 814 tests had passed. Its worst find: our own advice made eight of nine other mistakes invisible. We repaired them. Three more reviews found 15 others, among them the woman of 1970, then 17, and then 30. All 87 are repaired, and every repair in the program has a test.
- Several tests now invent families by the hundred and compare the answers. One works out with a second calculation whether the dates of a family can be right at all. It found two gaps that the first three reviews had missed. Another one makes links between people of these families on trial: a true link must never be stopped, and an impossible one must never get a "go".
- Ages are counted by the calendar. On somebody's 14th birthday the old calculation said 13.
- `archivist tree-check --only remarried-too-early` also finds two weddings of one person within 400 days when no death stands between them. Often these are two people of one name, or one wedding with two records.
- Three tests were too strict. `birth-baptism-year` says "review" now, and so does `same-date-relatives` when a parent and a child share only the day of death, because an epidemic or an accident can explain that. `births-too-far-apart` is an error only above 39 years.
- `archivist gedcom audit-gedcom` says when a file was put together from two files and a hidden mark stands in the middle. Before, it named a missing person who was there.
- `archivist readback` and `archivist before publish` know a date again that your own tree has given up: a note says "not on 7 April 1688", or the tree keeps the day in a line such as `2 _PREVIOUS_DATE`. `readback` lists it under "Correct first". It often fits the new one, such as "before 1690", so our own comparisons had passed by 16 people on two websites.
- `archivist before publish` now finds out who is who in the public copy as `readback` does, with relatives and all dates. Before, it went by name and dates alone, and for every fifth person of our file it took a namesake along. So it had named only 73 of the 220 people who had lost their parents in the copy, and 6 of the 77 doubts that the copy doesn't show. Now it names 217 and 74. With our tree of 16,000 people it takes five seconds longer.
- Fewer false alarms about notes. "Son of João and his wife" gives the mother no name. *Digo* takes back the word before it. A sentence in brackets can be about the person before the brackets. An act about a father of the same name is about the father. And "Rosa, baptized on 4 May 1700, was another daughter of Ivo" says that the day is hers. In our tree eight wrong warnings are gone, and no right one.
- Two new rules: search every spelling of the name, and say where a secret stands but never repeat it. There are 79 rules now. The guide to old handwriting has more short forms, and says how seldom people married in Lent.
- The guide to public trees has a table for what you compared on each website. We had compared births, deaths, parents and places on a small site and called it right. Nobody had written down that weddings were left out, and nine of 80 were wrong, inexact or missing. It also says what to do with a date that your own tree has given up: take it off the websites too, even if nobody knows the right one. The guide also says that KleioBase can't keep a 1 January, how to enter a wedding there, and how a slow, even pace on MyHeritage ran for hours without a refusal. The guide to checking a tree now says how to keep an old date, and how to put one on hold.

## 0.3.8

- New: `archivist not-entered --gedcom TREE` names the facts that stand in your reports and not in your tree. In nine days our helpers had proved 21 dates of direct ancestors, and nobody had entered one of them. Later that day eight more facts and 40 relatives turned up in the same way. No program can find such facts in sentences, so every report now ends with a small table: one line for each date, parent, husband or wife. `archivist not-entered --table` prints the empty table.
- The command also says what differs, what waits and why, what a report rejects although the tree still has it, and what two reports disagree about. It warns when a fact doesn't fit the life of the person in the tree, such as a death before the baptism. That can be an older child of the same name. `archivist before search` shows what your reports already say about a person. `archivist before publish` asks about the facts that still wait.
- An AI agent that hadn't written the command tried to break it and found 49 faults, although 770 tests had passed. In the worst ones, lines vanished from the answer without a word. Then we compared every date and parent of a real tree with the same tree, and after that with a copy in which every line was wrong. Six more faults came out. All 55 are repaired, and each one has a test.
- Then small models filled in the table for an invented page. They told the people of one name apart. But one of them wrote the husband into the column for the date, and the answer hid the names of people of 1719 as "possibly living". Another one left out the parents of a new child. A third one wanted to give a name to a card called "Unknown". So the form now shows a wedding, a torn year and a relative. The command says how to correct a line, compares names too, asks where a new person belongs, and says which lines are in the tree already.
- A fourth [practice case](practice/README.md), about a page with three women of one name. It ends with the new table, so it shows whether a model can use the command. A small model (Claude Haiku 5.5) answered it four times and got 9 to 9½ of 10 points.
- The guide to public trees says how MyHeritage counts requests. After about 8,400 in ten hours an hour of rest brought only 70 to 100 more. So correct what is wrong first, and fill what is empty last.
- `archivist tree-check --only name-and-sex` now finds a man called Maria, and not only husbands and wives who have changed places. 22 people in our tree had the wrong sex, all from one online tree. `before publish` asks about them too.
- The guide to public trees has a new part on filling in web forms. A helper of ours wanted to close a list and clicked on an empty spot. There stood "Delete this individual". A safety check stopped the click.
- Three new rules: end every report with the table of its facts, find out where Delete stands before you click, and say what became of every line. There are 77 rules now.
- "When you are stuck" says more about second weddings, lists of witnesses, by-names that point to a parent, and acts in the wrong book.
- AI programs that use the toolkit over MCP have the new command as a tool, `archivist_not_entered`. There are 22 tools now.

## 0.3.7

- `archivist readback` now shows what to correct first: children with other parents, other husbands, wives and names, dates that can't be right on both sides, the day of a baptism as a birthday, and a limit such as "before 1700" that has lost its "before". What is missing or less exact comes after that. If the other father stands elsewhere in your file, or the same couple stands in one tree twice, it says so.
- New: `archivist readback FILE EXPORT --root PERSON` goes up both trees from one person, father with father and mother with mother, and compares only this person and the ancestors. PERSON is a record number or a full name. If the website hides this person as living, it begins with the nearest ancestors who stand in both trees. `tree-check --root` takes a name now, too.
- We tried it on three real exports from MyHeritage, two of them with about 15,000 people. Where we knew who is who, 99 of 100 pairs were right. Two faults of 0.3.6 came out and are repaired. People found no match when their name had been corrected since, or when the website had a remark in it such as "10th great-grandfather". And another father in the same place counted as another spelling of his name.
- Then an AI agent that hadn't written the program tried to break it and found 18 more faults, although all our tests passed. With father, grandfather and great-grandfather of one name it skipped a generation. An error message showed the birth dates of people who may be living. A wedding got lost with `--root` when the husband wasn't an ancestor. All 18 are repaired, and each one in the program has a test.
- New rule: a list of your changes is not a comparison with the website. After more than a thousand corrections, each one read back, 116 dates on one site still didn't fit our tree, 28 of them of direct ancestors. No list named them, because they had been wrong before the list began. There are 74 rules now.
- AI programs that use the toolkit over MCP have the comparison as a tool, `archivist_readback`. There are 21 tools now.
- The guide to public trees begins with finding all mistakes, not only the ones you know. It also says how to find out who changed a shared tree: we had written that somebody else added 108 people, and they came from a relative's own account and from an AI helper of ours.

## 0.3.6

- After `uvx`, the program printed commands that begin with `archivist`. That command doesn't exist there: `uvx` puts it in place only while it runs. The program now says what to write instead.
- Installed with Homebrew, the program could not start: its start scripts called `python3` in a folder where Homebrew creates only `python3.12`. Fixed, also for 0.3.5. If you installed it that way, run `brew update` and `brew upgrade archivist-harness`.
- Every way to install that the README names is now tried on clean computers: `uvx` on Linux, Windows and macOS, Homebrew, Docker, the bundle for Claude Desktop, the skill, and Claude Code. That is how we found the fault in the Homebrew version.
- The guide to public trees says how to link a child to parents who are already there, on Ancestry, Geneanet, KleioBase and MyHeritage.
- Count the people whom a comparison left out. Ours had passed over some 80 people whom we had added to a website by hand. 18 of them lacked newer dates. The rule "A check without warnings proves nothing" says so now.
- A wedding act that is lost in the parish book can survive as a certified copy in the marriage license file of a descendant. A file of 1822 gave us a wedding of 1706 and the parents of an ancestor, a file of 1821 a wedding of 1718. The guide to regional archives says so now.
- The guides for the Oliveira family name the parents of João Jorge of Carreiros and no longer say that Ancestry and Geneanet lack the parents of José Francisco Felício. The list of open lines has 290 people.

## 0.3.5

- The marriage license files of Coimbra begin about 1776, not 1796, and the early ones go back the furthest. The guide to regional archives corrects this. It also says to search for the whole village: three files about other couples called an ancestor of ours a brother of a man whose parents we knew. So we know his parents too.
- A wedding act that says nothing about kinship doesn't mean that there is no license file. The rule about cousins says so now.
- After you add or join people on a website, compare its number of people before and after.
- The guides for the Oliveira family name the parents of José Francisco Felício. The list of open lines has 289 people.

## 0.3.4

- Before you add somebody on a website, open the page of the child and read which parents it shows today. A list of ours named 49 ancestors who were missing from a site. 39 of them were there, under numbers that the list didn't know. The rule "Is the person in the tree already?" and the guide to public trees say so now.
- MyHeritage's form for adding a parent has no field for the wedding. The guide says where to enter it.

## 0.3.3

- New: `archivist readback FILE.ged EXPORT.ged` compares the file that you uploaded with the tree that the website gives back. It lists lost people, dates, places, parents, partners, sources and notes, and the people whom the site hides as living. With one file it prints the numbers that the site must show. With two editions of your own tree it shows what changed. It matches people by name, dates and relatives, because record numbers change. In two editions with 7,795 and 7,843 people it named the 49 new people and the one who had gone. It hasn't been tried on a real export from a website yet. `before publish` names it as the step after the upload.
- The guide to regional archives says how to search the marriage license files of Coimbra by the words in them. Priests drew the family trees of cousins there. The files gave us the date of a wedding of 1732 that two earlier searches had missed.
- "When you are stuck" has three new steps, each with how often it helped: the godparents as a test, words of kinship beside other people, and candidates that you had put aside.
- Two new rules: ask what an index covers before you search people in it, and test old candidates again after each new list. Nine rules have a new example or a better check. There are 73 now.
- After an upload, change every link that points to the old tree before you make it private. Count the values that you read back, not the pages that you saved.
- The guides for the Oliveira family link the newest copy on Ancestry and name the license files as a way forward. The list of open lines has 290 people and many better dates.

## 0.3.2

- `before publish` reads the public notes that say who "is shown here" or "is not shown here", and compares them with the people in the file. One of our own notes spoke of a mother who is shown here, but the program had left her out of the public copy.
- Five rules have a new example or a better check. An act can name the wrong mother: a wedding act very probably named the wife of a younger man of the same name. And a program that stands still in a cloud folder may be waiting for a file that hasn't been downloaded.
- The guides for the Oliveira family link the new copy on Ancestry. The list of open lines has 289 people.

## 0.3.1

- `archivist held` no longer reads the names of the folders above your vault. When the vault lay below a folder named `crops`, it said "Not here" for pictures that were there. Below a folder such as `disk2/1745`, it didn't mention pictures without a book in their name.
- `tests/awkward_names.py` runs all tests in folders whose names look like register codes, years or pages. This is how we now find such mistakes.

## 0.3.0

This version comes from two more weeks of research with several AI models. Much of it is about work that had been done already, and about facts that get lost on the way from a page to a public tree.

New programs:

- `archivist acts` keeps one list of all acts for each book and compares it with the tree. It says who fits, who is missing, and which "not found" is wrong. The next person doesn't have to open the page again. We tried it on 3,870 acts of real books. Of 80 "probable" matches that we checked by hand, 77 were right, none was wrong, and 3 stay open.
- `archivist held CODE PAGE` says whether the picture of a page is saved already, in any of your folders.
- `archivist book CODE` is the card of a book: its years, the lost years, and which picture shows leaf 86.
- `archivist same-facts OLD NEW` names every name, number and date that a shortened or translated text added.
- The MCP server has 20 tools instead of 16.

Checks that ask earlier:

- `before search` looks into act lists, saved pictures and the reservations of other people. With `--gedcom` it also names other acts that may give the parents, such as the weddings of brothers and sisters.
- `before read` compares the year you look for with the years of the book.
- `before link` shows the doubts that stand in the notes of both people.
- `before write` asks when a date goes back to one that the notes gave up, when a fact loses its source, and when another card of the same name still has the old date.
- `before publish --made-from TREE` compares a public copy with the private tree. It counts people whose parents or partner are missing, facts without their source, doubts that the copy doesn't mention, and dates that the private notes give up.
- `before publish` names place fields that say more than the place. A website had read *mas*, the Portuguese word for "but", as Massachusetts.
- Text from our own examples and empty phrases are no longer accepted as facts. A comparison of nothing no longer counts as a clean result.
- `tree-check` has 14 new tests. Four of them compare the cards of one name, and one compares each date with the notes of its own card. One wrong link no longer makes a young person count as dead.

Sharing work:

- `task claim` takes pages, such as `register:CNT14/3/7:m0010-m0040:1700-1710`, so two helpers can read one book.
- A task ends with one word: found, lead, nothing, rework, changed, blocked or stopped. `task status` shows what came out and which results still wait to be entered.
- `task expect` notes a planned run, and `task status` says when it didn't report back.

New texts:

- 28 new rules in `config/lessons.json`, now 71. About half of them name the command that checks them.
- `docs/CHECKING_A_TREE.md`: what the tree check finds, how often it was right, and odd facts that are true.
- A third practice case, about a corrected date that still stands on other cards.
- `family/OPEN_LINES.md` and `open_lines.csv`: 285 people whose parents are missing. The guides for relatives have the state of 31 December 2026 and name the lists of parish entries that volunteers have made.
- The start page has a short table of old Portuguese words that mislead: *menor* is a child, and *8bro* is October. A small model had read them wrong.
- `docs/REGIONAL_ARCHIVE_PLAYBOOKS.md`, the oldest guide, is now in the same plain words as the others.

Repaired, after a review of every program (about 40 faults, each with a test):

- The privacy check finds a private name also across a line break, HTML tags or `&nbsp;`, and it reads pages in Windows-1252 and UTF-16.
- Two programs can no longer get the same lock, and a reservation covers a file under each path that leads to it.
- `before link` stops when the dates in the tree rule the link out.
- All comparisons of names know more old spellings: *Ioam* is João, *Vrsula* is Úrsula, `Mel` is Manuel.
- Act lists that a spreadsheet program saved are read correctly, and so are years such as `1820-24` and `1820s`.
- `~` works in the vault path of an MCP configuration.
- For an option that doesn't exist, a command shows the options that it has.
- The tests also run on Windows and macOS. On Windows the printed commands now work as they stand, and a lock is no longer taken from a program that still runs.

What works differently:

- A vault made with 0.2.0 works as it is. `archivist init` on it adds the new files.
- `task release` needs `--outcome`, and `--owner` when you don't give a key. `task claim` no longer prints the key. It lies in `vault/.task_keys`.
- `before search --gedcom` stops when a record ID isn't in the tree or belongs to somebody else.
- `init` makes nothing in a folder that already holds another archive. An empty list of readings there would have said that every page may be read again.
- `archivist playbook TOPIC --section NAME` returns the whole chapter. Before, it could return only the heading.
- `.gitignore` leaves out `*.ged` files, so that nobody uploads a family tree by accident.

## 0.2.0

This version turns the mistakes of two months into rules and programs.

New programs:

- `archivist before search|read|link|write|publish` checks a risky step first and answers GO, STOP or ASK. Publishing never gets GO.
- `archivist lessons --step STEP` prints the few rules that matter for one kind of work. There are 43 of them in `config/lessons.json`, each with what went wrong and how to check.
- `archivist tree-check FILE.ged` finds probable errors: children on the wrong marriage, dates copied between relatives, impossible ages, duplicates, people who may be living.
- `archivist quote-check` compares quotations with the text typed from the page.
- The MCP server has 16 tools instead of 12.

New guides:

- `START_HERE.md`: one page for a newcomer or a small model.
- `docs/HANDWRITING_STEP_BY_STEP.md`: 15 steps, and tables of words that look alike.
- `docs/LESSONS_FROM_REAL_MISTAKES.md`: the stories, a table for "is it the same person?", and what to try when you are stuck.
- `docs/PUBLISHING_AND_CORRECTING_TREES.md`: what each website did to our file.
- `practice/`: two small test cases with an answer key, for trying out a model before you trust it.
- `family/`: how relatives can continue the Oliveira tree, in English, Portuguese and Chinese, with a list of 243 people whose parents are missing.

Corrected, because our own logs contradicted it:

- Two readers who agree about one picture are one witness. A passage they agree on is now `agreed_not_settled`. Before, it counted as settled.
- The strongest or newest model is no longer the default winner of a disagreement.
- Start with a plain gray crop. Strong local contrast is one try for pale ink, not the first step.
- "Never search a dead book twice" is gone. A search for other names or at a larger size is a new search. Three of five weddings recorded as absent were in the book.
- Percentages for confidence are replaced by words.
- Chronology checks no longer claim to be complete. In one import they flagged 322 of 566 wrong parent links.
- The figures "35% to 90%" and "about 85%", and three pictures that repeated them or gave outdated advice, are removed.

Safer files: a cut-off read of a file in a cloud folder is noticed before anything is written back, writes check the expected hash, and leases have a token.

## 0.1.1

- Scrubbed personal genealogy references across demo vaults, docs, tests, and shared visual assets while keeping neutral synthetic fixtures (`Silva / Costa`, `Sokolov`, `Chen`).
- Redesigned diagrams for instant plain-English readability and slowed animated GIF dwell pacing (5.5–7.5s per frame).

## 0.1.0

- First installable release (`archivist` unified CLI + `archivist-mcp` zero-dependency stdio MCP server).
- Exposed 12 MCP tools, 4 workflow prompts, and 4 bundled archival/protocol resources with pure Python 3.11+ stdlib (`0` required runtime dependencies).
- Packaged `pyproject.toml`, `Dockerfile` + `glama.json` (Glama inspection support), `server.json` (Official MCP Registry manifest), `SKILL.md`, `llms.txt`, `.mcpb` desktop bundle, Homebrew formula, and GitHub Actions CI.
- Retained 100% compatibility with standalone `python3 tools/*.py` template usage.
