#!/usr/bin/env python3
"""What is known about a book before somebody opens it. `archivist before search` and `before read` print these lines.

They come from the card of the book, the saved pictures and the lists of acts. They help to find a page.
None of them is a proof, and none of them stops anybody.
Pure Python 3 standard library only. Zero network calls. Changes nothing.
"""
from __future__ import annotations

from pathlib import Path
import sys
from typing import Iterable

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import acts_index as ai  # noqa: E402
import book_cards as bc  # noqa: E402
import harness_io as hio  # noqa: E402
import held_pictures as hp  # noqa: E402
import vault_lookup as vl  # noqa: E402

ACTS_SHOWN = 6
REMARKS_SHOWN = 3
LOOK_SECONDS = 5.0  # a gate must answer quickly; `archivist held` takes more time
CLEARLY_LARGER = 1.2


def before_search(files: vl.VaultFiles, code: str, years: tuple[int, int], people: list[str]) -> list[str]:
    """What is known about a register before somebody searches it."""
    cards, damaged = _cards(files.vault)
    card, option = _card_of(cards, code), vl.vault_option(files.vault)
    return [*damaged, *_on_cards(cards, code, years, option), *_saved(files.vault, code, card), *_on_lists(files.vault, code, years, people, card)]


def knows(files: vl.VaultFiles, code: str) -> bool:
    """Does the vault have a card, a list of acts or a saved picture of this book?"""
    if _card_of(_cards(files.vault)[0], code) or ai.lists_for(files.vault, code):
        return True
    return _is_name(code) and bool(hp.find(hp.look(hp.folders_for(files.vault), LOOK_SECONDS), code, None).whole)


def before_read(files: vl.VaultFiles, code: str, page: hp.Pages, image: str = "", sha: str = "") -> list[str]:
    """What is known about a page before somebody reads it."""
    cards, damaged = _cards(files.vault)
    card, named = _card_of(cards, code), _pages_in_name(code, image)
    return [
        *damaged, *_picture_file(files.vault, code, card, page, named, image, sha),
        *_leaf_and_picture(code, card, page, named, vl.vault_option(files.vault)), *_listed(files.vault, code, page),
    ]


def _named(word: str, numbers: Iterable[int]) -> str:
    """"picture 12", "pictures 12 to 14, 20"."""
    numbers = set(numbers)
    return f"{word}{'' if len(numbers) == 1 else 's'} {ai.spans(numbers)}"


def _pictures(numbers: Iterable[int]) -> str:
    return _named("picture", numbers)


# --------------------------------------------------------------------------------------
# The cards of the books
# --------------------------------------------------------------------------------------

def _cards(vault: Path) -> tuple[list[bc.Card], list[str]]:
    """The cards of the vault. A damaged file is named, but it must not stop the work."""
    try:
        return bc.all_cards(vault), []
    except ValueError as exc:
        return [], [f"The cards of the books cannot be used. {exc}"]


def _card_of(cards: list[bc.Card], code: str) -> bc.Card | None:
    return next((card for card in cards if vl.same_book(card.code, code)), None)


def _on_cards(cards: list[bc.Card], code: str, years: tuple[int, int], option: str) -> list[str]:
    """What the cards say about this book, and which other books of the parish hold acts of these years."""
    register, out = vl.Register(code), []
    asked = [card for card in cards if register.named_in(card.code)]
    for card in asked:
        if vl.same_book(card.code, code) or not card.years or card.years.meets(*years):
            out += _on_card(card, years)
    if asked and not out and not _card_of(cards, code):
        out.append(f"No book of {code} with a card covers {years[0]} to {years[1]}: {', '.join(f'{card.code} ({card.years})' for card in asked[:ACTS_SHOWN])}.")
    for card in cards:
        if card not in asked and _same_parish(card.code, code):
            out += [f"Another book of this parish, {card.code}, also holds: {text.rstrip('.')}." for text in card.also if _in_years(text, years)]
    if not asked:
        out.append(f"This book has no card yet. When you see its first and last page, note the years and the number of pictures: archivist book {hio.quoted(code)} --set years=FIRST-LAST pictures=NUMBER{option}")
    return out


