#!/usr/bin/env python3
"""Bit-exact gzip reverse GEDCOM patches (.ged.patch.gz) and Stage B firewall auditing.

Checks reciprocal FAMC/FAMS/CHIL/HUSB/WIFE pointers, ancestry cycles, multi-byte
UTF-8 CONC continuation splitting hazards, and Living Shield privacy boundaries.
Pure Python 3 standard library only.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import difflib
import gzip
import json
from pathlib import Path
import re
import sys
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import harness_io as hio  # noqa: E402

PRIVACY_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PRIVACY_PHONE_RE = re.compile(r"(?:\+\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b")


def _compute_reverse_ops(before_text: str, after_text: str) -> list[list[Any]]:
    a_lines = after_text.splitlines(keepends=True)
    b_lines = before_text.splitlines(keepends=True)
    sm = difflib.SequenceMatcher(None, a_lines, b_lines, autojunk=False)
    return [[tag, i1, i2, b_lines[j1:j2]] for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal"]


def _apply_ops(after_bytes: bytes, ops: list[list[Any]]) -> bytes:
    a_lines = after_bytes.decode("utf-8").splitlines(keepends=True)
    out: list[str] = []
    pos = 0
    for tag, i1, i2, repl in ops:
        if i1 < pos:
            raise ValueError(f"Overlapping patch operation at line {i1}")
        out.extend(a_lines[pos:i1])
        if tag in {"replace", "insert"}:
            out.extend(repl)
        pos = i2
    out.extend(a_lines[pos:])
    return "".join(out).encode("utf-8")


def create_patch(before_path: Path, after_path: Path, out_path: Path) -> dict[str, Any]:
    before_bytes = before_path.read_bytes()
    after_bytes = after_path.read_bytes()
    before_sha = hio.sha256_bytes(before_bytes)
    after_sha = hio.sha256_bytes(after_bytes)
    ops = _compute_reverse_ops(before_bytes.decode("utf-8"), after_bytes.decode("utf-8"))
    reconstructed = _apply_ops(after_bytes, ops)
    if hio.sha256_bytes(reconstructed) != before_sha:
        raise RuntimeError("Reverse patch round-trip mismatch against before_sha256")

    envelope = {
        "schema_version": 1,
        "format": "reverse_line_ops_v1",
        "before_sha256": before_sha,
        "after_sha256": after_sha,
        "before_bytes": len(before_bytes),
        "after_bytes": len(after_bytes),
        "ops": ops,
        "created_utc": hio.utc_stamp(),
    }
    raw_gz = gzip.compress(json.dumps(envelope, ensure_ascii=False).encode("utf-8"), compresslevel=9)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(raw_gz)
    return {
        "patch_path": str(out_path),
        "before_bytes": len(before_bytes),
        "patch_bytes": len(raw_gz),
        "savings_pct": round(100.0 * (1.0 - len(raw_gz) / max(1, len(before_bytes))), 2),
        "before_sha256": before_sha,
        "after_sha256": after_sha,
    }


def reconstruct_before(after_path: Path, patch_path: Path) -> bytes:
    env = json.loads(gzip.decompress(patch_path.read_bytes()).decode("utf-8"))
    after_bytes = after_path.read_bytes()
    if hio.sha256_bytes(after_bytes) != env["after_sha256"]:
        raise RuntimeError("after_path SHA-256 does not match patch expectation")
    restored = _apply_ops(after_bytes, env["ops"])
    if hio.sha256_bytes(restored) != env["before_sha256"]:
        raise RuntimeError("Reconstructed bytes failed before_sha256 verification")
    return restored


def audit_gedcom_bytes(
    raw_bytes: bytes,
    *,
    public_check: bool = False,
    living_cutoff_year: int = 1925,
    extra_patterns_path: Path | None = None,
    label: str = "<inline>",
) -> dict[str, Any]:
    # Check raw UTF-8 continuation boundary safety (CONC lines cutting mid-UTF8 codepoint)
    conc_utf8_warnings = 0
    raw_lines = raw_bytes.splitlines()
    for i, line in enumerate(raw_lines):
        if re.match(rb"^\d+\s+CONC\s", line):
            try:
                line.decode("utf-8")
            except UnicodeDecodeError:
                conc_utf8_warnings += 1
        elif line.endswith(b"\xef\xbf\xbd"):
            conc_utf8_warnings += 1

    text = raw_bytes.decode("utf-8", errors="replace")
    indis: dict[str, dict[str, Any]] = {}
    fams: dict[str, dict[str, Any]] = {}
    sours: set[str] = set()
    cur_type, cur_id = "", ""
    in_birt = False

    for line in text.splitlines():
        m0 = re.match(r"^0\s+(@[^@]+@)\s+(\S+)", line)
        if m0:
            cur_id, cur_type = m0.group(1), m0.group(2)
            in_birt = False
            if cur_type == "INDI":
                indis[cur_id] = {"famc": [], "fams": [], "birth_year": None}
            elif cur_type == "FAM":
                fams[cur_id] = {"husb": None, "wife": None, "chil": []}
            elif cur_type == "SOUR":
                sours.add(cur_id)
            continue

        if cur_type == "INDI" and cur_id in indis:
            if re.match(r"^1\s+BIRT\b", line):
                in_birt = True
            elif line.startswith("1 "):
                in_birt = False
            if in_birt:
                md = re.match(r"^2\s+DATE\s+.*?(\d{4})", line)
                if md:
                    indis[cur_id]["birth_year"] = int(md.group(1))
            mc = re.match(r"^1\s+FAMC\s+(@[^@]+@)", line)
            if mc:
                indis[cur_id]["famc"].append(mc.group(1))
            ms = re.match(r"^1\s+FAMS\s+(@[^@]+@)", line)
            if ms:
                indis[cur_id]["fams"].append(ms.group(1))
        elif cur_type == "FAM" and cur_id in fams:
            mh = re.match(r"^1\s+(HUSB|WIFE|CHIL)\s+(@[^@]+@)", line)
            if mh:
                role, ptr = mh.group(1), mh.group(2)
                if role == "CHIL":
                    fams[cur_id]["chil"].append(ptr)
                else:
                    fams[cur_id][role.lower()] = ptr

    broken_pointers: list[str] = []
    reciprocity_errors: list[str] = []
    parents_of: dict[str, list[str]] = defaultdict(list)

    for iid, idata in indis.items():
        for fptr in idata["famc"]:
            if fptr not in fams:
                broken_pointers.append(f"{iid} FAMC -> missing {fptr}")
            else:
                if iid not in fams[fptr]["chil"]:
                    reciprocity_errors.append(f"{iid} FAMC {fptr} missing CHIL back-pointer")
                for role in ("husb", "wife"):
                    if fams[fptr][role]:
                        parents_of[iid].append(fams[fptr][role])
        for fptr in idata["fams"]:
            if fptr not in fams:
                broken_pointers.append(f"{iid} FAMS -> missing {fptr}")
            elif iid not in (fams[fptr]["husb"], fams[fptr]["wife"]):
                reciprocity_errors.append(f"{iid} FAMS {fptr} missing HUSB/WIFE back-pointer")

    for fid, fdata in fams.items():
        for role in ("husb", "wife"):
            ptr = fdata[role]
            if ptr and ptr not in indis:
                broken_pointers.append(f"{fid} {role.upper()} -> missing {ptr}")
            elif ptr and fid not in indis[ptr]["fams"]:
                reciprocity_errors.append(f"{fid} {role.upper()} {ptr} missing FAMS back-pointer")
        for ptr in fdata["chil"]:
            if ptr not in indis:
                broken_pointers.append(f"{fid} CHIL -> missing {ptr}")
            elif fid not in indis[ptr]["famc"]:
                reciprocity_errors.append(f"{fid} CHIL {ptr} missing FAMC back-pointer")

    # Cycle detection (iterative DFS)
    cycles: list[str] = []
    state: dict[str, int] = {}
    for start in indis:
        if state.get(start):
            continue
        stack: list[tuple[str, int]] = [(start, 0)]
        while stack:
            node, idx = stack[-1]
            if idx == 0:
                if state.get(node) == 1:
                    cycles.append(node)
                    stack.pop()
                    continue
                if state.get(node) == 2:
                    stack.pop()
                    continue
                state[node] = 1
            plist = parents_of.get(node, [])
            if idx < len(plist):
                stack[-1] = (node, idx + 1)
                nxt = plist[idx]
                if state.get(nxt) == 1:
                    cycles.append(f"{node}->{nxt}")
                elif state.get(nxt, 0) == 0:
                    stack.append((nxt, 0))
            else:
                state[node] = 2
                stack.pop()

    privacy_hits: list[str] = []
    if public_check:
        if PRIVACY_EMAIL_RE.search(text):
            privacy_hits.append("Email address detected in public GEDCOM output")
        if PRIVACY_PHONE_RE.search(text):
            privacy_hits.append("Phone number detected in public GEDCOM output")
        recent_births = [iid for iid, idata in indis.items() if (idata["birth_year"] or 0) >= living_cutoff_year]
        if recent_births:
            privacy_hits.append(f"{len(recent_births)} individuals have birth year >= {living_cutoff_year} ({recent_births[:3]})")
        if extra_patterns_path and extra_patterns_path.exists():
            pats = json.loads(extra_patterns_path.read_text(encoding="utf-8")).get("forbidden_patterns", [])
            for pat in pats:
                if re.search(pat, text, flags=re.IGNORECASE):
                    privacy_hits.append(f"Matched user living_shield_patterns rule: {pat}")

    clean = not (broken_pointers or reciprocity_errors or cycles or privacy_hits)
    return {
        "source": label,
        "indi": len(indis),
        "fam": len(fams),
        "sour": len(sours),
        "broken_pointers": broken_pointers,
        "reciprocity_errors": reciprocity_errors,
        "cycles": cycles,
        "conc_utf8_warnings": conc_utf8_warnings,
        "privacy_hits": privacy_hits,
        "clean": clean,
    }


def audit_gedcom(
    ged_path: Path,
    *,
    public_check: bool = False,
    living_cutoff_year: int = 1925,
    extra_patterns_path: Path | None = None,
) -> dict[str, Any]:
    return audit_gedcom_bytes(
        ged_path.read_bytes(),
        public_check=public_check,
        living_cutoff_year=living_cutoff_year,
        extra_patterns_path=extra_patterns_path,
        label=str(ged_path),
    )


def stage_b_preflight(
    *,
    before_path: Path,
    after_path: Path,
    patch_out: Path | None = None,
    public_ged: Path | None = None,
    extra_patterns_path: Path | None = None,
) -> dict[str, Any]:
    rep = audit_gedcom(after_path, public_check=False)
    if not rep["clean"]:
        return {"pass": False, "reason": "Master GEDCOM failed structural audit", "audit": rep}
    pub_rep = None
    if public_ged:
        pub_rep = audit_gedcom(public_ged, public_check=True, extra_patterns_path=extra_patterns_path)
        if not pub_rep["clean"]:
            return {"pass": False, "reason": "Public GEDCOM failed privacy/structural audit", "audit": rep, "public_audit": pub_rep}
    patch_info = create_patch(before_path, after_path, patch_out) if patch_out else None
    return {"pass": True, "audit": rep, "public_audit": pub_rep, "patch": patch_info}


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Bit-exact GEDCOM undo patches & Stage B firewall")
    sub = p.add_subparsers(dest="cmd", required=True)

    cp = sub.add_parser("create-patch")
    cp.add_argument("--before", required=True)
    cp.add_argument("--after", required=True)
    cp.add_argument("--out", required=True)

    vp = sub.add_parser("verify-patch")
    vp.add_argument("--after", required=True)
    vp.add_argument("--patch", required=True)

    au = sub.add_parser("audit-gedcom")
    au.add_argument("gedcom")
    au.add_argument("--public-check", action="store_true")
    au.add_argument("--living-cutoff", type=int, default=1925)
    au.add_argument("--shield-config", default="")

    sb = sub.add_parser("stage-b-preflight")
    sb.add_argument("--before", required=True)
    sb.add_argument("--after", required=True)
    sb.add_argument("--patch-out", default="")
    sb.add_argument("--public", default="")
    sb.add_argument("--shield-config", default="")
    return p


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.cmd == "create-patch":
        print(json.dumps(create_patch(Path(args.before), Path(args.after), Path(args.out)), indent=2))
        return 0
    if args.cmd == "verify-patch":
        restored = reconstruct_before(Path(args.after), Path(args.patch))
        print(json.dumps({"verified": True, "before_bytes": len(restored), "before_sha256": hio.sha256_bytes(restored)}, indent=2))
        return 0
    if args.cmd == "audit-gedcom":
        sc = Path(args.shield_config) if args.shield_config else None
        rep = audit_gedcom(Path(args.gedcom), public_check=args.public_check, living_cutoff_year=args.living_cutoff, extra_patterns_path=sc)
        print(json.dumps(rep, indent=2))
        return 0 if rep["clean"] else 2
    if args.cmd == "stage-b-preflight":
        sc = Path(args.shield_config) if args.shield_config else None
        res = stage_b_preflight(
            before_path=Path(args.before),
            after_path=Path(args.after),
            patch_out=Path(args.patch_out) if args.patch_out else None,
            public_ged=Path(args.public) if args.public else None,
            extra_patterns_path=sc,
        )
        print(json.dumps(res, indent=2))
        return 0 if res["pass"] else 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
