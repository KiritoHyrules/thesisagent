"""Audit notebook figures against VIS01–VIS18 without adding figures."""

from __future__ import annotations

import base64
import io
import json
import re
from pathlib import Path

import nbformat
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks" / "ThesisAgent_Analitica_CRISP_MLQ.ipynb"
OUT_JSON = ROOT / "results" / "qa" / "notebook_visual_audit.json"
OUT_SHEET = ROOT / "results" / "qa" / "notebook_contact_sheet.png"


def _ids(cell, heading: str, image_count: int) -> list[list[str]]:
    unique = list(dict.fromkeys(re.findall(r"VIS\d{2}", cell.source)))
    if "nb_blocks" in cell.source and "VIS18" in cell.source:
        return [["VIS18"]] * image_count
    titles = list(dict.fromkeys(re.findall(r'set_title\("(VIS\d{2})', cell.source)))
    if image_count == 1:
        return [titles or unique]
    if len(titles) == image_count:
        return [[vis] for vis in titles]
    if len(unique) == image_count:
        return [[vis] for vis in unique]
    return [unique] * image_count


def main() -> int:
    nb = nbformat.read(NOTEBOOK, as_version=4)
    figures = []
    heading = ""
    for index, cell in enumerate(nb.cells):
        if cell.cell_type == "markdown":
            first = cell.source.strip().splitlines()[0] if cell.source.strip() else ""
            if first.startswith("#"):
                heading = first
            continue
        images = [o for o in cell.outputs if "image/png" in (o.get("data") or {})]
        if not images:
            continue
        assignments = _ids(cell, heading, len(images))
        for position, output in enumerate(images):
            raw = base64.b64decode(output["data"]["image/png"])
            image = Image.open(io.BytesIO(raw))
            figures.append(
                {
                    "cell": index,
                    "heading": heading,
                    "vis": assignments[position] if position < len(assignments) else [],
                    "width": image.width,
                    "height": image.height,
                    "bytes": len(raw),
                    "raw": raw,
                }
            )
    covered = sorted({vis for item in figures for vis in item["vis"]})
    missing = [f"VIS{i:02d}" for i in range(1, 19) if f"VIS{i:02d}" not in covered]
    shared = {f"cell-{item['cell']}": item["vis"] for item in figures if len(item["vis"]) > 1}
    report = {
        "figures": len(figures),
        "vis_families": len(covered),
        "missing_vis": missing,
        "shared_panels": shared,
        "cells": [{k: v for k, v in item.items() if k != "raw"} for item in figures],
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    thumb_w, thumb_h = 520, 320
    cols = 4
    rows = (len(figures) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * thumb_w, rows * (thumb_h + 34)), "white")
    draw = ImageDraw.Draw(sheet)
    for position, item in enumerate(figures):
        image = Image.open(io.BytesIO(item["raw"])).convert("RGB")
        image.thumbnail((thumb_w, thumb_h))
        x = (position % cols) * thumb_w
        y = (position // cols) * (thumb_h + 34)
        sheet.paste(image, (x, y))
        label = f"cell {item['cell']} · {','.join(item['vis']) or 'sin VIS'}"
        draw.text((x + 4, y + thumb_h + 6), label, fill="black")
    sheet.save(OUT_SHEET)
    print(json.dumps({k: report[k] for k in ("figures", "vis_families", "missing_vis", "shared_panels")}, indent=2))
    return 0 if not missing and len(covered) == 18 and len(figures) == 16 else 1


if __name__ == "__main__":
    raise SystemExit(main())