def _on_card(card: bc.Card, years: tuple[int, int]) -> list[str]:
    out = []
    if card.years and not card.years.meets(*years) and not any(_in_years(text, years) for text in card.also):
        out.append(f"{card.code} covers {card.years.first} to {card.years.last}, by its card. You ask for {years[0]} to {years[1]}. Is it the right book?")
    if lost := [str(span) for span in card.lost if span.meets(*years)]:
        out.append(f"{card.code} has lost these years: {', '.join(lost)}. An act of that time is not in it. Look for later acts that name the same people, and for a copy in another archive.")
    out += [f"{card.code} also holds: {text.rstrip('.')}." for text in card.also]
    out += [f"Somebody made an index of {card.code}. Search it first: it is a second reader. It has gaps, and the page decides. {link}" for link in card.indexes]
    return out


def _in_years(text: str, years: tuple[int, int]) -> bool:
    found = vl.year_range(text)
    return bool(found) and found[0] <= years[1] and years[0] <= found[1]


def _same_parish(a: str, b: str) -> bool:
    """CNT14/3/7 and CNT14/9 begin alike."""
    x, y = vl.register_codes(a), vl.register_codes(b)
    return bool(x and y) and x[0][:2] == y[0][:2]


def _leaf_and_picture(code: str, card: bc.Card | None, page: hp.Pages, named: hp.Pages, option: str) -> list[str]:
    """Which picture and which leaf belong together, by the pairs on the card. Only a hint."""
    pictures = sorted(one for one in page | named if one[0] == "image")
    leaves = sorted(one for one in page if one[0] != "image")
    if card and card.pictures and pictures and pictures[0][1] not in card.pictures.numbers:
        return [f"{card.code} has the pictures {card.pictures}, by its card, and yours is picture {pictures[0][1]}. Is it the right book?"]
    asked = (leaves or pictures)[0]
    known, told = card.where(asked) if card else (False, "")
    if told and not (known and leaves and pictures):
        return [told]
    if known:
        first, last = card.on_pictures(asked)
        together = first - bc.STEADY <= pictures[0][1] <= last + bc.STEADY
        return [] if together else [f"{bc.page_name(asked).capitalize()} and picture {pictures[0][1]} do not fit together in this book. {told}"]
    if not pictures or not (card is None or len(card.pairs) < bc.NEEDED_PAIRS):
        return []
    leaf = bc.Pair(0, leaves[0]).written_page if leaves and leaves[0][2] else "LEAF"
    return [f"When you see the number of the leaf in the corner, note it on the card of the book. From {bc.NEEDED_PAIRS} such pairs on, the program works out where a leaf is: archivist book {hio.quoted(code)} --set pair={pictures[0][1]}:{leaf}{option}"]


# --------------------------------------------------------------------------------------
# Saved pictures
# --------------------------------------------------------------------------------------

def _is_name(code: str) -> bool:
    try:
        hp.Book(code)
    except ValueError:
        return False  # a register with a name that no file can carry
    return True


def _pages_in_name(code: str, image: str) -> hp.Pages:
    """The page names in the name of a picture file, when it carries the name of the book."""
    return hp.Book(code).pages(_with_folders(image)) or set() if image and _is_name(code) else set()


def _with_folders(image: str) -> str:
    return "/".join(Path(image).resolve().parts[-3:])


def _saved(vault: Path, code: str, card: bc.Card | None) -> list[str]:
    """Which pictures of a register are saved, in the vault and in the folders of its list."""
    if not _is_name(code):
        return []
    seen = hp.look(hp.folders_for(vault), LOOK_SECONDS)
    found = hp.find(seen, code, card)
    ask = f"archivist held{vl.vault_option(vault)} {hio.quoted(code)}"
    if books := found.books():
        out = [f"Pictures of {len(books)} books of {code} are already saved, for example of {next(iter(books))}. See which ones before you fetch a page: {ask}"]
    elif found.whole:
        numbers = f" ({_pictures(found.numbers)})" if found.numbers else ""
        out = [f"Pictures of this register are already saved: {len(found.whole)}{numbers}, for example {found.whole[0].picture.path}. Look at them before you fetch a page: {ask}"]
    else:
        out = [f"No picture of this register is saved under its name in {', '.join(map(str, seen.folders))}. Before you write that a page is missing, look in the other folders with pictures too: {ask} --also FOLDER"]
    return out + ([f"Not read, so pictures may be there: {'; '.join(seen.unread[:hp.SHOWN])}."] if seen.unread else [])


