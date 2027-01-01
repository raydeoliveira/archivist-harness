# Evidence rules

How to keep what a page says apart from what you conclude from it. The rules are the same for a cousin with a magnifying glass, a small AI model and the strongest one.

## 1. Keep six layers apart

Never put these six things into one sentence or one field.

| Layer | What belongs in it | The mistake it prevents |
| --- | --- | --- |
| **1. Source** | Archive, book, leaf and side, image number, link, date of access, the SHA-256 of the picture (a fingerprint of the file), and whether you saved the whole page and the next one. | Taking an index line, a blog or a preview picture for the page itself. |
| **2. Literal reading** | The letters as they stand, short forms included (`Frz`, `Glz`), with doubtful letters in [brackets]. Who or which model read it, when, and from which crop. | Quietly turning `M[???] Silva` into the name you hoped for. |
| **3. Person in the entry** | The person inside that one entry, and the role: child, father, mother, groom, bride, godparent, witness, informant. | Assuming that two men of one name in one village are one man. |
| **4. Identity** | The facts that join the person in the entry to a person in your tree: husband or wife, both parents, hamlet. A godparent or a witness in common is a hint. | Joining two people of one name. |
| **5. Relationship** | The words on the page that state it, and whether they are said directly, reported, or your own conclusion. | Turning a godfather, or a hint from another tree, into a parent. |
| **6. Conclusion** | One of the words in section 2, and the next record that could prove it wrong. | Showing a jump into the 1500s with the same certainty as a birth certificate of 1890. |

`archivist before link` asks for these facts. With `--gedcom` it also [tries the link in a copy of your tree](CHECKING_A_TREE.md#before-you-add-a-link-or-join-two-records) and says what no longer fits.

Two examples of the layers getting mixed are in [Lessons from real mistakes](LESSONS_FROM_REAL_MISTAKES.md): a village that the reader expected and the page does not name, and quotations made of phrases that such entries usually have.

## 2. Words for how sure you are

Use words, not percentages. In our logs "94% confidence" stood beside a wrong year.

- **Supported:** records that you have seen prove every step.
- **Qualified:** the likely answer, with a gap or a doubtful word. Say which.
- **Hypothesis:** an idea that a record could test. It stays out of the tree.
- **Unresolved:** more than one candidate is left.
- **Contradicted:** a better record says otherwise. Keep the old claim and the reason, so that nobody proposes it again next month.

A coat of arms, a noble line or a famous cousin needs exactly the same proof as a farmer.

## 3. Searches that found nothing

Most people write down only what they found. Write down the rest as well, in `Negative_Searches.md`, in the same hour:

1. Date, and who searched.
2. Archive, book, and the first and last image you opened.
3. How: page by page at reading size, small previews, an index, or a text search.
4. What it covered, and what it did not.

A good entry looks like this:

> Baptisms 1702 to 1716, images 3 to 118, every page at full size. Looked for: children of António João and Maria Francisca, also written Antonio, Joam, Fran.ca. Images 44 and 45 are blurred. The leaves for May to August 1709 are missing. Does not rule out: a baptism in the next parish, or an entry in the book of 1717.

"0 hits" in an index means that your spelling did not match what the index has. It says nothing about the page. Three of five weddings on record as absent from a book were in it, so a search for other names or at a larger size is a new search, and worth doing. The same goes for a list of acts (`archivist acts`): it shows where to look, and a name that is missing there is not missing in the book.

Before you believe a zero, search the same place for a name that you know is there.

## 4. Living people

1. **Nothing about living people in anything public.** No names, dates, addresses, e-mail addresses, telephone numbers, photos or DNA match names in an online tree, in this repository or in a blog post. An AI model that runs online also sees what you let it read. Give it a copy of the tree without them.
2. **No death on record and born less than 110 years ago means living.** So does "no dates at all" beside somebody who may be living. When dates contradict each other, a recent one counts more than an old one.
3. **Let the program look first.** `archivist before publish --file public.ged --to ancestry.com` looks for living people, private text and internal notes. Put the names and words that must never appear in a private list: copy `Living_Shield_Config.example.json` to `living_shield_patterns.json` in your vault. Git ignores that file.
4. **Then a person looks.** The program finds patterns. It can't know that a source title names a private paper. A person reads the titles, the notes and the file names before every upload.
5. **A person decides.** An AI helper may prepare drafts and read public archives. Sending a message, paying for a copy, changing an online tree and publishing need a clear yes from the owner, each time.
