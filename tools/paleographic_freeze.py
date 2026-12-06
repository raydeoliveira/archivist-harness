#!/usr/bin/env python3
"""Two-Frontier-Model Paleographic Freeze Gate (schema_version: 2).

Prevents infinite LLM ink flip-flopping ('model roulette') and sub-frontier tie
dilution across disputed primary manuscripts:
- Caps attempts at 1 clean blind read per distinct Tier-1 frontier model family per SHA-256.
- Blocks sub-frontier (Flash, Haiku, Sonnet, Mini, local) & standalone HTR models from
  weighing down or tie-diluting Tier-1 flagship readings (--strict-preflight).
- Auto-freezes unresolved spans after >= 2 distinct Tier-1 families read the same image.
- Sanitizes blind packets so prior model guesses never leak into second-family prompts.
- Restricts unfreezing strictly to frontier_advance, better_capture (new SHA-256), or external_evidence.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import harness_io as hio  # noqa: E402

ALLOWED_ANCHOR_CLASSES = (
    "Class_H",       # External primary witness (deed, will, university matrix, probate)
    "Class_G_I",     # Collateral / flanking acts in same quire, siblings, godparents
    "Class_F",       # Volume metadata, folio stamping, official year bounds
    "Class_K",       # Chronological arithmetic & same-scribe letter-count checks
    "Class_E_Geom",  # Spatial geometry / bounding-box line connector alignment
)

ALLOWED_UNFREEZE_GATES = ("frontier_advance", "better_capture", "external_evidence")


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
    if "gemini" in low:
        family = "google-gemini-frontier"
    elif "claude" in low or "opus" in low or "sonnet" in low or "haiku" in low:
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

    # Explicit Tier-1 flagship generations & rough benchmark rank ordering
    if family == "google-gemini-frontier":
        if "4" in low and ("neon" in low or "hydrogen" in low or "ultra" in low or "pro" in low):
            return family, "tier_1_sota_paleography", 45
        if "3.5" in low or "3.1" in low or "pro" in low:
            return family, "tier_1_sota_paleography", 35
        return family, "tier_2_sub_frontier", 15

    if family == "anthropic-claude-frontier":
        if "opus" in low:
            if "5.5" in low or "5" in low:
                return family, "tier_1_sota_paleography", 44
            return family, "tier_1_sota_paleography", 38
        return family, "tier_2_sub_frontier", 15

    if family == "openai-gpt-frontier":
        if re.search(r"gpt-[567]", low) and "mini" not in low and "nano" not in low:
            return family, "tier_1_sota_paleography", 43
        if "o3" in low and "mini" not in low:
            return family, "tier_1_sota_paleography", 37
        return family, "tier_2_sub_frontier", 15

    return family, "tier_2_sub_frontier", 15


def _ledger_path(vault: Path) -> Path:
    return vault / "Paleographic_Freeze_Ledger.json"


def load_ledger(vault: Path) -> dict[str, Any]:
    path = _ledger_path(vault)
    if not path.exists():
        return {"schema_version": 2, "spans": [], "counts_by_status": {}, "total_spans": 0}
    data = hio.read_json(path, {})
    data.setdefault("schema_version", 2)
    data.setdefault("spans", [])
    return data


def _recompute_counts(ledger: dict[str, Any]) -> dict[str, Any]:
    spans = ledger.get("spans", [])
    counts = Counter(str(s.get("status", "unknown")) for s in spans)
    ledger["total_spans"] = len(spans)
    ledger["counts_by_status"] = dict(sorted(counts.items()))
    ledger["updated_utc"] = hio.utc_stamp()
    return ledger


def save_ledger(vault: Path, ledger: dict[str, Any]) -> None:
    path = _ledger_path(vault)
    with hio.file_lock(path):
        _recompute_counts(ledger)
        hio.write_json_atomic(path, ledger)


def _find_span(ledger: dict[str, Any], span_id: str) -> dict[str, Any] | None:
    for sp in ledger.get("spans", []):
        if sp.get("span_id") == span_id:
            return sp
    return None


def _blind_sanitize_scope(scope: str) -> str:
    """Strip candidate bracketed/quoted readings and model-pass leaks from blind scope descriptions."""
    text = str(scope or "").strip()
    text = re.sub(r"\[[^\]]*\]", "[MASKED]", text)
    text = re.sub(r"['\"“”‘’][^'\"“”‘’]{1,40}['\"“”‘’]", "[MASKED]", text)
    text = re.sub(
        r"\b(?:model|pass|gemini|claude|opus|gpt|confidence|score|reading)\b[^,;.]*",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\s{2,}", " ", text).strip(" .;,-")
    return text or "Disputed handwriting span"


def check_preflight(
    vault: Path,
    *,
    span_id: str,
    image_sha256: str,
    model_id: str,
    strict_preflight: bool = True,
    require_tier1_peer: bool = False,
) -> dict[str, Any]:
    family, tier, rank = classify_model(model_id)
    ledger = load_ledger(vault)
    span = _find_span(ledger, span_id)

    if strict_preflight and tier != "tier_1_sota_paleography":
        return {
            "eligible": False,
            "reason": f"Model {model_id!r} classified as {tier}; strict-preflight requires tier_1_sota_paleography.",
            "family": family,
            "tier": tier,
            "rank": rank,
        }

    if span is None:
        return {"eligible": True, "reason": "New span eligible for initial Tier-1 reading.", "family": family, "tier": tier, "rank": rank}

    status = span.get("status", "needs_second_frontier")
    if status in {"frozen", "settled_by_anchor"}:
        return {
            "eligible": False,
            "reason": f"Span {span_id} is {status!r}; do not reread same pixels. Pivot to an external anchor or unfreeze via 3-gate rule.",
            "family": family,
            "tier": tier,
            "status": status,
        }

    attempts = [a for a in span.get("frontier_attempts", []) if a.get("tier") == "tier_1_sota_paleography"]
    if any(a.get("family") == family and a.get("image_sha256") == image_sha256 for a in attempts):
        return {
            "eligible": False,
            "reason": f"Family {family!r} already attempted span {span_id} on SHA-256 {image_sha256[:12]} (1-pass-per-family cap).",
            "family": family,
            "tier": tier,
            "status": status,
        }

    if require_tier1_peer and attempts and tier != "tier_1_sota_paleography":
        return {
            "eligible": False,
            "reason": f"Peer comparison requires a benchmark-comparable Tier-1 flagship model, got {tier}.",
            "family": family,
            "tier": tier,
            "status": status,
        }

    return {"eligible": True, "reason": "Eligible for clean Tier-1 reading.", "family": family, "tier": tier, "rank": rank, "status": status}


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
    confidence_score: float,
    confidence_rationale: str,
    field_scope: str = "",
    master_path: str = "",
) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-fA-F]{64}", image_sha256 or ""):
        raise ValueError("image_sha256 must be a full 64-character hex SHA-256 string")
    if confidence_level not in {"high", "medium", "low"}:
        raise ValueError("confidence_level must be one of: high, medium, low")
    if not (0.0 <= confidence_score <= 1.0):
        raise ValueError("confidence_score must be between 0.0 and 1.0")
    if not any(k in (technique or "").lower() for k in ("crop", "clahe", "3x", "6x", "allograph", "folio")):
        raise ValueError("technique must explicitly document cropped/3x/allograph paleographic method")

    family, tier, rank = classify_model(model_id)
    path = _ledger_path(vault)

    with hio.file_lock(path):
        ledger = load_ledger(vault)
        span = _find_span(ledger, span_id)
        if span is None:
            span = {
                "span_id": span_id,
                "source_id": source_id,
                "image_id": image_id,
                "image_sha256": image_sha256,
                "master_path": master_path,
                "field_scope": field_scope,
                "status": "needs_second_frontier",
                "frontier_attempts": [],
                "sub_frontier_notes": [],
                "candidate_readings": [],
                "authoritative_assessment": {},
            }
            ledger["spans"].append(span)

        if span.get("status") in {"frozen", "settled_by_anchor"}:
            raise PermissionError(f"Span {span_id} is {span['status']}; run unfreeze with valid gate first.")

        attempt = {
            "model_id": model_id,
            "family": family,
            "tier": tier,
            "benchmark_rank": rank,
            "image_sha256": image_sha256,
            "reading": reading.strip(),
            "technique": technique.strip(),
            "confidence_level": confidence_level,
            "confidence_score": round(float(confidence_score), 3),
            "confidence_rationale": confidence_rationale.strip(),
            "extracted_at_utc": hio.utc_stamp(),
            "weighed_in_adjudication": tier == "tier_1_sota_paleography",
        }

        if tier != "tier_1_sota_paleography":
            span.setdefault("sub_frontier_notes", []).append(attempt)
            _recompute_counts(ledger)
            hio.write_json_atomic(path, ledger)
            return {"span": span, "note": "Logged outside Tier-1 adjudication (weighed_in_adjudication=false)."}

        prior_same_sha = [
            a for a in span.get("frontier_attempts", [])
            if a.get("tier") == "tier_1_sota_paleography" and a.get("image_sha256") == image_sha256
        ]
        if any(a.get("family") == family for a in prior_same_sha):
            raise PermissionError(f"Family {family} already recorded a pass on SHA-256 {image_sha256[:12]}.")

        span.setdefault("frontier_attempts", []).append(attempt)
        if reading.strip() and reading.strip() not in span.setdefault("candidate_readings", []):
            span["candidate_readings"].append(reading.strip())

        # Authoritative default tracks highest benchmark-ranked Tier-1 attempt
        t1_all = [a for a in span["frontier_attempts"] if a.get("tier") == "tier_1_sota_paleography"]
        best = max(t1_all, key=lambda a: (int(a.get("benchmark_rank", 0)), float(a.get("confidence_score", 0.0))))
        span["authoritative_assessment"] = {
            "default_reading": best["reading"],
            "model_id": best["model_id"],
            "confidence_level": best["confidence_level"],
            "confidence_score": best["confidence_score"],
            "extracted_at_utc": best["extracted_at_utc"],
        }

        distinct_families = {a["family"] for a in t1_all if a.get("image_sha256") == image_sha256}
        distinct_readings = {a["reading"].strip().lower() for a in t1_all if a.get("image_sha256") == image_sha256}

        if len(distinct_families) >= 2:
            if len(distinct_readings) == 1 and best["confidence_level"] == "high":
                span["status"] = "settled_by_consensus"
            else:
                span["status"] = "frozen"
                span["freeze_reason"] = (
                    f"Auto-frozen after {len(distinct_families)} distinct Tier-1 frontier families recorded competing/hedged readings on {image_sha256[:12]}."
                )
        else:
            span["status"] = "needs_second_frontier"

        _recompute_counts(ledger)
        hio.write_json_atomic(path, ledger)
        return {"span": span}


def generate_blind_packet(vault: Path, *, span_id: str, for_family: str) -> dict[str, Any]:
    ledger = load_ledger(vault)
    span = _find_span(ledger, span_id)
    if span is None:
        raise KeyError(f"Unknown span_id: {span_id}")
    if span.get("status") in {"frozen", "settled_by_anchor"}:
        raise PermissionError(f"Span {span_id} is already {span['status']}; no second-family blind pass allowed.")

    attempts = span.get("frontier_attempts", [])
    if any(a.get("family") == for_family and a.get("image_sha256") == span.get("image_sha256") for a in attempts):
        raise PermissionError(f"Family {for_family} already ran on span {span_id} ({span.get('image_sha256','')[:12]}).")

    clean_scope = _blind_sanitize_scope(span.get("field_scope", ""))
    return {
        "span_id": span_id,
        "for_family": for_family,
        "source_id": span.get("source_id", ""),
        "image_id": span.get("image_id", ""),
        "image_sha256": span.get("image_sha256", ""),
        "master_path": span.get("master_path", ""),
        "blind_scope": clean_scope,
        "field_scope_sanitized": True,
        "neutral_prompt": (
            f"Inspect ONLY the provided unannotated archival image ({span.get('image_id', 'folio')}) "
            f"for {clean_scope}. Quote 3 legible same-scribe words for tricky glyphs, transcribe the literal ink "
            "keeping uncertain letters in [brackets], separate modern spelling, and rate ink confidence (high/medium/low)."
        ),
    }


def settle_by_anchor(vault: Path, *, span_id: str, anchor_class: str, reading: str, source_ref: str, notes: str = "") -> dict[str, Any]:
    if anchor_class not in ALLOWED_ANCHOR_CLASSES:
        raise ValueError(f"anchor_class must be one of {ALLOWED_ANCHOR_CLASSES}")
    path = _ledger_path(vault)
    with hio.file_lock(path):
        ledger = load_ledger(vault)
        span = _find_span(ledger, span_id)
        if span is None:
            raise KeyError(f"Unknown span_id: {span_id}")
        span["status"] = "settled_by_anchor"
        span["anchor_resolution"] = {
            "anchor_class": anchor_class,
            "settled_reading": reading.strip(),
            "source_ref": source_ref.strip(),
            "notes": notes.strip(),
            "settled_utc": hio.utc_stamp(),
        }
        _recompute_counts(ledger)
        hio.write_json_atomic(path, ledger)
        return span


def unfreeze_span(vault: Path, *, span_id: str, gate: str, justification: str, new_image_sha256: str = "") -> dict[str, Any]:
    if gate not in ALLOWED_UNFREEZE_GATES:
        raise ValueError(f"gate must be one of {ALLOWED_UNFREEZE_GATES}")
    if len((justification or "").strip()) < 10:
        raise ValueError("Provide a concrete justification explaining benchmark/capture/external grounds.")
    path = _ledger_path(vault)
    with hio.file_lock(path):
        ledger = load_ledger(vault)
        span = _find_span(ledger, span_id)
        if span is None:
            raise KeyError(f"Unknown span_id: {span_id}")
        if span.get("status") != "frozen":
            raise ValueError(f"Span {span_id} is {span.get('status')}, not frozen.")
        if gate == "better_capture":
            if not re.fullmatch(r"[0-9a-fA-F]{64}", new_image_sha256 or ""):
                raise ValueError("better_capture requires a new 64-hex --new-image-sha256")
            if new_image_sha256.lower() == str(span.get("image_sha256", "")).lower():
                raise ValueError("better_capture rejects the same image SHA-256")
            span["image_sha256"] = new_image_sha256
        span["status"] = "needs_second_frontier" if gate != "external_evidence" else "settled_by_anchor"
        span.setdefault("unfreeze_history", []).append({
            "gate": gate,
            "justification": justification.strip(),
            "new_image_sha256": new_image_sha256 or None,
            "unfrozen_utc": hio.utc_stamp(),
        })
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
        if status == "needs_second_frontier":
            tried = {a.get("family") for a in sp.get("frontier_attempts", []) if a.get("tier") == "tier_1_sota_paleography"}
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
    p = argparse.ArgumentParser(description="Two-Frontier-Model Paleographic Freeze Gate (--vault PATH accepted anywhere)")
    sub = p.add_subparsers(dest="cmd", required=True)

    ck = sub.add_parser("check")
    ck.add_argument("--span-id", required=True)
    ck.add_argument("--image-sha256", required=True)
    ck.add_argument("--model", required=True)
    ck.add_argument("--strict-preflight", action="store_true")
    ck.add_argument("--require-tier1-peer", action="store_true")

    rec = sub.add_parser("record-attempt")
    rec.add_argument("--span-id", required=True)
    rec.add_argument("--source-id", required=True)
    rec.add_argument("--image-id", default="folio")
    rec.add_argument("--image-sha256", required=True)
    rec.add_argument("--model-id", required=True)
    rec.add_argument("--reading", required=True)
    rec.add_argument("--technique", required=True)
    rec.add_argument("--confidence-level", required=True, choices=["high", "medium", "low"])
    rec.add_argument("--confidence-score", required=True, type=float)
    rec.add_argument("--confidence-rationale", required=True)
    rec.add_argument("--field-scope", default="")
    rec.add_argument("--master-path", default="")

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
    uf.add_argument("--new-image-sha256", default="")

    ls = sub.add_parser("list")
    ls.add_argument("--status", default="")
    ls.add_argument("--eligible-for", default="")
    ls.add_argument("--limit", type=int, default=20)

    sub.add_parser("summary")
    sub.add_parser("audit-drift")
    return p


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
        )
        print(json.dumps(res, indent=2))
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
            field_scope=args.field_scope,
            master_path=args.master_path,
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
                tried = {a.get("family") for a in sp.get("frontier_attempts", []) if a.get("tier") == "tier_1_sota_paleography"}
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
