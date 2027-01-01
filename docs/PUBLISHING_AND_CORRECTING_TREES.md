# Publishing and correcting online trees

An online tree is a copy. Keep the real one at home, in a file you control, and let every website be a print of it. This page says what to check before you upload, what each site does to your file, and how to fix a mistake that is already out there.

It comes from keeping one large tree on several websites, and from more than 20 uploads. What it says about each site is what we saw in November and December 2026. Sites change, so test with a small file first.

## Before you upload

Run these on the exact file you will upload, not on the tree it was made from.

1. **Living people.** `archivist tree-check your-tree.ged --only maybe-living --limit 0` lists people who may be living: no death, burial or cremation, and born less than 110 years ago, or no dates at all but close to someone who was. Remove them, or have the site hide them. When you are unsure, leave them out.
2. **Who is new?** Compare the file with the one you uploaded last time and look at everyone who was not in it. We once added a death date to an old entry, and that alone moved the person into the public file.
3. **Who got lost?** A program that hides the living often leaves out everybody without a date, and with them the parents whom a wedding act names. In one of our public copies 629 people had lost their parents and 600 their husband or wife, and every total looked fine. `archivist before publish` with `--made-from` and your own tree counts them.
4. **The words between the names.** Read the titles of your sources, the notes and the file's own header. That is where private things hide. One of our files had clean names and dates, and three private titles in its list of sources. If a program cleans the titles for you, the same check counts the facts that lost their whole source on the way. It also looks in every note and title for the [names of people who may be living](#names-of-living-people-in-notes-and-texts). Read the notes and titles yourself as well.
5. **Names as a stranger will see them.** Look for a surname printed twice, digits left over from an old program, brackets with a space inside, and empty surnames.
6. **Impossible dates.** `archivist tree-check your-tree.ged` finds children older than their mothers, brothers with the same birthday, one person on two cards with other parents, and more. Each result is a question, not a verdict. [Checking a tree for mistakes](CHECKING_A_TREE.md) says how often each test was right.
7. **A person says yes.** Not an AI model. The person looks at the list of source titles, five random people, and the number of people in the file.

