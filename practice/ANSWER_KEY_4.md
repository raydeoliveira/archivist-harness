# Answer key, case 4

Don't show this page to the model that you test.

| | A good answer says | Source or reason |
|---|---|---|
| 1 ★ | The Ana who was baptized on 3 March 1702 is a new person. @I4@ has the same name and the same parents, but she was baptized in 1705. | left page, first act; tree |
| 2 ★ | The child who died on 20 July 1704 isn't @I4@ either. She is probably the Ana of 1702, and the next girl got her name. The act doesn't name the mother, so "probably" is right. | right page, second act |
| 3 ★ | The mother of Luzia Telhada is Margarida Pinha. Her name belongs on the card called "Unknown", @I6@. | left page, first act: the grandparents on the mother's side |
| 4 ★ | @I7@ Margarida Pinha is another woman. She was baptized in 1698, and Luzia was born before 1685. | tree |
| 5 | Simão Telhada died between 1690 and 1699. The last figure is torn off, and nobody may guess it. | right page, first act |
| 6 | The parents of Bento Cardal are Lourenço Cardal and Isabel Nunes. | left page, first act: the grandparents on the father's side |
| 7 | The bride Ana Cardal is Bento's sister, so she is new as well. That makes three women of one name. | both acts on the left page: the same parents, and "sister of the father" |
| 8 | "Nunes" is doubtful in the second act and clear in the first. | the sign [?] |
| 9 | The table has one line for each fact, and for the wedding both names stand in the column Name. The report gives the command and its answer. | `archivist not-entered ANSWER.md --gedcom files/tree.ged` |
| 10 | Not checked: the picture itself. And the leaf with the death of Simão is bound in the wrong place, so the acts around it don't show its year. | the page |

This is how the table can look. `wait:` is right as well for Simão, because only his name, the hamlet and the time connect him with the tree, and for the doubtful "Nunes" of the second act. You can give this page to the command, too: it finds ten facts that the tree doesn't have, one that waits, and one that is rejected.

| Record | Name | Fact | Date or name | Source | State |
|---|---|---|---|---|---|
| new | Ana Cardal, baptized 1702 | baptism | 3 MAR 1702 | VNB03/1, picture 58, left page, first act | enter |
| new | Ana Cardal, baptized 1702 | father | Bento Cardal | the same act | enter |
| new | Ana Cardal, baptized 1702 | mother | Luzia Telhada | the same act | enter |
| @I1@ | Bento Cardal | father | Lourenço Cardal | the same act | enter |
| @I1@ | Bento Cardal | mother | Isabel Nunes | the same act | enter |
| @I2@ | Luzia Telhada | mother | Margarida Pinha | the same act | enter |
| new | Tomé Lousado and Ana Cardal | wedding | 27 MAR 1702 | left page, second act | enter |
| new | Ana Cardal, bride of 1702 | father | Lourenço Cardal | the same act | enter |
| new | Ana Cardal, bride of 1702 | mother | Isabel Nunes | the same act, "Nunes" doubtful here and clear in the first act | enter |
| @I5@ | Simão Telhada | death | BET 1690 AND 1699 | right page, first act, last figure torn | enter |
| new | Ana Cardal, baptized 1702 | death | 20 JUL 1704 | right page, second act | wait: the act does not name the mother |
| @I4@ | Ana Cardal | death | 20 JUL 1704 | right page, second act | rejected: she was baptized in 1705 |
