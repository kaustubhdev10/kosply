"""Static HTML dashboard (data/dashboard.html). No server, no external assets."""

from __future__ import annotations

import html
from pathlib import Path

from sqlalchemy import Engine

from kosply.db.models import utcnow
from kosply.tracker.sheets_sync import HEADER, status_rows

_CSS = """
body{font:14px/1.45 system-ui,sans-serif;margin:24px;color:#1a1a1a;background:#fafafa}
h1{font-size:20px;margin:0 0 4px}.muted{color:#666}
.tiles{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0}
.tile{background:#fff;border:1px solid #e3e3e3;border-radius:8px;padding:10px 14px;min-width:90px}
.tile b{display:block;font-size:22px}
table{border-collapse:collapse;width:100%;background:#fff}
th,td{border-bottom:1px solid #eee;padding:6px 8px;text-align:left;vertical-align:top}
th{background:#f3f3f3;position:sticky;top:0}
input{padding:6px 8px;width:280px;margin-bottom:8px}
@media (prefers-color-scheme: dark){body{background:#151515;color:#eee}
.tile,table{background:#1e1e1e;border-color:#333}th{background:#262626}td{border-color:#2a2a2a}
.muted{color:#999}}
"""
_JS = """
document.getElementById('q').addEventListener('input',e=>{const v=e.target.value.toLowerCase();
document.querySelectorAll('tbody tr').forEach(r=>{
 r.hidden=!r.textContent.toLowerCase().includes(v)})});
"""


def render_dashboard(engine: Engine, path: Path) -> Path:
    rows = status_rows(engine)
    counts: dict[str, int] = {}
    for r in rows:
        counts[r[5]] = counts.get(r[5], 0) + 1
    e = html.escape
    tiles = "".join(f'<div class="tile"><b>{n}</b>{e(k)}</div>' for k, n in sorted(counts.items()))
    head = "".join(f"<th>{e(h)}</th>" for h in HEADER[:-1])
    body = "".join(
        "<tr>"
        + "".join(f"<td>{e(c)}</td>" for c in r[:3])
        + f'<td><a href="{e(r[-1], quote=True)}">{e(r[3])}</a></td>'
        + "".join(f"<td>{e(c)}</td>" for c in r[4:-1])
        + "</tr>"
        for r in rows
    )
    doc = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'><title>Kosply</title>"
        f"<style>{_CSS}</style></head><body><h1>Kosply applications</h1>"
        f"<div class='muted'>Generated {utcnow():%Y-%m-%d %H:%M} UTC · {len(rows)} total</div>"
        f"<div class='tiles'>{tiles or '<span class=muted>No applications yet.</span>'}</div>"
        "<input id='q' placeholder='Filter…'>"
        f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"
        f"<script>{_JS}</script></body></html>"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(doc, encoding="utf-8")
    return path