def _picture_file(vault: Path, code: str, card: bc.Card | None, page: hp.Pages, named: hp.Pages, image: str, sha: str) -> list[str]:
    """Is this file the right picture of the page, and the best one?"""
    own = Path(image)
    if not (image and own.is_file() and _is_name(code)):
        return []
    name, size, out = _with_folders(image), own.stat().st_size, []
    if vl.register_codes(code) and any(len(one) > 2 for one in vl.register_codes(name)) and not vl.share_a_code(name, code):
        out.append(f"The name of your file gives another book than {code}: {'/'.join(own.parts[-2:])}. Which one is right? A reading under the wrong book is not found again.")
    if _other_picture(named, page):
        out.append(f"The name of your file says {hp.page_name(named)}, and you say {hp.page_name(page)}. Which one is right? A reading under the wrong page is not found again.")
    seen = hp.look(hp.folders_for(vault), LOOK_SECONDS)
    found, same = hp.find(seen, code, card), {picture.path for picture in hp.same_content(seen, sha, size, LOOK_SECONDS)[0]}
    out += [
        f"The same picture is saved as {held.picture.path}, and that name says {hp.page_name(set(held.pages))}. Which page is it?"
        for held in found.whole if held.picture.path in same and not held.by_film and _other_picture(set(held.pages), page) and held.picture.path.resolve() != own.resolve()
    ]
    one = found.book.one_of(name)
    larger = [held.picture for held in found.page(page)[0] if held.picture.size > CLEARLY_LARGER * size and (not found.book.is_series or found.book.one_of(held.picture.name) == one)]
    if larger and not hp.Picture(own, name).is_part:
        best = max(larger, key=lambda picture: picture.size)
        out.append(f"A larger file of this page is saved: {best.shown()}. Yours has {hp.megabytes(size)}. Read from the larger one.")
    return out


def _other_picture(named: hp.Pages, page: hp.Pages) -> bool:
    """Both give the number of a picture, and the numbers differ."""
    ours, theirs = ({number for kind, number, _ in one if kind == "image"} for one in (named, page))
    return bool(ours and theirs) and not ours & theirs


# --------------------------------------------------------------------------------------
# Lists of acts
# --------------------------------------------------------------------------------------

def _on_lists(vault: Path, code: str, years: tuple[int, int], people: list[str], card: bc.Card | None) -> list[str]:
    """Which acts have these names, and which pages nobody has listed."""
    option, lists = vl.vault_option(vault), ai.lists_for(vault, code)
    if not lists:
        return [f"Nobody has listed the acts of this book yet. List every act on the pages that you read, and the next question finds its act there: archivist acts new {hio.quoted(code)}{option}"]
    out = []
    for acts in lists:
        pictures = card.pictures.numbers if card and card.pictures and vl.same_book(acts.book, card.code) else None
        out += _acts_with(acts, years, people, option) + [_covered(acts, years, pictures)]
    return [*out, "A list of acts is what somebody read. It helps to find an act, it is no proof: open the page before you use a name or a date from it."]


def _acts_with(acts: ai.ActList, years: tuple[int, int], people: list[str], option: str) -> list[str]:
    good, weak = ai.find(acts, people, years)
    out = [f"In the list of acts{'' if ai.in_years(act, years) else ', outside your years'}: {acts.shown(act)}.{_second_sense(people, act)}" for act in good[:ACTS_SHOWN]]
    if len(good) > ACTS_SHOWN:
        out.append(f"... and {len(good) - ACTS_SHOWN} more acts with these names: {_pictures(act.picture for act in good[ACTS_SHOWN:])}.")
    if good and ai.in_years(good[0], years):
        out.append(f"Read that page first: {ai.to_open(acts, good[0], option)}")
    out += _in_remarks(acts, years, people, {act.line for act in good})
    if weak:
        out.append(f"A first name fits, without a surname, in {hio.count(len(weak), 'more act') if good else hio.count(len(weak), 'act')} of {acts.name}: {_pictures(act.picture for act in weak)}.")
    unclear = [act for act in acts.acts if act.unclear() and ai.in_years(act, years)]
    if not good and unclear:
        out.append(f"No act in {acts.name} has these names. But in {hio.count(len(unclear), 'act')} of your years a name could not be read or is not sure: {_pictures(act.picture for act in unclear)}. Look there first.")
    return out


