#!/usr/bin/env python3
"""Enlarged crops for reading old handwriting, and a check for files that do not belong in a synced folder.

The scans stay untouched. A crop is kept as a small recipe (`crop_spec.json`, under 1 KB) that names the scan by its hash;
the picture itself goes to the temporary folder. Begin with a plain crop at about 3x that shows the whole act with the
edges of its neighbours. Try one contrast version only if the ink is pale.
Pillow draws the crops. `audit-storage` and the recipes need the standard library only.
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
ENHANCE = {
    "none": "the crop as it is",
    "autocontrast": "one stretch of light and dark for the whole crop",
    "clahe": "local contrast: each part of the crop is stretched for itself, with a limit",
}
_TILES, _CLIP = 8, 3.0


def _parse_bbox(raw: str) -> tuple[float, float, float, float]:
    vals = [float(x.strip()) for x in raw.split(",")]
    if len(vals) != 4 or min(vals) < 0 or vals[2] <= vals[0] or vals[3] <= vals[1]:
        raise ValueError(f"--bbox must be x0,y0,x1,y1 as parts of the page (0 to 1) or in pixels, with x1>x0 and y1>y0, not {raw!r}")
    return vals[0], vals[1], vals[2], vals[3]


def _pixel_box(bbox: tuple[float, float, float, float], width: int, height: int) -> tuple[int, int, int, int]:
    sides = (width, height, width, height) if max(bbox) <= 1.0 else (1, 1, 1, 1)
    x0, y0, x1, y1 = (round(value * side) for value, side in zip(bbox, sides))
    if x1 > width or y1 > height or x1 <= x0 or y1 <= y0:
        raise ValueError(f"The box {x0},{y0},{x1},{y1} does not lie inside the picture ({width} x {height} pixels).")
    return x0, y0, x1, y1


def _tile_curve(histogram: list[int]) -> list[int]:
    """Equalising curve for one tile. No grey level may rise more than _CLIP times faster than average."""
    total = sum(histogram)
    limit = max(1, int(_CLIP * total / 256))
    spare = sum(max(0, n - limit) for n in histogram) // 256
    curve, seen = [], 0
    for n in histogram:
        seen += min(n, limit) + spare
        curve.append(min(255, round(255 * seen / total)))
    return curve


def _local_contrast(grey: Any) -> Any:
    """CLAHE: an own curve for each of 8 x 8 tiles, blended so that no edges show."""
    from PIL import Image

    width, height = grey.size
    columns, rows = min(_TILES, max(1, width // 32)), min(_TILES, max(1, height // 32))
    xs, ys = [round(i * width / columns) for i in range(columns + 1)], [round(j * height / rows) for j in range(rows + 1)]
    curves = [[_tile_curve(grey.crop((xs[i], ys[j], xs[i + 1], ys[j + 1])).histogram()) for i in range(columns)] for j in range(rows)]
    # Between the middles of four tiles, blend their four curves.
    middle_x = [0, *((a + b) // 2 for a, b in zip(xs, xs[1:])), width]
    middle_y = [0, *((a + b) // 2 for a, b in zip(ys, ys[1:])), height]
    down = Image.linear_gradient("L")
    across = down.transpose(Image.Transpose.ROTATE_90).transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if across.getpixel((0, 0)) > across.getpixel((255, 0)):
        across = across.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    out = Image.new("L", grey.size)
    for j, (top, bottom) in enumerate(zip(middle_y, middle_y[1:])):
        for i, (left, right) in enumerate(zip(middle_x, middle_x[1:])):
            if right <= left or bottom <= top:
                continue
            part = grey.crop((left, top, right, bottom))
            above, below = curves[max(0, j - 1)], curves[min(rows - 1, j)]
            a, b = max(0, i - 1), min(columns - 1, i)
            to_right = across.resize(part.size)
            upper = Image.composite(part.point(above[b]), part.point(above[a]), to_right)
            lower = Image.composite(part.point(below[b]), part.point(below[a]), to_right)
            out.paste(Image.composite(lower, upper, down.resize(part.size)), (left, top))
    return out


def _render_crop(master_path: Path, spec: dict[str, Any]) -> dict[str, Any]:
    """Draw the crop of a recipe into the temporary folder."""
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return {"rendered": False, "note": "Pillow is not installed, so there is only the recipe and no picture."}

    scale, enhance = float(spec["scale"]), spec["enhance"]
    out_path = EPHEMERAL_DIR / _crop_name(spec)
    with Image.open(master_path) as img:
        crop = img.crop(_pixel_box(tuple(spec["bbox"]), *img.size))
        if scale != 1.0:
            crop = crop.resize((max(1, int(crop.width * scale)), max(1, int(crop.height * scale))), Image.Resampling.BICUBIC)
        if enhance == "clahe" and spec.get("schema_version") == 1:
            crop = ImageOps.autocontrast(crop.convert("L"), cutoff=1)  # what version 0.1 called clahe
        elif enhance == "clahe":
            crop = _local_contrast(crop.convert("L"))
        elif enhance == "autocontrast":
            crop = ImageOps.autocontrast(crop.convert("L" if crop.mode in ("1", "I;16", "I", "F", "LA") else "RGB"), cutoff=1)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        crop.save(out_path, format="PNG")
        size = crop.size
    return {"rendered": True, "path": str(out_path), "bytes": out_path.stat().st_size, "pixels": list(size)}


def _crop_name(spec: dict[str, Any]) -> str:
    """Scan, position, contrast and size, so that two crops of one page never overwrite each other."""
    box = "-".join(f"{value:g}" for value in spec["bbox"])
    return f"{spec['master_sha256'][:12]}_{box}_{spec['enhance']}_{float(spec['scale']):g}x.png"


def make_crop_spec(
    vault: Path,
    *,
    master_rel: str,
    bbox_raw: str,
    scale: float = 3.0,
    enhance: str = "none",
    spec_out: str = "",
) -> dict[str, Any]:
    master = (hio.require_vault(vault) / master_rel).resolve()
    if not master.is_file():
        raise FileNotFoundError(f"Master file not found: {master}")
    if enhance not in ENHANCE or not 0 < scale <= 12:
        raise ValueError(f"enhance must be one of {', '.join(ENHANCE)}, and scale more than 0 and at most 12.")
    spec = {
        "schema_version": 2,
        "kind": "derived_crop_spec",
        "master_relpath": master_rel,
        "master_sha256": hio.sha256_file(master),
        "bbox": list(_parse_bbox(bbox_raw)),
        "scale": scale,
        "enhance": enhance,
        "created_utc": hio.utc_stamp(),
    }
    render_info = _render_crop(master, spec)
    if spec_out:
        out = (vault / spec_out).resolve()
        hio.write_json_atomic(out, spec)
        spec["spec_path"] = str(out)
    spec["ephemeral"] = render_info
    return spec


def materialize(vault: Path, spec_rel: str) -> dict[str, Any]:
    """Draw the crop again from its recipe."""
    path = (hio.require_vault(vault) / spec_rel).resolve()
    spec = hio.read_json(path)
    if spec is None:
        raise FileNotFoundError(f"There is no crop recipe at {path}")
    master = (vault / spec["master_relpath"]).resolve()
    if hio.sha256_file(master) != spec["master_sha256"]:
        raise RuntimeError(f"{master} is not the scan of this recipe any more: its hash differs.")
    return _render_crop(master, spec)


def audit_storage(vault: Path) -> dict[str, Any]:
    """Detect non-primary derivative bloat (oversized crops, contact sheets, .ged.before copies)."""
    oversized_crops: list[dict[str, Any]] = []
    uncompressed_befores: list[str] = []
    contact_sheets: list[str] = []
    total_bytes = 0

    for f in hio.require_vault(vault).rglob("*"):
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
    p = argparse.ArgumentParser(prog="archivist crop", description="Enlarged crops of page pictures, and a check for files that do not belong in the vault (--vault PATH accepted anywhere)")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("crop")
    c.add_argument("--master", required=True, help="Vault-relative path to primary scan")
    c.add_argument("--bbox", required=True, help="x0,y0,x1,y1 (0..1 normalized or pixels)")
    c.add_argument("--scale", type=float, default=3.0)
    c.add_argument("--enhance", choices=list(ENHANCE), default="none", help="; ".join(f"{k}: {v}" for k, v in ENHANCE.items()))
    c.add_argument("--spec-out", default="", help="Optional vault-relative crop_spec.json path (<1 KB)")

    m = sub.add_parser("materialize")
    m.add_argument("--spec", required=True, help="Vault-relative crop_spec.json path")

    sub.add_parser("audit-storage")
    return p


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    vault_raw, clean_argv = hio.extract_vault_arg(argv)
    args = _build_parser().parse_args(clean_argv)
    vault = Path(vault_raw).resolve()
    code = 0
    if args.cmd == "crop":
        result = make_crop_spec(vault, master_rel=args.master, bbox_raw=args.bbox, scale=args.scale, enhance=args.enhance, spec_out=args.spec_out)
    elif args.cmd == "materialize":
        result = materialize(vault, args.spec)
    else:
        result = audit_storage(vault)
        code = 0 if result["clean"] else 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
