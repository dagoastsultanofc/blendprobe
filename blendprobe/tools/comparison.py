# SPDX-License-Identifier: GPL-3.0-or-later
"""Create an offline side-by-side report. No Javascript or remote assets."""

import base64
import html
import json
from pathlib import Path

from .mesh_audit import audit_meshes
from .viewport import capture


def snapshot(folder, names):
    views = capture(folder, list(names))
    report = audit_meshes(list(names))
    images = {
        angle: base64.b64encode(path.read_bytes()).decode("ascii") for angle, path in views.items()
    }
    return {"images": images, "report": report}


def compare(folder, before, after):
    sections = []
    for angle, image in before["images"].items():
        label = angle.replace("_", " ").title()
        sections.append(
            f"<h2>{label}</h2><div>"
            + "".join(
                f'<figure><figcaption>{caption}</figcaption><img alt="{caption} {label}" src="data:image/png;base64,{data}"></figure>'
                for caption, data in (("Before", image), ("After", after["images"][angle]))
            )
            + "</div>"
        )
    audits = "".join(
        "<pre>" + html.escape(json.dumps(item["report"], indent=2, ensure_ascii=False)) + "</pre>"
        for item in (before, after)
    )
    doc = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BlendProbe | Compare</title>
<style>body{max-width:1080px;margin:3% auto;background:#101620;color:#eef6fd;font:16px system-ui;padding:1em}
div{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
figure{margin:0}figcaption{color:#70dfcd;margin-bottom:8px}
img{width:100%;border-radius:10px}pre{background:#182331;overflow:auto;padding:12px}</style>
<h1>BlendProbe / Before and after</h1>
<p>Each capture fits the same objects independently. Apparent size can change with framing.</p>"""
    path = Path(folder) / "comparison.html"
    path.write_text(
        doc + "".join(sections) + "<h2>Audit</h2><div>" + audits + "</div></html>", encoding="utf8"
    )
    return path