def _second_sense(people: list[str], act: ai.Act) -> str:
    """The act fits only when a short form is read in its rarer sense."""
    words = ai.read_otherwise([ai.written(name) for name in people], act)
    return f" {' and '.join(words)}. Compare it with sure words of the same hand." if words else ""


def _in_remarks(acts: ai.ActList, years: tuple[int, int], people: list[str], known: set[int]) -> list[str]:
    """Acts that name these people only in the remark: "widower of Joana Papoila", or a godmother. The dead husbands and wives come first."""
    keys = [ai.written(name) for name in people]
    found = [act for act in acts.acts if act.line not in known and act.mentions(keys) and not acts.recent(act)]
    found.sort(key=lambda act: (not act.widowed, not ai.in_years(act, years), act.order))
    more = [f"... and {len(found) - REMARKS_SHOWN} more remarks with these names: {_pictures(act.picture for act in found[REMARKS_SHOWN:])}."] if len(found) > REMARKS_SHOWN else []
    return [f"Named in the remark \"{act.remark}\": {acts.shown(act)}." for act in found[:REMARKS_SHOWN]] + more


def _covered(acts: ai.ActList, years: tuple[int, int], pictures: range | None) -> str:
    """Which pages are listed, which of them hold the years, and which nobody has listed."""
    if not acts.listed:
        return f"{acts.name} is still empty. Nobody has listed an act of {acts.book}."
    dated = [act.picture for act in acts.acts if act.date.known and ai.in_years(act, years)]
    left = acts.left_open(pictures)
    parts = [
        f"{acts.name} covers {_pictures(acts.listed)} of {acts.book}, with {hio.count(len(acts.acts), 'act')}",
        f"Acts of {years[0]} to {years[1]} stand on {_pictures(dated)}" if dated else f"It has no act of {years[0]} to {years[1]}",
        *([f"Nobody has listed {_pictures(left)}"] if left else []),
        *(f"{_pictures(pages.pictures).capitalize()} {'was' if len(pages.pictures) == 1 else 'were'} searched only for {acts.looked_for(pages)}" for pages in acts.searched[:3]),
        *([] if pictures else [f"The list ends with picture {acts.last}"]),
    ]
    return ". ".join(parts) + ". A name that is missing there is not missing in the book."


def _listed(vault: Path, code: str, page: hp.Pages) -> list[str]:
    """Is this page listed already? The names stay out, so that a second reading stays independent."""
    lists, option = ai.lists_for(vault, code), vl.vault_option(vault)
    lists = [acts for acts in lists if vl.same_book(acts.book, code)] or lists
    if not lists:
        return [f"There is no list of acts for this book. List every act of this page, not only the one that you need: archivist acts new {hio.quoted(code)}{option}"]
    if len(lists) > 1:
        return [f"{code} fits several lists of acts: {', '.join(acts.book for acts in lists)}. Give --register the code of one book to see whether this page is listed."]
    return [text for kind, number, _ in sorted(page) if kind == "image" for text in _on_picture(lists[0], number, option)]


def _on_picture(acts: ai.ActList, number: int, option: str) -> list[str]:
    lines = [act.line for act in acts.acts if act.picture == number]
    out = [f"Picture {number} is in the list of acts already: {hio.count(len(lines), 'act')}, {acts.name}, {_named('line', lines)}. "
           "Read the page and write your reading down before you open the list. Then compare."] if lines else []
    for pages in acts.pages:
        if number in pages.pictures and pages.state != ai.EMPTY:
            what = f"searched only for {acts.looked_for(pages)}" if pages.state == ai.SEARCHED else f"noted as \"{pages.state}\""
            out.append(f"Picture {number} was {what}{' by ' + pages.reader if pages.reader else ''} ({acts.name}:{pages.line}).")
    if number not in acts.listed:
        out.append(f"Nobody has listed the acts of picture {number}. While you are there, add a line for each act to {acts.name}. Then: archivist acts check {hio.quoted(acts.book)}{option}")
    return out
