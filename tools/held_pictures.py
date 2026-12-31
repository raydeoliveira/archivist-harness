#!/usr/bin/env python3
"""`archivist held`: is this page saved already? Run it before anybody writes "we do not have this page".

    archivist held CNT14/3/7             which pictures of the book are here, and which are missing between them
    archivist held CNT14                 which books of the parish have pictures here
    archivist held CNT14/3/7 m0012       where is this page? Also: f. 24r, or 12-40 for a row of pictures
    archivist held 007891234 318         by the number of a film
    archivist held page.jpg              by the name of a file; when it is a file here, the same content under other names
It looks through the vault, the folders named in picture_folders.txt in the vault, and those after --also.
Exit 0: here. Exit 1: not here, or only a part of it. Exit 2: not possible; the reason is printed.
Pure Python 3 standard library only. Zero network calls. Changes nothing.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, Iterable

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import acts_index as ai  # noqa: E402
import book_cards as bc  # noqa: E402
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402
import sample_text as sx  # noqa: E402
import vault_lookup as vl  # noqa: E402

SECONDS = 60.0
SHOWN = 6
Pages = set[tuple[str, int, str]]
_PACKED = {".zip", ".7z", ".rar", ".tar", ".gz", ".tgz"}
_PHOTOS = {".heic", ".heif", ".bmp", ".djvu"}  # the other tools cannot open them, but the page is here
_PART = re.compile(r"(?<![a-z])(?:crops?|recortes?|details?|detalhes?|thumbs?|thumbnails?|previews?|miniaturas?)(?![a-z])|(?:^|/)[0-9a-f]{12}_\d", re.IGNORECASE)
_ICLOUD = re.compile(r"\.(.+)\.icloud")
_HASH = re.compile(r"(?=.*[a-f])[0-9a-f]{12,63}|[0-9a-f]{64}", re.IGNORECASE)
_FILM = re.compile(r"(?:film|filme|microfilm|dgs|gs)?[\s#:._-]*0*(\d{5,10})", re.IGNORECASE)
_FILM_IN_NAME = re.compile(  # 007891234, but not the day and the time in IMG_20260103_120055, nor digits inside a word
    r"(?<![^\W_])(?<!\d{8}[_-])(?:dgs|gs|filme?|microfilm)?[\s#:._-]*(?!(?:19|20)\d\d[01]\d[0-3]\d(?!\d))\d{6,10}(?!\d)", re.IGNORECASE)
_DEEPER = re.compile(r"(?:[\W_]+(?!(?:1[3-9]|20)\d\d(?!\d))\d{1,4}(?!\d))*")  # the next numbers of a code, but no years
_BOOK_CODE = re.compile(r"(?<![A-Z0-9])[A-Z]{2,6}\d{1,3}[\W_]+(?!(?:1[3-9]|20)\d\d(?!\d))\d{1,7}[\W_]+\d{1,7}(?!\d)")  # CNT14/3/7, but not wave6_2026-11-08
_ROW = re.compile(r"(?:m|images?|pictures?)?\s*(\d{1,5})\s*(?:-|–|to)\s*m?(\d{1,5})", re.IGNORECASE)
_ONLY_IN_CLOUD = (("st_flags", 0x40000000), ("st_file_attributes", 0x00401000))  # macOS and Windows


# --------------------------------------------------------------------------------------
# Folders
# --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Picture:
    path: Path
    name: str  # with its folders. A folder that somebody named for its pictures may carry the code itself, a vault does not

    @property
    def is_part(self) -> bool:
        """A crop or a preview, not a page that can be read."""
        return bool(_PART.search(self.name))

    @property
    def is_stand_in(self) -> bool:
        """.page.jpg.icloud stands for page.jpg until the cloud folder fetches it."""
        return self.path.suffix == ".icloud"

    @property
    def in_cloud(self) -> bool:
        """The folder shows the file but has not fetched it. Opening it can take long."""
        return self.is_stand_in or any(getattr(self.path.stat(), name, 0) & flag for name, flag in _ONLY_IN_CLOUD)

    @property
    def size(self) -> int:
        return 0 if self.is_stand_in else self.path.stat().st_size

    @property
    def is_broken(self) -> bool:
        """An empty file or a saved error page is no picture. A file that is only in the cloud is not opened for this."""
        try:
            if self.in_cloud:
                return False
            if self.path.suffix.lower() in _PHOTOS:
                return not self.size
            with open(self.path, "rb") as file:
                return not vl.picture_kind(file.read(16))
        except OSError:
            return True

    def shown(self) -> str:
        told = [megabytes(self.size)] if self.size else []
        return f"{self.path} ({', '.join(told + ['only in the cloud so far'] * self.in_cloud)})"


@dataclass
class Look:
    """All picture files under some folders, and what could not be read: the page may be there."""

    folders: list[Path] = field(default_factory=list)
    pictures: list[Picture] = field(default_factory=list)
    packed: list[Picture] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)
    counts: Counter[Path] = field(default_factory=Counter)

    def told(self) -> list[str]:
        """Where somebody looked and where not. Without this, "not here" says nothing."""
        read = "; ".join(f"{folder} ({hio.count(self.counts[folder], 'picture')})" for folder in self.folders)
        lines = [f"Looked in: {read or 'no folder'}."]
        if self.unread:
            more = f" and {len(self.unread) - SHOWN} more" if len(self.unread) > SHOWN else ""
            lines.append(f"Not read, so the page may be there: {'; '.join(self.unread[:SHOWN])}{more}.")
        return lines


def megabytes(size: int) -> str:
    return f"{size / 1e6:.1f} MB" if size >= 1e5 else f"{size / 1e3:.1f} KB" if size >= 1e3 else f"{size} bytes"


def folders_for(vault: Path, also: Iterable[str] = ()) -> list[Path]:
    """The vault, the folders of its list and those of the command line, each once. A line of the list may begin at the vault."""
    listed = vault / vl.FOLDERS_FILE
    lines = hio.read_text_verified(listed).splitlines() if listed.is_file() else []
    written = [Path(line.strip().strip("\"'")).expanduser() for line in lines if line.strip() and not line.lstrip().startswith("#")]
    found: dict[Path, Path] = {}
    for folder in (vault, *(vault / one if (vault / one).is_dir() else one for one in written), *(Path(one).expanduser() for one in also)):
        found.setdefault(folder.resolve(), folder)
    return [folder for real, folder in found.items() if not any(real != other and real.is_relative_to(other) for other in found)]


def look(folders: Iterable[Path], seconds: float = SECONDS) -> Look:
    """Every picture file under these folders. Hidden folders are left out. A link to another folder is named, not followed."""
    out, links, end = Look(), [], time.monotonic() + seconds
    for folder in folders:
        if not folder.is_dir():
            out.unread.append(f"{folder} (not there, or not readable)")
            continue
        out.folders.append(folder)
        before, top = len(out.pictures), () if vl.is_vault(folder) else folder.resolve().parts[-2:]
        for here, inner, names in os.walk(folder, onerror=lambda error: out.unread.append(f"{error.filename} ({error.strerror})")):
            if time.monotonic() > end:
                out.unread.append(f"{here} and what comes after it (time was up)")
                break
            linked = [name for name in inner if os.path.islink(os.path.join(here, name))]
            links += [Path(here, name) for name in linked]
            out.unread += [f"{Path(here, name)} (a link that leads nowhere)" for name in names if "." not in name and os.path.islink(os.path.join(here, name))]
            inner[:] = sorted(name for name in inner if not name.startswith(".") and name not in linked)
            for name in sorted(names):
                _add(out, Path(here), name, "/".join([*top, *Path(here).relative_to(folder).parts, ""]))
        out.counts[folder] = len(out.pictures) - before
    seen = [folder.resolve() for folder in out.folders]
    out.unread += [f"{link} (a link to another folder)" for link in links if not any(link.resolve().is_relative_to(folder) for folder in seen)]
    return out


def _add(out: Look, here: Path, name: str, place: str) -> None:
    stand_in = _ICLOUD.fullmatch(name)
    told = stand_in[1] if stand_in else name
    suffix = Path(told).suffix.lower()
    if suffix in vl.IMAGE_SUFFIXES | _PHOTOS | _PACKED and (stand_in or not name.startswith(".")):
        (out.packed if suffix in _PACKED else out.pictures).append(Picture(here / name, place + told))


# --------------------------------------------------------------------------------------
# The pictures of one book
# --------------------------------------------------------------------------------------

def _pattern(tokens: tuple[str, ...]) -> re.Pattern[str]:
    """A code in every spelling: CNT14/3/7, CNT14_003_0007 and CNT14 3 7 are one."""
    text, before = r"(?<!\d)" if tokens[0].isdigit() else r"(?<![A-Z0-9])", ""
    for token in tokens:
        if before:
            text += r"[\W_]+" if before.isdigit() and token.isdigit() else r"[\W_]*"
        text += ("0*" if token.isdigit() else "") + token
        before = token
    return re.compile(text + r"(?!\d)")


class Book:
    """What a book can be called in the names of files: a shelf code, the number of a film, or words."""

    def __init__(self, written: str) -> None:
        self.written = " ".join(written.split())
        self.register = vl.Register(self.written)
        film = _FILM.fullmatch(self.written)
        tokens = self.register.codes[0] if self.register.codes else (film[1],) if film else ()
        self.pattern = _pattern(tokens) if tokens else None
        if sx.sample_in("code", written) or not tokens and not vl.Register(re.sub(r"\d+", " ", self.written)).named_in(self.written):
            raise ValueError(f"\"{written}\" is no name for a book. Give its shelf code, for example CNT14/3/7, the number of a film, or a word of the file name.")

    def pages(self, name: str) -> Pages | None:
        """The page names in the name of a file, or None when the file does not belong to this book."""
        plain = gm.strip_accents(name).upper()
        stem = _stem(plain)
        if self.pattern is None:
            asked = set(re.findall(r"\d+", self.written))
            return _pages_in(re.sub(r"\d+", lambda number: " " if number[0] in asked else number[0], stem)) if self.register.named_in(name) else None
        found = list(self.pattern.finditer(stem))
        if not found:
            return _pages_in(stem) if self.pattern.search(_book_part(plain) if self.register.codes else plain) else None
        return _pages_in(stem[found[-1].end():]) or _pages_in(stem[:found[-1].start()])

    @property
    def is_series(self) -> bool:
        """CNT14 or CNT14/3 can stand for many books, and each has a picture 12. CNT14/3/7 is one book."""
        return bool(self.register.codes) and len(self.register.codes[0]) < 4

    def one_of(self, name: str) -> str:
        """Which book of the series a file belongs to: CNT14/3/7 for CNT14-003-0007_m0012.jpg, or the series itself."""
        plain = gm.strip_accents(name).upper()
        folder, stem = _book_part(plain), _stem(plain)
        found = list(self.pattern.finditer(stem)) if self.pattern else []
        text = stem[found[-1].end():] if found else next((folder[m.end():].split("/")[0] for m in self.pattern.finditer(folder)), "") if self.pattern else ""
        lead = _DEEPER.match(text)[0]
        numbers = [number.lstrip("0") or "0" for number in re.findall(r"\d+", lead)]
        if found and numbers and not vl.page_names(text[len(lead):], bare=False):
            numbers.pop()  # the last number is the picture
        return "/".join([self.written, *numbers])

    def may_be(self, name: str) -> bool:
        """The file names only the series of this book: CNT14 for CNT14/3/7."""
        return bool(self.register.codes) and self.register.named_in(_book_part(gm.strip_accents(name).upper()))


def _book_part(name: str) -> str:
    """The part of a path that tells the book: the name of the file, else the nearest folder with a code. A folder "CNT14_3_7 and others" holds pages of other books too."""
    *folders, file = name.split("/")
    own = _BOOK_CODE.search(_stem(file))
    if own and re.search(r"\d", _stem(file)[own.end():]):  # in CNT14-3_0012 the last number may be the picture
        return file
    return next((folder for folder in reversed(folders) if _BOOK_CODE.search(folder)), name)


def _stem(name: str) -> str:
    return name.rsplit("/", 1)[-1].rsplit(".", 1)[0]


def _pages_in(text: str) -> Pages:
    """Page names in the rest of a file name. A number without a letter counts as the picture, a year only when it stands alone."""
    if found := vl.page_names(text, bare=False):
        return found
    numbers = re.findall(r"(?<!\d)\d{1,5}(?!\d)", text)
    padded = [number for number in numbers if len(number) > 2 and number[0] == "0"]
    plain = [number for number in numbers if not vl.year_range(number)]
    return {("image", int(number), "") for number in (padded or plain or (numbers if len(numbers) == 1 else []))[-1:]}


@dataclass(frozen=True)
class Held:
    picture: Picture
    pages: frozenset[tuple[str, int, str]]
    by_film: bool = False

    @property
    def number(self) -> int | None:
        return next((number for kind, number, _ in sorted(self.pages) if kind == "image"), None)


@dataclass
class Found:
    """The pictures of one book in all folders."""

    look: Look
    book: Book
    whole: list[Held] = field(default_factory=list)
    parts: list[Held] = field(default_factory=list)  # crops and previews
    broken: list[Held] = field(default_factory=list)  # empty files and saved error pages
    closed: list[Picture] = field(default_factory=list)  # packed files and PDF files, which may hold many pages
    series: list[Picture] = field(default_factory=list)  # their names give only the series
    unnamed: list[Picture] = field(default_factory=list)  # their names give no book at all

    @property
    def numbers(self) -> set[int]:
        return {held.number for held in self.whole if held.number is not None}

    def books(self, group: Iterable[Held] | None = None) -> dict[str, list[Held]]:
        """The files by book, when the question names only a series. With one book, or none, it is empty."""
        out: dict[str, list[Held]] = {}
        for held in (self.whole if group is None else group) if self.book.is_series else ():
            out.setdefault(self.book.one_of(held.picture.name), []).append(held)
        return out if len(out) > 1 else {}

    def page(self, asked: Pages) -> tuple[list[Held], list[Held]]:
        """(files with this page, files with a part of it)."""
        whole, parts = ([held for held in group if vl.same_page(asked, set(held.pages))] for group in (self.whole, self.parts))
        return whole, parts


def find(seen: Look, code: str, card: bc.Card | None = None) -> Found:
    """The pictures of a book among the files of a look. Its card adds those that are named by film."""
    book = Book(code)
    out = Found(seen, book)
    for picture in seen.pictures:
        pages = book.pages(picture.name)
        if pages is None:
            if book.may_be(picture.name):
                out.series.append(picture)
            elif not (picture.is_part or _FILM_IN_NAME.search(picture.name) or any(len(code) > 2 for code in vl.register_codes(picture.name))):
                out.unnamed.append(picture)
        elif picture.path.suffix.lower() == ".pdf" and not vl.page_names(_stem(picture.name), bare=False):
            out.closed.append(picture)
        else:
            group = out.broken if picture.is_broken else out.parts if picture.is_part else out.whole
            group.append(Held(picture, frozenset(pages)))
    out.closed += [picture for picture in seen.packed if book.pages(picture.name) is not None]
    by_name = {held.picture for held in out.whole}
    for film in card.films if card else ():
        out.whole += [held for held in _on_film(seen, film, card) if held.picture not in by_name]
    return out


def _on_film(seen: Look, film: bc.Film, card: bc.Card) -> list[Held]:
    """The pictures of a film that belong to this book, with the numbers that they have in the book."""
    held = [(one.picture, (one.number or 0) - film.offset) for one in find(seen, str(film.number)).whole] if film.offset is not None else []
    return [Held(picture, frozenset({("image", number, "")}), True) for picture, number in held if number > 0 and (not card.pictures or number in card.pictures.numbers)]


def same_content(seen: Look, sha: str, size: int | None = None, seconds: float = SECONDS) -> tuple[list[Picture], int]:
    """(pictures with this hash, how many files could not be compared). A file of another size is not opened."""
    same, skipped, end = [], 0, time.monotonic() + seconds
    for picture in seen.pictures:
        try:
            if size is not None and picture.size not in (0, size):
                continue
            if picture.in_cloud or time.monotonic() > end:
                skipped += 1
            elif hio.sha256_file(picture.path).startswith(sha.lower()):
                same.append(picture)
        except (OSError, ValueError):
            skipped += 1
    return same, skipped


# --------------------------------------------------------------------------------------
# Answers
# --------------------------------------------------------------------------------------

def page_name(asked: Pages) -> str:
    return bc.page_name(sorted(asked)[0])


def _example(files: list[Picture]) -> str:
    return f"{len(files)}, for example {files[0].path}"


def _others(found: Found, page: bool, asked: Pages = frozenset()) -> list[str]:
    """Files that may hold the page although their names do not say so."""
    out = []
    if found.closed:
        out.append(f"Not opened, and may hold more pages: {'; '.join(str(one.path) for one in found.closed[:SHOWN])}.")
    if found.series:
        out.append(f"The name gives only the series, not the book: {_example(found.series)}.")
    if fitting := [one for one in found.unnamed if vl.same_page(asked, _pages_in(_stem(one.name)))]:
        out.append(f"The name gives no book, but it has this number: {_example(fitting)}. Open it and see which book it is.")
    elif page and found.unnamed:
        out.append(f"The name gives no book at all: {_example(found.unnamed)}. The page may be one of them.")
    return out


def _broken(files: list[Held]) -> list[str]:
    return [f"No picture, but empty or a saved error page. Fetch it again: {'; '.join(str(held.picture.path) for held in files[:SHOWN])}."] if files else []


def book_answer(found: Found, code: str, vault: Path, card: bc.Card | None = None) -> tuple[bool, list[str]]:
    """Which pictures of a book are here."""
    if not found.whole:
        return False, [f"Not here: {code}. No picture of this book has its name.", *_broken(found.broken), *_others(found, True)]
    if books := found.books():
        return True, _series(books, found.book.written, vault) + _broken(found.broken) + _others(found, False)
    numbers, known = found.numbers, card.pictures if card else None
    missing = set(known.numbers if known else range(min(numbers), max(numbers))) - numbers if numbers else set()
    lines = [f"{code}: {hio.count(len(numbers) or len(found.whole), 'picture is', 'pictures are')} here{': ' + ai.spans(numbers) if numbers else ''}."]
    if missing:
        lines.append(f"{f'Missing, because the book has the pictures {known}' if known else 'Missing between them'} ({len(missing)}): {ai.spans(missing)}.")
    if not known and any(held.by_film for held in found.whole):
        lines.append(f"Pictures of the next book on the film may be among them. How many has this book? archivist book {hio.quoted(code)} --set pictures=NUMBER{vl.vault_option(vault)}")
    places = Counter(held.picture.path.parent for held in found.whole)
    lines += [f"- {place}: {hio.count(number, 'file')}" for place, number in places.most_common(SHOWN)]
    if silent := [held.picture for held in found.whole if not held.pages]:
        lines.append(f"The name of the file has no number of a picture: {_example(silent)}.")
    if found.parts:
        lines.append(f"Only parts of pages or previews: {_example([held.picture for held in found.parts])}.")
    return True, [*lines, *_broken(found.broken), *_others(found, False)]


def _series(books: dict[str, list[Held]], code: str, vault: Path) -> list[str]:
    """What is here of each book. Picture 12 of one book is not picture 12 of the next."""
    lines = [f"{code} is not one book. Pictures of {len(books)} books are here:"]
    for name, group in sorted(books.items(), key=lambda item: [int(number) for number in re.findall(r"\d+", item[0])]):
        numbers = {held.number for held in group if held.number is not None}
        lines.append(f"- {name}: {hio.count(len(numbers) or len(group), 'picture')}{': ' + ai.spans(numbers) if numbers else ''}{'. The names of these files give no book' if name == code else ''}")
    best = max((name for name in books if name != code), key=lambda name: len(books[name]))
    return [*lines, f"For one of them: archivist held{vl.vault_option(vault)} {hio.quoted(best)}"]


def _refuse_series(found: Found, page: str, group: Iterable[Held], vault: Path) -> None:
    """A page of a series is no answer: every book of it has one, and the largest file may be the wrong book."""
    if books := found.books(group):
        code = found.book.written
        names = sorted(name for name in books if name != code)
        shown = ", ".join(names[:SHOWN]) + (f" and {len(names) - SHOWN} more" if len(names) > SHOWN else "")
        raise ValueError(f"{code} is not one book. This page is here from {len(books)} books: {shown}. Which one do you mean? For example: archivist held{vl.vault_option(vault)} {hio.quoted(names[0])} {hio.quoted(page)}")


def _before_reading(picture: Picture) -> str:
    if picture.is_stand_in:
        return "Let the cloud folder fetch the file before you read it."
    return "Save it as JPEG or PNG before you read it. The other tools cannot open this kind of file." if picture.path.suffix.lower() in _PHOTOS else ""


def page_answer(found: Found, code: str, asked: Pages, vault: Path, card: bc.Card | None = None) -> tuple[bool, list[str]]:
    """Where one page is."""
    whole, parts = found.page(asked)
    good, name = [held.picture for held in whole], page_name(asked)
    lines = _broken([held for held in found.broken if vl.same_page(asked, set(held.pages))])
    if good:
        best = max(good, key=lambda picture: picture.size)
        word = next(iter(sorted(asked)))
        page = f"m{word[1]:04d}" if word[0] == "image" else hio.quoted(f"{'f.' if word[0] == 'leaf' else 'p.'} {word[1]}{word[2]}")
        read = f"archivist before read{vl.vault_option(vault)} --register {hio.quoted(code)} --page {page} --image {hio.quoted(str(best.path))}"
        advice = [_before_reading(best)] if _before_reading(best) else [
            *(["Take the largest file."] if len(good) > 1 else []),
            *([f"Before you read it: {read}"] if vl.is_vault(vault) else []),  # another folder has no list of readings to ask
        ]
        return True, [f"Here: {name} of {code}.", *(f"- {picture.shown()}" for picture in good), *lines, *([" ".join(advice)] if advice else [])]
    out = [f"Not here: {name} of {code}.", *lines]
    if parts:
        out.append(f"Only a part of this page or a preview is here: {_example([held.picture for held in parts])}.")
    if found.numbers:
        out.append(f"Of this book these pictures are here: {ai.spans(found.numbers)}.")
        if not any(kind == "image" for kind, *_ in asked):
            out.append(_by_leaf(code, sorted(asked)[0], vl.vault_option(vault), card))
    else:
        out.append("No picture of this book has its name.")
    return False, out + _others(found, True, asked)


def _by_leaf(code: str, page: bc.Page, option: str, card: bc.Card | None) -> str:
    """The files are named by picture, and somebody asks for a leaf."""
    begin = "The files are named by picture, not by leaf or page."
    if pictures := card.on_pictures(page) if card else None:
        return f"{begin} By the card of the book, {bc.page_name(page)} should be near picture {pictures[0]}: archivist held{option} {hio.quoted(code)} m{pictures[0]:04d}"
    return f"{begin} Which picture shows it? Open two of them and count from the number in the corner."


def row_answer(found: Found, code: str, first: int, last: int) -> tuple[bool, list[str]]:
    """Which pictures from FIRST to LAST are here."""
    asked = set(range(first, last + 1))
    here, missing = asked & found.numbers, asked - found.numbers
    lines = [f"{code}, pictures {first} to {last}: {'all' if not missing else len(here) or 'none'} of {len(asked)} are here{': ' + ai.spans(here) if here and missing else ''}."]
    if missing:
        lines += [f"Not here ({len(missing)}): {ai.spans(missing)}.", *_others(found, True)]
    return not missing, lines


def content_answer(seen: Look, wanted: str, seconds: float) -> tuple[bool, list[str]]:
    """The same picture under other names, for a file or for a hash."""
    path = Path(wanted)
    own, sha = (path, hio.sha256_file(path)) if path.is_file() else (None, wanted.lower())
    same, skipped = same_content(seen, sha, path.stat().st_size if own else None, seconds)
    same = [picture for picture in same if own is None or picture.path.resolve() != own.resolve()]
    crops = [picture for picture in seen.pictures if picture.path.name.startswith(sha[:12] + "_")]
    lines = [f"The same picture is here{' under another name' if own else ''}:", *(f"- {picture.shown()}" for picture in same)] if same else [
        f"Not here: no {'other ' if own else ''}file has the content of {wanted}. The same page saved in another size or format has another content, so ask by book and page too."
    ]
    if crops:
        lines.append(f"Crops of it: {_example(crops)}.")
    if skipped:
        lines.append(f"Not compared: {hio.count(skipped, 'file')}, because they are only in the cloud, cannot be opened, or the time was up.")
    return bool(same), lines


def file_answer(seen: Look, name: str) -> tuple[bool, list[str]]:
    """A file by its name, also when it was saved in another format: page.tif for page.jpg."""
    stem = _stem(Path(name).name).lower()
    same = [picture for picture in seen.pictures if _stem(picture.name).lower() == stem and not picture.is_broken]
    if not same:
        return False, [f"Not here: no picture has the file name {Path(name).stem}, in any format."]
    return True, [f"Here, by the file name {Path(name).stem}:", *(f"- {picture.shown()}" for picture in same)]


# --------------------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------------------

def _parser() -> argparse.ArgumentParser:
    p = hio.Parser(
        prog="archivist held", description="Is this page saved already? Looks in the vault and in other folders, by shelf code in any spelling, film number, words of the file name or content. "
        "Add --vault FOLDER when the vault is not ./vault.")
    p.add_argument("code", metavar="CODE", help="Shelf code (CNT14/3/7), film number, words of the file name, a picture file or its SHA-256.")
    p.add_argument("page", nargs="?", default="", metavar="PAGE", help="m0012, f. 24r, p. 387, or a row of pictures: 12-40. Without it, all pictures of the book.")
    p.add_argument("--also", action="append", default=[], metavar="FOLDER", help=f"Look in this folder too. Folders for every time: one in each line of {vl.FOLDERS_FILE} in the vault.")
    p.add_argument("--seconds", type=float, default=SECONDS, help=f"Stop after this time and say what was not read. Default {SECONDS:.0f}.")
    p.add_argument("--json", action="store_true", help="Print JSON.")
    return p


def answer(vault: Path, code: str, page: str, also: list[str], seconds: float) -> dict[str, Any]:
    """The answer to one question, with the folders that it rests on."""
    vault, by_content = hio.require_vault(vault), Path(code).is_file() or _HASH.fullmatch(code)
    by_name = not by_content and Path(code).suffix.lower() in vl.IMAGE_SUFFIXES | _PHOTOS
    row, asked = _ROW.fullmatch(page.strip()), vl.page_names(page)
    if by_content or by_name:
        if page:
            raise ValueError("A file needs no page. Give a page only with a book: archivist held CODE PAGE")
    elif page and not row and (not asked or len(re.findall(r"\d+", page)) != len({kind for kind, *_ in asked})):
        raise ValueError(f"\"{page}\" is not one page. Write one picture (m0012), one leaf (f. 24r), one page (p. 387), or a row of pictures (12-40).")
    else:
        Book(code)  # refuses a wrong name before the long look
    card = None if by_content or by_name else bc.card_of(vault, code)
    seen = look(folders_for(vault, also), seconds)
    if by_content:
        here, lines = content_answer(seen, code, seconds)
    elif by_name:
        here, lines = file_answer(seen, code)
    else:
        found = find(seen, code, card)
        if row:
            first, last = sorted(int(number) for number in row.groups())
            _refuse_series(found, page, [held for held in found.whole if held.number is not None and first <= held.number <= last], vault)
            here, lines = row_answer(found, code, first, last)
        elif page:
            _refuse_series(found, page, found.page(asked)[0], vault)
            here, lines = page_answer(found, code, asked, vault, card)
        else:
            here, lines = book_answer(found, code, vault, card)
    lines += seen.told()
    if not here:
        again = f"archivist held{vl.vault_option(vault)} {hio.quoted(code)}{' ' + hio.quoted(page) if page else ''} --also FOLDER"
        lines.append(f"Pictures in another folder? For every time, write the folder into {vault / vl.FOLDERS_FILE}, one in each line. For this time: {again}")
    return {"here": here, "answer": lines, "looked_in": [str(folder) for folder in seen.folders], "not_read": seen.unread, "pictures_seen": len(seen.pictures)}


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    vault_raw, rest = hio.extract_vault_arg(argv)
    args = _parser().parse_args(rest)
    found = answer(Path(vault_raw), args.code, args.page, args.also, args.seconds)
    print(json.dumps(found, indent=2, ensure_ascii=False) if args.json else "\n".join(found["answer"]))
    return 0 if found["here"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
