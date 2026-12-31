# When readings disagree: enlarge once, then stop

The way to read a page is in [Reading old handwriting, step by step](HANDWRITING_STEP_BY_STEP.md). This page is about what comes after: how to ask for a second opinion that is worth something, and when to stop asking.

The reason is simple. If you show a model the same blurred word again and again, you get new guesses. Each comes with a confident explanation. None of them is a new fact.

---

## Part A: Before the first reading

1. **Read the entries around it.** Put them in order by date. The years of the book and the neighbors decide more dates than any enlargement does.
2. **See the whole page,** then make one crop of the whole entry, from the last line of the entry above to the first line of the one below.
3. **Start with a plain gray crop at about three times the size.** If the ink is pale, try one version with more contrast. Never read from a black-and-white version. It hides which strokes are ink and which come through from the back.
   ```bash
   archivist crop crop --master primaries/CNT14_3_m0012.jpg --bbox 0.10,0.22,0.85,0.48 --scale 3.0 --enhance none --spec-out crops/CNT14_3_m0012_entry3.json
   ```
   Both paths begin inside the vault. The four numbers are the left, upper, right and lower edge, as parts of the picture. The crop lands in a temporary folder. Keep the little recipe file, not the crop. Without the Python package Pillow you get only the recipe.
4. **Find a sure example of each candidate** by the same hand. If the word could be Fontinha or Montinho, you need one certain F and one certain M.
5. **Write two lines:** what stands there, and what it means in modern spelling. Never fill a gap from the family tree.
6. **On pages with columns or lines** (some registers, Chinese clan books) follow the divider or the connecting line with your finger. A note may stand beside one man and belong to the next.

## Part B: A second opinion that counts

Passages that decide something go into a log, so that nobody starts again from zero.

1. **Ask whether the passage is closed.**
   ```bash
   archivist before read --image vault/primaries/CNT14_3_m0012.jpg --page m0012 --register CNT14/3 --model claude-opus-5-6
   ```
   0 means go on, 2 means it is closed, 3 means ask a person. It looks for the picture and also for the name of the page, because a crop has another hash than the full page.
2. **Log the first reading,** with the second candidate. The program asks for the letters that are clear and the ones that are not.
   ```bash
   archivist paleo record-attempt --help
   ```
   - `--knew-the-answer yes` when you had seen an earlier reading, the tree or the expected year. The reading is kept, but it never counts as a second reader.
   - The name of the passage tells the book, the page and the place. The program refuses a name that holds a word or a year of the reading.
   - If a table in the vault, such as `books.json`, tells the years of the book, a year outside them is refused: "This book covers 1683 to 1715. You read 1671."
3. **Make a blind packet for a second reader from another model family.** It holds the place on the page and the question, and leaves out the earlier reading.
   ```bash
   archivist paleo blind-packet --span-id PASSAGE --for-family openai-gpt-frontier
   ```
   The packet also holds the command that logs the answer. With `--answered-by` you give the model that the record of the run names. It is not always the one you asked, and only the one that answered counts.

   Read the packet yourself before you send it. The program can't know that a file name, or the way you ask, gives the answer away. Of 46 second opinions in our logs, 15 did not count because the reader had seen a hint.
4. **Stop after two families.** The program then closes the passage.

| Status | What it means |
| --- | --- |
| `frozen` | Two families read it differently. Both readings stay in the log. |
| `agreed_not_settled` | Two families agree. That is still one picture, so it is one witness. In our logs three readers agreed on 1693 where the page says 1695. |
| `settled_by_anchor` | Another record decided it. |

There is no default winner. The newest model and the most expensive one are not right by rank. Where other entries could decide between two readings, the newer one was right in one case of five and the older one in three.

Small and fast models are good at finding pages, listing dates and making tables. They can't show that an entry is absent, and the log doesn't accept them as a second opinion on a disputed word.

## Part C: What settles a passage

Leave the picture and look for another record. `archivist paleo settle --help` asks for one of these five:

| Class | What it is | Example |
| --- | --- | --- |
| `Class_H` | Another record of its own | A will, a tax roll or a student's file names the same person clearly. |
| `Class_G_I` | A related entry | The baptism of a brother or sister, or the next entry in the same book by the same hand. |
| `Class_F` | The book itself | Its first and last year, or the order of its leaves, allow only one of the two dates. |
| `Class_K` | Arithmetic | Ages or intervals that rule out one candidate. This supports a reading. Counting letters doesn't settle one. |
| `Class_E_Geom` | The layout | A divider or a connecting line shows which entry a word belongs to. |

A closed passage may be opened again in three cases only:

1. **`better_capture`:** a sharper picture. Measure one word in both pictures. It has to be wider in pixels in the new one. The same photo saved again, or enlarged, is not a new picture.
2. **`frontier_advance`:** a clearly stronger model has come out. Look at this about once a month, not every day, and let that model read each passage once.
3. **`external_evidence`:** another record. This is the same as `settle`.

An honest "open, Silva or Sousa" is a good result. The next person who finds the brother's baptism can close it in a minute.