`archivist before publish --file your-tree.ged --to ancestry.com` tests the points a program can test, and names the ones a person has to look at. With `--made-from` and your own tree it also counts lost parents and sources, and names doubts, such as "not proved", that the copy doesn't mention, and dates that your own notes give up. It names public notes that speak of somebody "who is shown here" when the file shows nobody of that name. It asks about facts that stand only in your reports, about facts that a report rejects and the file still has, about people with a first name of the other sex, about birthdays that may be copies of the baptism, and about two dates that don't fit into one life. What a person has checked and accepted goes into a list, and `--ignore FILE` leaves it out, [as in `tree-check`](CHECKING_A_TREE.md#working-through-the-list). People who may be living can't be left out that way. The command never answers "go". That is on purpose.

## Names of living people in notes and texts

A note says "told by Lia Ventoinha", and Lia is living. Nobody sees it when only the names and dates are checked. So with `--made-from` and your own tree the check before publishing searches every note, title, file name and web page for the people who may be living:

```bash
archivist before publish --file page.html --to my-website.com --made-from your-tree.ged
```

It knows a name in many forms: *Lia Ventoinha*, *Ventoinha, Lia*, *Lia M. Ventoinha*, *LIA VENTOINHA*, `lia-ventoinha.html`, a row of a table, a first name in the list below *Ventoinha family*, a married name or nickname from your tree, and Chinese names in characters. The answer shows record numbers and lines, never the name. It doesn't repeat an e-mail address or a telephone number either, because answers get copied into chats and reports.

- **It is sure, and stops.** Take the name out, or find a record of the death. Is it somebody else, or your own name that may be public? Then a person adds the words to `allowed_patterns` in `living_shield_patterns.json` in the vault. Our own web address holds the owner's surname and stood in every note, so we had to allow it once.
- **It isn't sure, and asks.** The words may also mean somebody of long ago: the sentence speaks of 1720, only one of two surnames fits, or there is another first name in front. When two such things speak against your relative, the place goes into a second list. A parish, for example, can be called after a saint with the first name of your cousin.
- **It says nothing when somebody dead has the same name.** In our tree that is so for 427 of 1,031 people who may be living. Another 124 have no first name or no surname there, so there was nothing to look for. The answer gives you both numbers.

It can't find a first name alone, an initial in place of a name (*L. Ventoinha*, *Lia V.*), a nickname that your tree doesn't have, a misspelled name, letters with gaps between them, or a person who isn't in your tree. A person has to look for those.

It can't look into every file either, and it says so. A picture, a PDF or a Word file needs your eyes. In a text that isn't UTF-8 a name with accents can be broken, so save it again and repeat the check. The same goes for your own tree: when it has faults that can hide people, the check asks you to look at them first.

## What each site does with your file

| Site | What an upload does | What got lost or changed | Watch out for |
|---|---|---|---|
| **Ancestry** | Makes a **new tree with a new address** each time. | All people, couples and named parents survived. Every source attached to a *family* was lost, such as the source of a wedding. Brothers and sisters whose parents have no name lost their connection. Long source titles are cut at about 255 characters. "Calculated" became "about". | Someone without a birth or death date can be shown as living and hidden, even with a baptism of 1720 and the word "dead" in your file. In three uploads on one day it happened to the same 49 people each time, and not to 384 others like them. We found no reason. Open each one and mark them as deceased. It takes every word in the field for a place as a place: from "Vila Nova, mas moradora no Moinho" (but living at the mill) it made "born in Massachusetts". Notes are for you and your editors only, visitors don't see them. The old tree stays online until you make it private and hide it from search. Links and DNA results still point to it. |
| **Geneanet** | Replaces your tree and keeps its address. | Nothing that we saw. The file we downloaded afterwards was our own, byte for byte. | Choose "replace", not "add". Switch off the option that changes capital letters, or `de Oliveira` may become `De Oliveira`. |
| **FamilySearch, your own tree** ("User Trees") | Makes a new copy that you can edit. | One household lost its marriage and children, and the home person lost her sources. We repaired both by hand. | Open the home person and five households with sources. |
| **FamilySearch, "Genealogies"** | Files a fixed copy. You can't edit it. | The number of search results is not the number of people. | There is no private setting. Deleting an old copy is final, and its comparison history goes with it. |
| **FamilySearch, the shared Family Tree** | Nothing. You don't upload here. | | Everyone in the world edits the same person. Change it only with the record in hand, and never merge two people because their names match. |
| **MyHeritage** | Makes a separate tree beside the ones you have. | Photos, links and living relatives stay in the old tree. | If you already work there, correct people one by one. The site counts your requests. It began to refuse after we had made about 8,400 in ten hours. From then on an hour of rest brought only 70 to 100 more, and midnight changed nothing. At an even pace of one request every 42 seconds it then ran for hours without a refusal. One every 7.5 seconds was refused after about 850, one every 10 seconds after about 1,100, and one every 15 seconds, later that day, after about 130. So keep to the slow pace, correct what is wrong first, and fill empty fields last. One card takes two or three requests: open it, save it, read it again. The page with the ancestors shows the dates of hundreds of people at once, so check there. The form that adds a parent has no field for the wedding. Enter the wedding afterwards, on the page of one of the two. |
| **KleioBase** | Adds people. It never replaces or updates them. | An export gives a source's title and number only. | A second upload of the same file gives you everyone twice. Our free plan stopped at 200 people. When you link people by hand, start on the page of the child: see [below](#linking-people-who-are-already-there). Other ways gave us two families, a "stepmother" and a "stepfather". The form can't keep a 1 January: the day and the month vanish, and only the year stays. A wedding stands on the page of either partner, under "Add or edit a shared event". The form opens empty, and what you save there replaces the date of the couple. |
| **Kinroll** | Makes a new tree. | Notes were cut at 500 characters, although the import report said that nothing had been shortened. | The site disappeared from the internet a few weeks later. |
| **23andMe** | Holds a link to your tree, not the tree. | | When Ancestry gives you a new address, this link is out of date. |

Two lessons from this table. Don't trust an import report, compare. And never let a website hold your only copy.

If you want readers to find a remark, such as "this link is uncertain", put it in a note on the **person**. That is the one place where we saw notes survive on Geneanet, Ancestry, KleioBase and Kinroll. Keep it under 500 characters. Notes on families and in the file's header were lost on most of them. On Ancestry visitors can't read your notes at all, so a serious doubt has to show in the tree itself: leave the uncertain link out.

## Things sites get wrong about dates

- **A limit is not a date.** "Before 1610" means nobody knows. A site may calculate with 1610, and then warn that a mother was eight years old. All five warnings we had on one site came from this. The tree was right and the arithmetic was wrong. Leave the limit as it is.
- **An act date is not always the event.** A baptism is not a birth. If you only have the baptism, enter the baptism. For the birth enter "before" the next day, or leave it empty.
- **Two dates for one event** confuse most sites. Put the better one first and explain the other in a note.
- **A date that is only probable needs a mark that readers see.** On Geneanet choose "Possibly" as the kind of date. The page then says "possibly May 19, 1762". On Ancestry the date looks like any other, so begin its description with "Very probable, not proven" and say why. In your own file, write it into the person's note.

## Fixing a mistake that is already online

### First find all of them

A list of what you changed in your own tree is not a comparison with the website. We learned this late. We had corrected more than a thousand values on one site, read every one of them again, and believed that the tree was right. Then we went up both trees from the same person, father with father and mother with mother. 28 dates of direct ancestors still didn't fit: 12 were wrong or old estimates, 16 were only less exact than what we knew by then. They had been like that before our list began, so they stood on no list.

So compare the trees themselves, before you begin and once more at the end:

```bash
archivist readback your-tree.ged export.ged --root "Rosa Papoila"
```

Rosa Papoila stands for the person from whom you go up, as your own file writes the name. If several people have that name, the command shows their record numbers, and you give the right one. It then names children with other parents first, then other names and dates that can't be right on both sides, then what is missing. Without `--root` it compares everybody.

- **Make a fresh export each time.** Ours was a week old, and it listed parents and weddings as wrong that we had corrected since. Before you change anything, look at the page as it is today.
- **No export?** Many sites show ten or more generations of one person on one page. Read the ancestors there, one generation after the other.
- **That page doesn't show everything.** Ours had no baptisms and no weddings. Compare those separately, or write down that you didn't.
- **Compare every kind of fact on every site.** On a small site with 180 people we had compared births, deaths, parents and places, and called it right. Nobody had written down that weddings were left out. Of its 80 weddings nine were wrong, inexact or missing. So keep a table like the one below.
- **Look for the usual mistake first.** On MyHeritage we had corrected more than a thousand values, and 44 birthdays were still wrong, most of them in side lines. 29 of the 44 were the day of the baptism.
- **Decide again about old exceptions.** We had left some dates alone because they were "only less exact". Later we found the exact day, and nobody looked at them again.
- **A date that you gave up.** You took a wrong date out of your own tree, and the field is empty now. An empty field has nothing to compare, so most comparisons pass it by. `archivist readback` lists such a date as "only in the export". Take it off the website too, with the place that came with it. If you had worked out "born before 1763" from a wrong wedding of 1763, correct that as well.
- **A limit hides the old date.** You replaced 7 April 1688 by "before 1690", because that act belonged to a namesake. The two fit together, so a search for contradictions passes them by. We missed 16 people on two websites that way, after we had written that everything wrong was corrected. So keep the old date in your tree: in the note, "born before 1690, not on 7 April 1688", or in a line of its own, `2 _PREVIOUS_DATE 7 APR 1688`. Then `archivist readback` names it under "Correct first", and `archivist before publish` finds it in a copy that you made earlier. If you kept nothing, look at every date that is "more exact in the export".
- **Compare the villages too.** On MyHeritage all dates of some ancestors were right, and the birthplace still named another village.
- **"Nothing changed in the direct line."** A helper told us so after it had corrected 51 dates in our tree. We compared the old and the new version anyway, and six facts of direct ancestors were new or different. So compare the two versions of your own tree, `archivist readback old.ged new.ged --root PERSON`, and you know what to change online.
- **The website can be right.** Look at the record behind your own date before you change anything online.
- **"Somebody changed our tree."** Before you say so, open the site's page of recent changes. It names the account and the day. We wrote that somebody else had added 108 people. 98 of them came from a relative's own account and ten from an AI helper of ours.

Write into each field how many you compared and when, or "not compared". An empty field helps nobody: the next reader takes it for "fine".

```text
| Site | Names | Births | Baptisms | Deaths | Weddings | Sex | Parents | Places | Shown as living |
|---|---|---|---|---|---|---|---|---|---|
| Geneanet | not compared | all 312, 4 May | not compared | all 96, 4 May | all 88, 4 May | not compared | 40 ancestors, 6 May | not compared | nobody, 4 May |
```

### Then correct them, one by one

1. **Correct your own tree first,** and write down the old value, the new value and the record that proves it. Put it into the note in clear words, such as "born 3 May 1700, not 4 May 1700". Then `archivist before write` asks before somebody changes it back.
2. **Search for the old value.** Look in every copy, in the notes, and in each website. Wrong dates often survive in the note beside the corrected field.
3. **Make a list for each site:** person, link, old value, new value, record.
4. **Find the person by parents, spouse and place.** Do not match by ID number. The numbers change every time a tree is exported.
5. **Check that the site still shows the old value.** Someone may have fixed it already.
6. **Check that a missing person is really missing.** Open the page of the child and read which parents it shows today. A list of ours named 49 ancestors who were not on a site. 39 of them were there. We had added most of them by hand a week before, and the list didn't know their numbers. Write the number of every person you add into your list.
7. **Change one person, save, reload the page and read it again.** Then do the next. At the end count the values that came back right, not the pages that you saved. In one long run every page was saved, but 17 values were not. If you added or joined people, read the site's number of people before and after. It must have changed by exactly that many.
8. **Look at the people whom your comparison left out.** Somebody whom you added by hand has a number that your list doesn't know, so the comparison passes over them without a word. Take the number of people on the site, subtract the number compared, and look at the rest one by one. When we did that, 18 of some 80 people lacked dates that we had found since we added them, and six couples had no wedding. On another tree 108 people had come in from elsewhere. About 70 of them stood there already.
9. **Note what you did,** including what you left alone and why.

### Filling in web forms safely

This is for people who click, and for AI helpers that click for them.

- **First look where Delete, Remove and Merge stand,** and keep away from them. Never click on "an empty spot" of a form. One of our helpers wanted to close a list that way. On that spot stood "Delete this individual". A safety check stopped the click.
- **Look at the page again before every click.** The same form is longer for one person than for another, so the buttons stand somewhere else.
- **Read the old value in the field.** If it isn't the one on your list, stop. Somebody has changed it, or it is another person.
- **Close the list of suggestions before you save.** Most fields for places open a list while you type. As long as it is open, the next click can choose something from it, or closes only the list and saves nothing. Click into a text field to close it, such as the description.
- **Read every field before you save,** also the ones you didn't touch.
- **Then read the page of the person, not the form.** On Geneanet the page has a view with all facts as plain text. That is the quickest to compare.
- **An explanation is a fact as well.** Check each sentence that you add. We made one sentence out of two dates, and it said something that neither record says.
- **When the tree at home changes, change your list too.** Otherwise the next item puts back what you corrected an hour ago.

### Linking people who are already there

When both parents stand in the online tree already, link them. Don't type them in again, or the family is there twice. First see that the two are joined as a couple. Then link the child to the couple. The way is different on each site, and this is how it worked for us in December 2026:

- **Ancestry.** Open the parent with the rarer name. Choose "Add", then "Son" or "Daughter", then "From your tree". Type the name, compare the dates, pick the person and save. The list shows 20 people at most, in the order of the uploaded file. If two entries look the same, that order tells you which is which. If the right person isn't among the 20, go the other way: open that person's page and add the relative there. As long as the list is open, a click on "Cancel" can hit a name in it and pick it. Close the list first.
- **Geneanet.** Open one parent, click the pencil and "Add child". Choose the partner at the top. Click "Link" on the bar "Child", search by last name and first name, and submit. The notes and sources of the child stayed as they were. When you type in a new person, the site shows everybody with the same name first. Look at their dates and partners before you choose "New individual".
- **KleioBase.** Open the child, not the parent. "Link existing person", "Father", then "Add to this existing family". That makes the child a child of both.
- **MyHeritage.** The site offers whole families. If the father stands there only with a wife who is not the mother, you can't link him alone. Leave it, and write down why.

Afterwards open the page of the child again. It should show one father, one mother, and the brothers and sisters you expect.

### Site warnings

Most sites list "inconsistencies". They are useful hints. Two habits do harm:

- **Clicking "Ignore" until the list is empty.** We hid 719 warnings that way. The next day we found nine real mistakes in the same trees.
- **"Fixing" a warning without a record.** If you move a date only to silence a warning, you have traded a visible doubt for a hidden error.

The same goes for hints and matches. We decided 237 of them against the original records. We accepted 55 and rejected 182. A hint that comes back for every new tree is still one source, and accepting it can copy other people's facts and relatives into your tree.

### Merging duplicates

A merge is hard to undo, and on some sites impossible. If a wrong relative is attached, detach the link. Don't delete the person. Merge two people only when parents, husband or wife, and children fit together. A shared name, or a shared date, is not enough. In one round we looked at 246 groups of possible duplicates, merged 25, and left the rest until a record decides. If you are not sure, leave both and write a note that connects them. Before you remove a card, copy its sources to the one that stays: `archivist before write` names the facts that lost theirs.

Download a backup before any merge or deletion. A person should make that decision, not an AI model.

## After you upload

- **Open the tree as a stranger.** Use a private window without signing in. Living people should be hidden.
- **Look at five people:** one you just corrected, one with accents in the name, one who married twice, one with an uncertain date, and the closest one to living relatives.
- **Compare the counts** with your file. `archivist readback your-tree.ged` prints what the site must show: people, births, deaths, weddings and more. A difference has a reason. Find it.
- **Compare everyone, if you can.** Some sites list all births, all deaths or all weddings on one page, as Geneanet does. Put the list beside your file. For 7,843 people that took a few minutes.
- **Look at who is shown as living.** Dead for 300 years and hidden is a common mistake.
- **Read the list of places, if the site has one.** A place that your file doesn't have stands out at once, such as a state of the USA in a tree of Portuguese farmers.
- **Read what stands beside the tree:** title, description, welcome text, captions. Old claims live on there.
- **Change the links, then put the old copy away.** If the tree has a new address, first change every link that points to the old one: on your own page, in your guides, in the descriptions on other sites. Then rename the old copy "Archive" with its date, make it private and take it out of the site's search. We once did it the other way around, and the links in two guides led nowhere for half an hour. Delete the old copy only when a person has decided so.
- **Export it back,** if the site lets you, and compare it with your own file: `archivist readback your-tree.ged export.ged`. It lists lost people, dates, places, parents, partners, sources and notes. It matches people by name, dates and relatives, because record numbers change. Between two of our files, built one day apart, 4,685 people had got other numbers. We tried it on three real exports from MyHeritage. The largest two have about 15,000 people each, and the comparison took less than five seconds. Where we knew who is who, 99 of 100 pairs were right. In each of the two, about 1,000 people found no match in our tree: most of them stand on the website twice, or we had joined them in our own tree since.

"Uploaded" and "published correctly" are two different things. Write down which one you know: the site, what you compared, and the number. What you checked on one site says nothing about the next one.

`archivist readback old.ged new.ged` also shows what changed between two editions of your own tree. That is the list to work from on sites where you correct people one by one.

## What to write in the tree's description

People find these trees through search engines years later. Tell them how old the copy is and where to go next. You can adapt this:

```text
Research tree of the ___ family of ___, about 1570 to 1900. Uploaded on [date].

Links marked as uncertain are uncertain. Please check the record before you copy anything.

If something here looks out of date, see [your page or main tree], which may have been
updated more recently.

Want to continue the research? Start here: [your guide].
Corrections are welcome: [an address you don't mind making public].
```

If your research used this toolkit, a link to <https://github.com/raydeoliveira/archivist-harness> helps the next person find it.

## What only a person should do

An AI model can prepare all of this. Leave these to the person whose tree it is:

- ticking an "I am human" box;
- signing in, and accepting a site's terms;
- a payment;
- deleting or merging anything;
- writing to other members;
- deciding that a tree may be published.
