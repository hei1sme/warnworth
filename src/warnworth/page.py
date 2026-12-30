"""One self-contained HTML file: no server, no network, no external script."""

from __future__ import annotations

import html
import json
from importlib.resources import files


def render(result: dict, title: str, unit: str = "", note: str = "") -> str:
    clean = json.loads(json.dumps(result), parse_constant=lambda _: None)  # NaN is not valid JSON
    data = json.dumps(clean | {"unit": unit}, separators=(",", ":")).replace("<", "\\u003c")
    page = files("warnworth").joinpath("page.html").read_text(encoding="utf-8")
    for key, value in {"@@TITLE@@": html.escape(title), "@@NOTE@@": html.escape(note)}.items():
        page = page.replace(key, value)
    return page.replace("@@DATA@@", data)
