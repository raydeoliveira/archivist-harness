#!/usr/bin/env python3
"""The ledger of disputed readings: who has read which passage, and when it is closed (schema_version: 2).

Reading the same ink again and again brings new guesses, not new facts. So:
- Each strong model family reads one picture of a passage once, without seeing the earlier reading.
- Smaller models and programs for handwriting are refused for a disputed passage (--no-strict-preflight allows them).
- After two families the passage is closed: `frozen` when they differ, `agreed_not_settled` when they agree.
  Two readers of one picture are one witness.
- Only another record settles a passage (`settle`), never another reader.
- A closed passage opens again for a newer, stronger model (frontier_advance), or for a picture in which the same word is
  wider in pixels (better_capture).
- A blind reader gets the place on the page and nothing else (`blind-packet`). Who knew the answer confirms nothing:
  such a reading is kept in `informed_readings` and never counts. Nor may the name of a passage hold a word of its reading.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import secrets
import shlex
import sys
from typing import Any, Iterable

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import book_years as by  # noqa: E402
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402
import sample_text as sx  # noqa: E402
import vault_lookup as vl  # noqa: E402

ALLOWED_ANCHOR_CLASSES = (
    "Class_H",       # External primary witness (deed, will, university matrix, probate)
    "Class_G_I",     # Collateral / flanking acts in same quire, siblings, godparents
    "Class_F",       # Volume metadata, folio stamping, official year bounds
    "Class_K",       # Arithmetic of dates and ages; the shape or number of letters alone is one more look at the picture
    "Class_E_Geom",  # Spatial geometry / bounding-box line connector alignment
)

ALLOWED_UNFREEZE_GATES = ("frontier_advance", "better_capture", "external_evidence")

STRONG_TIER = "tier_1_sota_paleography"
NOT_SAID = "not said"
OPEN = "needs_second_frontier"
CLOSED = {
    "frozen": "two model families read it differently",
    "agreed_not_settled": "two model families agree, but no other record confirms it",
    "settled_by_consensus": "two model families agree, but no other record confirms it",  # written by versions before 0.2
    "settled_by_anchor": "settled by another record",
}


def classify_model(model_id: str) -> tuple[str, str, int]:
    """Return (canonical_family, benchmark_tier, rank_score).

    Tiers:
    - tier_1_sota_paleography: top multimodal flagships (eligible for frontier passes)
    - tier_2_sub_frontier: speed/budget models (good for intake/triage, excluded from freeze votes)
    - htr_unadjudicated: OCR/HTR systems (0 frontier passes)
    - tier_3_unverified: unknown or generic model label
    """
    low = (model_id or "").strip().lower()
    if not low or low in {"unknown", "generic", "model", "ai", "auto"}:
        return "unknown", "tier_3_unverified", 0

    for htr in ("traprinq", "mccatmus", "kraken", "tesseract", "transkribus", "paddleocr", "jev"):
        if htr in low:
            return f"htr-{htr}", "htr_unadjudicated", 0

    # Family assignment
    if "gemini" in low or low == "google":
        family = "google-gemini-frontier"
    elif any(word in low for word in ("claude", "fable", "opus", "sonnet", "haiku", "anthropic")):
        family = "anthropic-claude-frontier"
    elif "gpt" in low or "o3" in low or "o4" in low or "openai" in low:
        family = "openai-gpt-frontier"
    elif "deepseek" in low:
        family = "deepseek"
    elif "qwen" in low:
        family = "qwen"
    elif "llama" in low:
        family = "meta-llama"
    elif "mistral" in low or "pixtral" in low:
        family = "mistral"
    elif "grok" in low:
        family = "xai-grok"
    else:
        return re.sub(r"[^a-z0-9-]+", "-", low).strip("-"), "tier_3_unverified", 0

    # Tier-2 sub-frontier exclusions (word-boundary check so 'mini' never matches 'gemini')
    if re.search(r"\b(?:flash|lite|mini|nano|haiku|sonnet|instant|fast|8b|7b)\b", low):
        return family, "tier_2_sub_frontier", 10

    # Explicit Tier-1 flagship generations & rough benchmark rank ordering. A newer version of a strong line stays strong.
    found = re.search(r"(?:gemini|opus|claude|gpt)[- ]?(\d{1,2}(?:[.-]\d)?)(?!\d)", low)
    version = float(found[1].replace("-", ".")) if found else 0.0
    if family == "google-gemini-frontier":
        if version >= 5 or version >= 4 and re.search(r"neon|hydrogen|ultra|pro", low):
            return family, STRONG_TIER, 45
        if version in (3.1, 3.5) or "pro" in low:
            return family, STRONG_TIER, 35
        return family, "tier_2_sub_frontier", 15

    if family == "anthropic-claude-frontier":
        if "fable" in low:
            return family, STRONG_TIER, 44
        if "opus" in low:
            return family, STRONG_TIER, 44 if version >= 5 else 38
        return family, "tier_2_sub_frontier", 15

    if family == "openai-gpt-frontier":
        if version >= 5:
            return family, STRONG_TIER, 43
        if "o3" in low and "mini" not in low:
            return family, STRONG_TIER, 37
        return family, "tier_2_sub_frontier", 15

    return family, "tier_2_sub_frontier", 15


def ledger_path(vault: Path) -> Path:
    return hio.require_vault(vault) / "Paleographic_Freeze_Ledger.json"


def load_ledger(vault: Path) -> dict[str, Any]:
    path = ledger_path(vault)
    data = hio.read_records(path, "spans", "span_id")
    if data is None:
        return {"schema_version": 2, "spans": [], "counts_by_status": {}, "total_spans": 0}
    for span in data["spans"]:
        attempts = span.get("frontier_attempts") or []
        if not isinstance(attempts, list) or not all(isinstance(a, dict) for a in attempts):
            raise ValueError(f"The readings of {span['span_id']} in {path} are damaged. Repair or restore the file before you go on.")
    data.setdefault("schema_version", 2)
    return data


def _recompute_counts(ledger: dict[str, Any]) -> dict[str, Any]:
    spans = ledger.get("spans", [])
    counts = Counter(str(s.get("status", "unknown")) for s in spans)
    ledger["total_spans"] = len(spans)
    ledger["counts_by_status"] = dict(sorted(counts.items()))
    ledger["updated_utc"] = hio.utc_stamp()
    return ledger


def save_ledger(vault: Path, ledger: dict[str, Any]) -> None:
    path = ledger_path(vault)
    with hio.file_lock(path):
        _recompute_counts(ledger)
        hio.write_json_atomic(path, ledger)


def _find_span(ledger: dict[str, Any], span_id: str) -> dict[str, Any] | None:
    for sp in ledger.get("spans", []):
        if sp.get("span_id") == span_id:
            return sp
    return None


def _full_sha(value: str, name: str = "image_sha256") -> str:
    """The hash in one spelling. `ABC...` and `abc...` are the same picture."""
    low = str(value or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", low):
        raise ValueError(f"{name} must be a full 64-character hex SHA-256 string")
    return low


def picture_hashes(span: dict[str, Any]) -> set[str]:
    """Every picture on which this passage was read or cropped, now or earlier."""
    values = [span.get("image_sha256"), *(a.get("image_sha256") for a in span.get("frontier_attempts") or [])]
    return {str(value).lower() for value in values if value}


def strong_attempts(span: dict[str, Any]) -> list[dict[str, Any]]:
    return [a for a in span.get("frontier_attempts") or [] if a.get("tier") == STRONG_TIER]


def closed_on_picture(ledger: dict[str, Any], image_sha256: str, *, leave_out: tuple[str, ...] = ()) -> list[str]:
    """IDs of the closed passages on one picture."""
    return [
        s["span_id"] for s in ledger["spans"]
        if s.get("status") in CLOSED and s.get("span_id") not in leave_out and image_sha256.lower() in picture_hashes(s)
    ]


_COUNTED = frozenset("act entry entries line lines row rows column columns page leaf folio word words".split())
_PLACE_WORDS = _COUNTED | frozenset(
    "margin half left right top bottom upper lower middle first second third fourth fifth sixth seventh eighth ninth tenth last next "
    "above below beside between under over side recto verso number in on at of the to from and near".split()
)


def neutral_scope(span: dict[str, Any]) -> str:
    """Where the passage stands on the page. Names, dates, kinds of event and earlier readings are masked."""
    text = re.sub(r"\[[^\]]*\]?|['\"“”‘’«»][^'\"“”‘’«»]{1,80}['\"“”‘’«»]", " ", str(span.get("field_scope") or ""))
    kept: list[str] = []
    for word in re.findall(r"\w+", text.lower()):
        after_place = bool(kept) and (kept[-1] in _COUNTED or kept[-1] in {"to", "and"} and kept[-2:-1] != [] and kept[-2].isdigit())
        fits = after_place and int(word) < 100 if word.isdigit() else word in _PLACE_WORDS
        if fits or kept[-1:] != ["[MASKED]"]:
            kept.append(word if fits else "[MASKED]")
    return " ".join(kept) if any(word in _PLACE_WORDS and len(word) > 3 for word in kept) else "the whole picture"


_KINDS = frozenset(
    "name surname father mother parents child son daughter groom bride husband wife widow witness godfather godmother priest date year month day age village parish "
    "baptism burial death marriage wedding birth will deed tax roll note text signature span passage reading nome apelido pai mae filho filha noivo noiva marido mulher "
    "testemunha padrinho madrinha padre data anno ano mes dia idade lugar freguesia baptismo batismo obito casamento nascimento testamento assento assinatura termo".split()
)
_NOT_TELLING = {gm.fold_word(word) for word in _PLACE_WORDS | _KINDS} | gm.PARTICLES
_YEAR = r"(?<!\d)(?:1[3-9]\d\d|20[0-4]\d)(?!\d)"


def telling_word(name: str, readings: Iterable[str], known: Iterable[str] = ()) -> str:
    """The first word or year in the name of a passage that also stands in a reading, or "".

    `known` is what every reader may know: the book and the page. A name in it gives nothing away.
    """
    def words(texts: Iterable[str]) -> set[str]:
        plain = re.sub(r"[\[\]]", "", " ".join(texts))
        return {gm.fold_word(word) for word in re.findall(r"[^\W\d_]{3,}", plain)} | set(re.findall(_YEAR, plain)) | {str(year) for year in by.years_in(plain)}

    secret = words(readings) - words(known) - _NOT_TELLING
    return next((word for word in re.findall(rf"[^\W\d_]{{3,}}|{_YEAR}", name) if word in secret or gm.fold_word(word) in secret), "")


def neutral_name(source_id: str, image_id: str, field_scope: str) -> str:
    """A name for a passage that tells only book, page and place."""
    page = [f"{kind}-{number}{side}" for kind, number, side in sorted(vl.page_names(image_id, bare=False))[:1]]
    place = neutral_scope({"field_scope": field_scope}).replace("[MASKED]", " ").split()
    place = [secrets.token_hex(2)] if place == ["the", "whole", "picture"] else place
    return "-".join([re.sub(r"[/\s]+", "-", vl.first_code(source_id)) or "passage", *page, *place])


_READER_TALK = frozenset(
    "claude chatgpt gpt gemini fable opus sonnet haiku neon flash llm ai htr ocr model models reader readers reading readings read pass passes "
    "opinion opinions consensus frontier family families tier blind high medium low confidence independent independently first second third two "
    "three both same all pixel pixels image images picture pictures crop crops scan scans enlarged enlargement zoom page and the with from that "
    "by of on in at to is was it as for a an this these gives gave give says said also result results other another again after new newer latest "
    "best strong stronger every each no not or but letter letters shape shapes stroke strokes count counts length abbreviation abbreviations "
    "ink hand handwriting scribe clerk".split()
)


def names_a_record(source_ref: str) -> bool:
    """False when a "proof" speaks only of a model, a second reading or an agreement."""
    words = re.findall(r"[^\W\d_]{2,}", source_ref.lower())
    return any(w not in _READER_TALK and not re.match(r"converge|agree|confirm|unanim|match", w) for w in words)


def readings_that_count(span: dict[str, Any], family: str, model_id: str = "") -> list[dict[str, Any]]:
    """Earlier strong readings by this model family. After a frontier_advance only the later ones count, and those of the same model."""
    opened = [u.get("attempts_before", 0) for u in span.get("unfreeze_history") or [] if u.get("gate") == "frontier_advance"]
    return [
        a for number, a in enumerate(span.get("frontier_attempts") or [])
        if a.get("tier") == STRONG_TIER and a.get("family") == family
        and (number >= max(opened, default=0) or str(a.get("model_id", "")).lower() == model_id.lower())
    ]


def _read_on(attempts: list[dict[str, Any]], image_sha256: str) -> bool:
    return any(str(a.get("image_sha256", "")).lower() == image_sha256 for a in attempts)


def check_preflight(
    vault: Path,
    *,
    span_id: str,
    image_sha256: str,
    model_id: str,
    strict_preflight: bool = True,
    require_tier1_peer: bool = False,
    other_than: tuple[str, ...] = (),
) -> dict[str, Any]:
    """May this model read this passage on this picture? `other_than` names closed passages that are not meant."""
    image_sha256 = _full_sha(image_sha256)
    family, tier, rank = classify_model(model_id)
    ledger = load_ledger(vault)
    span = _find_span(ledger, span_id)

    if strict_preflight and tier != STRONG_TIER:
        return {
            "eligible": False,
            "reason": f"Model {model_id!r} classified as {tier}; strict-preflight requires tier_1_sota_paleography.",
            "family": family,
            "tier": tier,
            "rank": rank,
        }

    if span is None:
        if closed := closed_on_picture(ledger, image_sha256, leave_out=tuple(other_than)):
            return {
                "eligible": False,
                "reason": f"{span_id} is not in the ledger, but this picture holds closed passages: {', '.join(closed)}. If you mean one of them, "
                "do not reread it. If yours is another passage, name the closed ones with other_than.",
                "family": family,
                "tier": tier,
                "closed_on_this_picture": closed,
            }
        known = any(image_sha256 in picture_hashes(s) for s in ledger["spans"])
        nothing = "" if known else (
            " The ledger knows neither this name nor this picture, so nothing was compared. `archivist before read` also finds the same page under another picture."
        )
        return {"eligible": True, "reason": f"New span eligible for initial Tier-1 reading.{nothing}", "family": family, "tier": tier, "rank": rank}

    status = span.get("status", OPEN)
    if status in CLOSED:
        return {
            "eligible": False,
            "reason": f"Span {span_id} is {status!r}; do not reread same pixels. Pivot to an external anchor or unfreeze via 3-gate rule.",
            "family": family,
            "tier": tier,
            "status": status,
        }

    attempts = strong_attempts(span)
    if _read_on(readings_that_count(span, family, model_id), image_sha256):
        return {
            "eligible": False,
            "reason": f"Family {family!r} already attempted span {span_id} on SHA-256 {image_sha256[:12]} (1-pass-per-family cap).",
            "family": family,
            "tier": tier,
            "status": status,
        }

    if require_tier1_peer and attempts and tier != STRONG_TIER:
        return {
            "eligible": False,
            "reason": f"Peer comparison requires a benchmark-comparable Tier-1 flagship model, got {tier}.",
            "family": family,
            "tier": tier,
            "status": status,
        }

    return {"eligible": True, "reason": "Eligible for clean Tier-1 reading.", "family": family, "tier": tier, "rank": rank, "status": status}


def _outside_the_book(vault: Path, reading: str, why: str, *written: str) -> dict[str, Any] | None:
    """A year outside the years of the book is refused, unless the reader says why it stands in the act."""
    book = by.of_book(vault, *written)
    years = book.misfits(reading) if book else []
    if not years:
        return None
    if not why.strip():
        raise ValueError(
            f"{book} You read {' and '.join(map(str, years))}, so the year is misread or the page belongs to another book. Read the year again, letter by letter, and "
            "compare it with the acts before and after. If the act itself names an older year, send the same command again with --outside-the-book \"WHY THIS YEAR STANDS THERE\"."
        )
    return {"years": years, "book_covers": [book.first, book.last], "why": why.strip()}


def _in_vault(vault: Path) -> str:
    return vl.vault_option(vault)


def telling_name(span: dict[str, Any], *readings: str) -> str:
    """The word in the name of a passage that stands in one of its readings, or ""."""
    known = [str(span.get(key) or "") for key in ("source_id", "image_id", "master_path")]
    return telling_word(str(span.get("span_id") or ""), [*readings, *(span.get("candidate_readings") or [])], known)


def _refuse_a_telling_name(span: dict[str, Any], new: bool, *readings: str, knew_the_answer: str) -> None:
    """Who sees the name `silva-1761` knows the answer before the first look at the picture."""
    word = telling_name(span, *readings)
    if word and new:
        raise ValueError(
            f"The name of the passage holds \"{word}\", a word of the reading, so the next reader would know the answer before looking. Name only the place on the page. "
            f"Send the same command again with --span-id {shlex.quote(neutral_name(span['source_id'], span['image_id'], span['field_scope']))}"
        )
    if word and not knew_the_answer:
        raise ValueError(
            f"The name of this passage holds \"{word}\", a word of a reading. Whoever saw the name knew the answer, and such a reading confirms nothing. Send the same command again with "
            "--knew-the-answer yes. Write no only when the reader got nothing but the picture and the request of a blind packet."
        )


def _notes(vault: Path, attempt: dict[str, Any], span_id: str) -> list[str]:
    """What the caller should know about a reading that was kept."""
    out, asked_for = [], attempt.get("asked_for", "")
    if asked_for and asked_for.lower() != attempt["model_id"].lower():
        out.append(f"You asked {asked_for}, but {attempt['model_id']} answered. The reading is kept under the model that answered.")
    if attempt["tier"] != STRONG_TIER:
        out.append("Logged outside Tier-1 adjudication (weighed_in_adjudication=false).")
    elif attempt["knew_the_answer"] == "yes":
        out.append(
            "Kept, but not counted: who knew the answer confirms nothing. For a reading that counts, prepare the request for a reader who knows nothing: "
            f"archivist paleo blind-packet{_in_vault(vault)} --span-id {shlex.quote(span_id)} --for-family FAMILY"
        )
    elif attempt["knew_the_answer"] == NOT_SAID:
        out.append("You did not say whether the reader knew the expected name or year. Add --knew-the-answer yes or no next time: a reader who knew it confirms nothing.")
    return out


def record_attempt(
    vault: Path,
    *,
    span_id: str,
    source_id: str,
    image_id: str = "folio",
    image_sha256: str,
    model_id: str,
    reading: str,
    technique: str,
    confidence_level: str,
    confidence_rationale: str,
    confidence_score: float | None = None,
    could_also_be: str = "",
    field_scope: str = "",
    master_path: str = "",
    outside_the_book: str = "",
    knew_the_answer: str = "",
    answered_by: str = "",
) -> dict[str, Any]:
    """Log one reading. The number in `confidence_score` is optional: such numbers stood at 0.9 on wrong years. Name the second candidate instead.

    `outside_the_book`: why a year stands in the act that the years of the book do not cover.
    `knew_the_answer`: "yes" when the reader had seen an earlier reading, the tree or the expected name or year.
    `answered_by`: the model that the record of the run names. It counts instead of `model_id`, the model that was asked.
    """
    if knew_the_answer not in {"", "yes", "no"}:
        raise ValueError(
            "--knew-the-answer takes yes or no. Write yes when the reader had seen an earlier reading, the tree, an index or the expected name or year. "
            "The reading is kept, but it does not count as a second reader. Otherwise write no."
        )
    sx.refuse(
        span_id=span_id, source_id=source_id, image_id=image_id, model_id=model_id, reading=reading, confidence_rationale=confidence_rationale,
        could_also_be=could_also_be, field_scope=field_scope, answered_by=answered_by, **({"outside_the_book": outside_the_book} if outside_the_book else {}),
    )
    image_sha256 = _full_sha(image_sha256)
    if confidence_level not in {"high", "medium", "low"}:
        raise ValueError("confidence_level must be one of: high, medium, low")
    if confidence_score is not None and not (0.0 <= confidence_score <= 1.0):
        raise ValueError("confidence_score must be between 0.0 and 1.0")
    if not any(k in (technique or "").lower() for k in ("crop", "clahe", "3x", "6x", "allograph", "folio")):
        raise ValueError("technique must explicitly document cropped/3x/allograph paleographic method")

    model_id, asked_for = answered_by.strip() or model_id, model_id if answered_by.strip() else ""
    family, tier, rank = classify_model(model_id)
    path = ledger_path(vault)

    with hio.file_lock(path):
        ledger = load_ledger(vault)
        span = _find_span(ledger, span_id)
        new = span is None
        closed_here = closed_on_picture(ledger, image_sha256) if new else []
        if new:
            span = {
                "span_id": span_id,
                "source_id": source_id,
                "image_id": image_id,
                "image_sha256": image_sha256,
                "master_path": master_path,
                "field_scope": field_scope,
                "status": OPEN,
                "frontier_attempts": [],
                "sub_frontier_notes": [],
                "candidate_readings": [],
                "authoritative_assessment": {},
            }
            ledger["spans"].append(span)

        if span.get("status") in CLOSED:
            raise PermissionError(f"Span {span_id} is {span['status']}; run unfreeze with valid gate first.")
        _refuse_a_telling_name(span, new, reading, could_also_be, knew_the_answer=knew_the_answer)
        places = (source_id, image_id, master_path, *(str(span.get(key) or "") for key in ("source_id", "image_id", "master_path")), span_id)
        outside = _outside_the_book(vault, reading, outside_the_book, *places)

        attempt = {
            "model_id": model_id,
            "family": family,
            "tier": tier,
            "benchmark_rank": rank,
            "image_sha256": image_sha256,
            "reading": reading.strip(),
            "technique": technique.strip(),
            "confidence_level": confidence_level,
            "confidence_score": None if confidence_score is None else round(float(confidence_score), 3),
            "could_also_be": could_also_be.strip(),
            "confidence_rationale": confidence_rationale.strip(),
            "extracted_at_utc": hio.utc_stamp(),
            "knew_the_answer": knew_the_answer or NOT_SAID,
            "weighed_in_adjudication": tier == STRONG_TIER and knew_the_answer != "yes",
        }
        if asked_for:
            attempt["asked_for"] = asked_for
        if outside:
            attempt["outside_the_book"] = outside
        notes = _notes(vault, attempt, span_id)

        if not attempt["weighed_in_adjudication"]:
            span.setdefault("sub_frontier_notes" if tier != STRONG_TIER else "informed_readings", []).append(attempt)
            _recompute_counts(ledger)
            hio.write_json_atomic(path, ledger)
            return {"span": span, "note": " ".join(notes)}

        if _read_on(readings_that_count(span, family, model_id), image_sha256):
            raise PermissionError(f"Family {family} already recorded a pass on SHA-256 {image_sha256[:12]}.")

        span.setdefault("frontier_attempts", []).append(attempt)
        if reading.strip() and reading.strip() not in span.setdefault("candidate_readings", []):
            span["candidate_readings"].append(reading.strip())

        # A later, stronger or more confident reading is not a correction. While readings differ there is no default.
        if len({r.casefold() for r in span["candidate_readings"]}) > 1:
            span["authoritative_assessment"] = {"default_reading": "", "disputed": True, "candidates": list(span["candidate_readings"])}
        elif not (span.get("authoritative_assessment") or {}).get("default_reading"):
            span["authoritative_assessment"] = {
                "default_reading": attempt["reading"],
                "disputed": False,
                "model_id": model_id,
                "confidence_level": confidence_level,
                "confidence_score": attempt["confidence_score"],
                "extracted_at_utc": attempt["extracted_at_utc"],
            }

        here = [a for a in strong_attempts(span) if str(a.get("image_sha256", "")).lower() == image_sha256]
        span["status"] = OPEN
        if len({a["family"] for a in here}) >= 2:
            differ = len({a["reading"].strip().casefold() for a in here}) > 1
            span["status"] = "frozen" if differ else "agreed_not_settled"
            span["freeze_reason"] = f"{CLOSED[span['status']].capitalize()} (picture {image_sha256[:12]}). Settle it with another record."

        _recompute_counts(ledger)
        hio.write_json_atomic(path, ledger)
        if closed_here:
            notes.append(f"This picture also holds closed passages: {', '.join(closed_here)}. If yours is one of them, this reading does not count.")
        return {"span": span, "note": " ".join(notes)} if notes else {"span": span}


def _record_command(vault: Path, span: dict[str, Any], image_sha256: str) -> str:
    """The command that logs the answer to a blind packet."""
    return (
        f"archivist paleo record-attempt{_in_vault(vault)} --span-id {shlex.quote(span['span_id'])} --source-id {shlex.quote(str(span.get('source_id') or 'CODE'))} "
        f"--image-id {shlex.quote(str(span.get('image_id') or 'folio'))} --image-sha256 {image_sha256} --model-id MODEL --answered-by MODEL --knew-the-answer YES-OR-NO "
        "--reading TEXT --technique '3x crop' --confidence-level medium --confidence-rationale TEXT --could-also-be TEXT"
    )


def generate_blind_packet(vault: Path, *, span_id: str, for_family: str) -> dict[str, Any]:
    """A request for a second reader. Only `neutral_prompt` and the picture under the name `send_as` may be sent."""
    sx.refuse(span_id=span_id, for_family=for_family)
    for_family = classify_model(for_family)[0]  # also when somebody writes `claude` or the name of a model
    ledger = load_ledger(vault)
    span = _find_span(ledger, span_id)
    if span is None:
        raise KeyError(f"Unknown span_id: {span_id}")
    if span.get("status") in CLOSED:
        raise PermissionError(f"Span {span_id} is already {span['status']}; no second-family blind pass allowed.")

    current = str(span.get("image_sha256", "")).lower()
    if _read_on(readings_that_count(span, for_family), current):
        raise PermissionError(f"Family {for_family} already ran on span {span_id} ({current[:12]}).")

    scope = neutral_scope(span)
    return {
        "neutral_prompt": (
            f"Transcribe what you see in this picture, line by line, exactly as written. Place: {scope}. "
            "Put doubtful letters in [brackets]. For each doubtful word or number write what else it could be, and compare it with "
            "3 clear words by the same hand. Write \"not stated\" where you expect something that is not there. "
            "Rate each line: high, medium or low."
        ),
        "send_as": f"passage-{secrets.token_hex(4)}.png",
        "keep_to_yourself": "Send only neutral_prompt and the picture, saved under the name in send_as. Every other field gives something away.",
        "record_with": _record_command(vault, span, current),
        "span_id": span_id,
        "for_family": for_family,
        "source_id": span.get("source_id", ""),
        "image_id": span.get("image_id", ""),
        "image_sha256": current,
        "master_path": span.get("master_path", ""),
        "blind_scope": scope,
        "field_scope_sanitized": True,
    }


def settle_by_anchor(vault: Path, *, span_id: str, anchor_class: str, reading: str, source_ref: str, notes: str = "") -> dict[str, Any]:
    """Close a passage with another record. The agreement of a second reader is refused as proof."""
    if anchor_class not in ALLOWED_ANCHOR_CLASSES:
        raise ValueError(f"anchor_class must be one of {ALLOWED_ANCHOR_CLASSES}")
    sx.refuse(span_id=span_id, reading=reading, source_ref=source_ref, notes=notes)
    if not reading.strip():
        raise ValueError("Give the reading that the other record settles.")
    if not names_a_record(source_ref):
        raise ValueError(
            f"{source_ref.strip()!r} names a reader or an agreement, not a record. Two readers of one picture are one witness. "
            "Name the other act, the dates before and after it in the book, or the sharper picture."
        )
    path = ledger_path(vault)
    with hio.file_lock(path):
        ledger = load_ledger(vault)
        span = _find_span(ledger, span_id)
        if span is None:
            raise KeyError(f"Unknown span_id: {span_id}")
        if anchor_class == "Class_H" and any(sha in source_ref.lower() for sha in picture_hashes(span)):
            raise ValueError("Class_H needs another record. This source is the picture of the passage itself.")
        if span.get("anchor_resolution"):
            span.setdefault("earlier_resolutions", []).append(span["anchor_resolution"])
        span["status"] = "settled_by_anchor"
        span["anchor_resolution"] = {
            "anchor_class": anchor_class,
            "settled_reading": reading.strip(),
            "source_ref": source_ref.strip(),
            "notes": notes.strip(),
            "settled_utc": hio.utc_stamp(),
        }
        span["authoritative_assessment"] = {"default_reading": reading.strip(), "settled_by": source_ref.strip(), "disputed": False}
        _recompute_counts(ledger)
        hio.write_json_atomic(path, ledger)
        return span


def unfreeze_span(
    vault: Path, *, span_id: str, gate: str, justification: str, new_image_sha256: str = "", word_px_before: int = 0, word_px_now: int = 0
) -> dict[str, Any]:
    """Open a closed passage for one more reading. Its earlier status and resolution stay in the history."""
    if gate not in ALLOWED_UNFREEZE_GATES:
        raise ValueError(f"gate must be one of {ALLOWED_UNFREEZE_GATES}")
    sx.refuse(span_id=span_id, justification=justification or "")
    if len((justification or "").strip()) < 10:
        raise ValueError("Provide a concrete justification explaining benchmark/capture/external grounds.")
    if gate == "external_evidence":
        raise ValueError("Another record settles a passage; it does not open it for a new reading. Use settle with the anchor class, the reading and the source, so that the proof is kept.")
    if gate == "better_capture" and not 0 < word_px_before < word_px_now:
        raise ValueError(
            "A better picture shows the same word wider in pixels. Measure one word of the passage in both pictures and give "
            "--word-px-before and --word-px-now; the second must be larger. A file with another hash can be a copy of the same picture."
        )
    path = ledger_path(vault)
    with hio.file_lock(path):
        ledger = load_ledger(vault)
        span = _find_span(ledger, span_id)
        if span is None:
            raise KeyError(f"Unknown span_id: {span_id}")
        status = span.get("status")
        if status not in CLOSED and gate != "better_capture":
            raise ValueError(f"Span {span_id} is {status}, not closed.")
        if gate == "better_capture":
            sha = _full_sha(new_image_sha256, "better_capture requires a new --new-image-sha256; it")
            if sha in picture_hashes(span):
                raise ValueError("better_capture rejects the same image SHA-256")
            span["image_sha256"] = sha
        span.setdefault("unfreeze_history", []).append({
            "gate": gate,
            "justification": justification.strip(),
            "new_image_sha256": new_image_sha256.strip().lower() or None,
            "word_px": [word_px_before, word_px_now] if gate == "better_capture" else None,
            "earlier_status": status,
            "attempts_before": len(span.get("frontier_attempts") or []),
            "unfrozen_utc": hio.utc_stamp(),
        })
        span["status"] = OPEN
        if span.get("anchor_resolution"):
            span.setdefault("earlier_resolutions", []).append(span.pop("anchor_resolution"))
        _recompute_counts(ledger)
        hio.write_json_atomic(path, ledger)
        return span


def audit_drift(vault: Path) -> dict[str, Any]:
    ledger = load_ledger(vault)
    issues: list[dict[str, str]] = []
    by_family_backlog: dict[str, list[str]] = {}
    families = ("google-gemini-frontier", "anthropic-claude-frontier", "openai-gpt-frontier")

    for sp in ledger.get("spans", []):
        sid = sp.get("span_id", "")
        status = sp.get("status", "")
        if not sp.get("source_id"):
            issues.append({"span_id": sid, "issue": "missing source_id"})
        if status == "settled_by_anchor" and not names_a_record(str((sp.get("anchor_resolution") or {}).get("source_ref", ""))):
            issues.append({"span_id": sid, "issue": "called settled, but the proof is only another reader; it needs another record"})
        if len(strong_attempts(sp)) > 1 and (word := telling_name(sp)):
            issues.append({"span_id": sid, "issue": f"the name holds \"{word}\", a word of the reading; a second reader who saw it was not blind"})
        if status == OPEN:
            tried = {a.get("family") for a in sp.get("frontier_attempts", []) if a.get("tier") == STRONG_TIER}
            for fam in families:
                if fam not in tried:
                    by_family_backlog.setdefault(fam, []).append(sid)

    return {
        "total_spans": len(ledger.get("spans", [])),
        "counts_by_status": ledger.get("counts_by_status", {}),
        "issues": issues,
        "eligible_second_frontier_by_family": {k: len(v) for k, v in by_family_backlog.items()},
    }


def _build_parser() -> argparse.ArgumentParser:
    p = hio.Parser(prog="archivist paleo", description="Disputed readings: who has read a passage, and whether it is closed (--vault PATH accepted anywhere).")
    sub = p.add_subparsers(dest="cmd", required=True)

    ck = sub.add_parser("check")
    ck.add_argument("--span-id", required=True)
    ck.add_argument("--image-sha256", required=True)
    ck.add_argument("--model", required=True)
    ck.add_argument("--strict-preflight", action=argparse.BooleanOptionalAction, default=True, help="Refuse every model that is not among the strongest readers. This is the default.")
    ck.add_argument("--require-tier1-peer", action="store_true")
    ck.add_argument("--other-than", action="append", default=[], metavar="SPAN", help="Closed passage on this picture that is not meant.")

    rec = sub.add_parser("record-attempt")
    rec.add_argument("--span-id", required=True)
    rec.add_argument("--source-id", required=True)
    rec.add_argument("--image-id", default="folio")
    rec.add_argument("--image-sha256", required=True)
    rec.add_argument("--model-id", required=True)
    rec.add_argument("--reading", required=True)
    rec.add_argument("--technique", required=True)
    rec.add_argument("--confidence-level", required=True, choices=["high", "medium", "low"])
    rec.add_argument("--confidence-rationale", required=True, help="Which letters are clear, which are not.")
    rec.add_argument("--could-also-be", default="", metavar="TEXT", help="The second candidate, for example the other year that these letters allow.")
    rec.add_argument("--confidence-score", type=float, help="Optional number from 0 to 1. It proves nothing.")
    rec.add_argument("--field-scope", default="")
    rec.add_argument("--master-path", default="")
    rec.add_argument("--outside-the-book", default="", metavar="TEXT", help="Why the act names a year that the book does not cover. Needed only when the program asks.")
    rec.add_argument("--knew-the-answer", default="", metavar="YES-OR-NO", help="yes: the reader had seen an earlier reading, the tree, an index or the expected name or year. Kept, but never counted as a second reader.")
    rec.add_argument("--answered-by", default="", metavar="MODEL", help="The model that the record of the run names, when you asked another reader. It may differ from the model you asked. Write unknown if the record does not say.")

    bp = sub.add_parser("blind-packet")
    bp.add_argument("--span-id", required=True)
    bp.add_argument("--for-family", required=True)
    bp.add_argument("--json", action="store_true")

    st = sub.add_parser("settle")
    st.add_argument("--span-id", required=True)
    st.add_argument("--anchor-class", required=True, choices=list(ALLOWED_ANCHOR_CLASSES))
    st.add_argument("--reading", required=True)
    st.add_argument("--source-ref", required=True)
    st.add_argument("--notes", default="")

    uf = sub.add_parser("unfreeze")
    uf.add_argument("--span-id", required=True)
    uf.add_argument("--gate", required=True, choices=list(ALLOWED_UNFREEZE_GATES))
    uf.add_argument("--justification", required=True)
    uf.add_argument("--new-image-sha256", default="", help="For better_capture: hash of the sharper picture.")
    uf.add_argument("--word-px-before", type=int, default=0, metavar="PIXELS", help="For better_capture: width of one word of the passage in the old picture.")
    uf.add_argument("--word-px-now", type=int, default=0, metavar="PIXELS", help="Width of the same word in the new picture.")

    ls = sub.add_parser("list")
    ls.add_argument("--status", default="")
    ls.add_argument("--eligible-for", default="")
    ls.add_argument("--limit", type=int, default=20)

    sub.add_parser("summary")
    sub.add_parser("audit-drift")
    return p


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    vault_raw, clean_argv = hio.extract_vault_arg(argv)
    args = _build_parser().parse_args(clean_argv)
    vault = Path(vault_raw).resolve()

    if args.cmd == "check":
        res = check_preflight(
            vault,
            span_id=args.span_id,
            image_sha256=args.image_sha256,
            model_id=args.model,
            strict_preflight=args.strict_preflight,
            require_tier1_peer=args.require_tier1_peer,
            other_than=tuple(args.other_than),
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res.get("eligible") else 2

    if args.cmd == "record-attempt":
        res = record_attempt(
            vault,
            span_id=args.span_id,
            source_id=args.source_id,
            image_id=args.image_id,
            image_sha256=args.image_sha256,
            model_id=args.model_id,
            reading=args.reading,
            technique=args.technique,
            confidence_level=args.confidence_level,
            confidence_score=args.confidence_score,
            confidence_rationale=args.confidence_rationale,
            could_also_be=args.could_also_be,
            field_scope=args.field_scope,
            master_path=args.master_path,
            outside_the_book=args.outside_the_book,
            knew_the_answer=args.knew_the_answer.strip().lower(),
            answered_by=args.answered_by,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "blind-packet":
        pkt = generate_blind_packet(vault, span_id=args.span_id, for_family=args.for_family)
        print(json.dumps(pkt, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "settle":
        sp = settle_by_anchor(
            vault,
            span_id=args.span_id,
            anchor_class=args.anchor_class,
            reading=args.reading,
            source_ref=args.source_ref,
            notes=args.notes,
        )
        print(json.dumps(sp, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "unfreeze":
        sp = unfreeze_span(
            vault,
            span_id=args.span_id,
            gate=args.gate,
            justification=args.justification,
            new_image_sha256=args.new_image_sha256,
            word_px_before=args.word_px_before,
            word_px_now=args.word_px_now,
        )
        print(json.dumps(sp, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "list":
        ledger = load_ledger(vault)
        out = []
        for sp in ledger.get("spans", []):
            if args.status and sp.get("status") != args.status:
                continue
            if args.eligible_for:
                tried = {a.get("family") for a in sp.get("frontier_attempts", []) if a.get("tier") == STRONG_TIER}
                if args.eligible_for in tried:
                    continue
            out.append({
                "span_id": sp.get("span_id"),
                "source_id": sp.get("source_id"),
                "status": sp.get("status"),
                "candidates": sp.get("candidate_readings", []),
            })
            if len(out) >= args.limit:
                break
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "summary":
        ledger = load_ledger(vault)
        print(json.dumps({
            "total_spans": len(ledger.get("spans", [])),
            "counts_by_status": ledger.get("counts_by_status", {}),
        }, indent=2))
        return 0

    if args.cmd == "audit-drift":
        print(json.dumps(audit_drift(vault), indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
