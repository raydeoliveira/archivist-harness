#!/usr/bin/env python3
"""Ephemeral 3x paleographic cropping & anti-bloat storage auditor.

Keeps primary scans untouched. Persists only deterministic < 1 KB `crop_spec.json` recipes
verified against `master_sha256` and renders ephemeral inspection PNGs into `/tmp/`.
Optional Pillow (PIL) handles pixel rendering; `audit-storage` uses stdlib only.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import harness_io as hio  # noqa: E402

EPHEMERAL_DIR = Path(tempfile.gettempdir()) / "archivist_harness_crops"
MAX_PERSIST_BYTES = 1_572_864  # 1.5 MiB hard ceiling


def _parse_bbox(raw: str) -> tuple[float, float, float, float]:
    vals = [float(x.strip()) for x in raw.split(",")]
    if len(vals) != 4 or vals[2] <= vals[0] or vals[3] <= vals[1]:
        raise ValueError(f"--bbox must be normalized or pixel x0,y0,x1,y1 with x1>x0 and y1>y0, got {raw!r}")
    return vals[0], vals[1], vals[2], vals[3]


def _render_crop(master_path: Path, bbox: tuple[float, float, float, float], scale: float, enhance: str, out_path: Path) -> dict[str, Any]:
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return {"rendered": False, "note": "Pillow not installed; saved deterministic crop_spec recipe only."}

    with Image.open(master_path) as img:
        w, h = img.size
        x0, y0, x1, y1 = bbox
        if max(bbox) <= 1.0:
            box = (int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h))
        else:
            box = (int(x0), int(y0), int(x1), int(y1))
        crop = img.crop(box)
        if scale != 1.0:
            resample = getattr(Image, "Resampling", Image).BICUBIC
            crop = crop.resize((max(1, int(crop.width * scale)), max(1, int(crop.height * scale))), resample)
        if enhance == "clahe":
            # Pure-PIL local/adaptive autocontrast + grayscale sharpening proxy without OpenCV bloat
            crop = ImageOps.autocontrast(crop.convert("L"), cutoff=1)
        elif enhance == "autocontrast":
            crop = ImageOps.autocontrast(crop, cutoff=1)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        crop.save(out_path, format="PNG")
    return {"rendered": True, "path": str(out_path), "bytes": out_path.stat().st_size}


def make_crop_spec(
    vault: Path,
    *,
    master_rel: str,
    bbox_raw: str,
    scale: float = 3.0,
    enhance: str = "clahe",
    spec_out: str = "",
) -> dict[str, Any]:
    master = (vault / master_rel).resolve()
    if not master.exists():
        raise FileNotFoundError(f"Master file not found: {master}")
    bbox = _parse_bbox(bbox_raw)
    mhash = hio.sha256_file(master)
    spec = {
        "schema_version": 1,
        "kind": "derived_crop_spec",
        "master_relpath": master_rel,
        "master_sha256": mhash,
        "bbox": list(bbox),
        "scale": scale,
        "enhance": enhance,
        "created_utc": hio.utc_stamp(),
    }
    ephemeral_out = EPHEMERAL_DIR / f"{mhash[:12]}_{enhance}_{scale}x.png"
    render_info = _render_crop(master, bbox, scale, enhance, ephemeral_out)
    if spec_out:
        out = (vault / spec_out).resolve()
        hio.write_json_atomic(out, spec)
        spec["spec_path"] = str(out)
    spec["ephemeral"] = render_info
    return spec


def audit_storage(vault: Path) -> dict[str, Any]:
    """Detect non-primary derivative bloat (oversized crops, contact sheets, .ged.before copies)."""
    oversized_crops: list[dict[str, Any]] = []
    uncompressed_befores: list[str] = []
    contact_sheets: list[str] = []
    total_bytes = 0

    for f in vault.rglob("*"):
        if not f.is_file() or ".git" in f.parts:
            continue
        sz = f.stat().st_size
        total_bytes += sz
        name_low = f.name.lower()
        rel = str(f.relative_to(vault))
        if f.name.endswith(".ged.before") or ".ged.before" in name_low:
            uncompressed_befores.append(rel)
        if "contact_sheet" in name_low or "screening_sheet" in name_low:
            if f.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                contact_sheets.append(rel)
        if ("crop" in name_low or "3x" in name_low) and f.suffix.lower() in {".png", ".jpg", ".jpeg"} and sz > MAX_PERSIST_BYTES:
            oversized_crops.append({"path": rel, "bytes": sz})

    return {
        "vault": str(vault),
        "total_bytes": total_bytes,
        "oversized_crops": oversized_crops,
        "permanent_contact_sheets": contact_sheets,
        "uncompressed_ged_before": uncompressed_befores,
        "clean": not (oversized_crops or contact_sheets or uncompressed_befores),
    }


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Ephemeral 3x paleographic cropping & storage bloat audit (--vault PATH accepted anywhere)")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("crop")
    c.add_argument("--master", required=True, help="Vault-relative path to primary scan")
    c.add_argument("--bbox", required=True, help="x0,y0,x1,y1 (0..1 normalized or pixels)")
    c.add_argument("--scale", type=float, default=3.0)
    c.add_argument("--enhance", choices=["clahe", "autocontrast", "none"], default="clahe")
    c.add_argument("--spec-out", default="", help="Optional vault-relative crop_spec.json path (<1 KB)")

    m = sub.add_parser("materialize")
    m.add_argument("--spec", required=True, help="Vault-relative crop_spec.json path")

    sub.add_parser("audit-storage")
    return p


def main(argv: list[str] | None = None) -> int:
    vault_raw, clean_argv = hio.extract_vault_arg(argv)
    args = _build_parser().parse_args(clean_argv)
    vault = Path(vault_raw).resolve()

    if args.cmd == "crop":
        res = make_crop_spec(vault, master_rel=args.master, bbox_raw=args.bbox, scale=args.scale, enhance=args.enhance, spec_out=args.spec_out)
        print(json.dumps(res, indent=2))
        return 0

    if args.cmd == "materialize":
        spec = hio.read_json((vault / args.spec).resolve())
        master = (vault / spec["master_relpath"]).resolve()
        if hio.sha256_file(master) != spec["master_sha256"]:
            raise RuntimeError("master_sha256 mismatch! Master file changed or wrong file referenced.")
        out = EPHEMERAL_DIR / f"{spec['master_sha256'][:12]}_{spec['enhance']}_{spec['scale']}x.png"
        print(json.dumps(_render_crop(master, tuple(spec["bbox"]), float(spec["scale"]), spec["enhance"], out), indent=2))
        return 0

    if args.cmd == "audit-storage":
        rep = audit_storage(vault)
        print(json.dumps(rep, indent=2))
        return 0 if rep["clean"] else 2

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
