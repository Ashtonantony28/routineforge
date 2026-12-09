"""Build the static gallery (GitHub Pages): one card + QR code per library automation, plus the
``/i/`` import page that QR codes and shared links open on the phone (ADR 0005)."""

from __future__ import annotations

import html
import json
import shutil
from pathlib import Path

from . import pack
from .explain import explain
from .validate import validate

CSS = """
:root{--bg:#f7f7f4;--card:#fff;--ink:#1d2430;--quiet:#5d6675;--line:#dcdfe4;--accent:#1f3a5f;--chip:#eef1f5}
@media (prefers-color-scheme:dark){:root{--bg:#12161c;--card:#1b212a;--ink:#e8ebf0;--quiet:#9aa4b2;--line:#2c3440;--accent:#f5b942;--chip:#232b36}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header,main{max-width:1100px;margin:0 auto;padding:16px}h1{margin:8px 0 4px;font-size:26px}p.lead{color:var(--quiet);margin:0 0 8px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;display:flex;flex-direction:column;gap:6px}
.card h2{font-size:16px;margin:0}.card p.say{color:var(--ink);font-size:13px;border-left:3px solid var(--accent);padding-left:8px}.card p{margin:0;color:var(--quiet);font-size:14px}
.chips{display:flex;flex-wrap:wrap;gap:4px}.chip{background:var(--chip);border-radius:99px;padding:1px 8px;font-size:12px;color:var(--quiet)}
.qr{align-self:center;width:150px;height:150px;background:#fff;border-radius:6px;padding:4px}.qr svg{width:100%;height:100%}
.row{display:flex;gap:8px;flex-wrap:wrap;margin-top:auto}a.btn{color:var(--accent);text-decoration:none;font-weight:600;font-size:14px}
input{width:100%;padding:8px 10px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--ink);font-size:15px;margin:8px 0}
pre{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px;overflow:auto;font-size:12px}
a.big{display:inline-block;background:var(--accent);color:var(--bg);padding:10px 16px;border-radius:8px;text-decoration:none;font-weight:600}
"""

INDEX = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>RoutineForge gallery</title><style>{css}</style></head><body>
<header><h1>RoutineForge gallery</h1>
<p class="lead">{n} ready-made automations for Android, built for the Galaxy S26. Scan a code with the phone camera, or tap “Add to phone” on the phone itself. Every spec here passed <code>rf validate</code>.</p>
<input id="q" placeholder="Filter by name, tag or trigger" oninput="f(this.value)"></header>
<main><div class="grid">{cards}</div></main>
<script>function f(q){{q=q.toLowerCase();document.querySelectorAll('.card').forEach(c=>c.style.display=c.dataset.k.includes(q)?'':'none')}}</script>
</body></html>"""

CARD = """<section class="card" data-k="{key}"><h2>{name}</h2><p>{desc}</p>
<p class="say">{say}</p>
<div class="chips">{chips}</div><div class="qr" title="Scan to import">{qr}</div>
<div class="row"><a class="btn" href="{app}">Add to phone</a><a class="btn" href="{web}">Preview</a><a class="btn" href="library/{id}.json" download>JSON</a></div></section>"""

IMPORT = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Import automation</title><style>{css}</style></head><body><main>
<h1 id="t">Import automation</h1><p class="lead" id="d">Decoding…</p>
<p><a class="big" id="go" href="#">Open in RoutineForge</a></p>
<p class="lead">Nothing here is sent to a server: the automation is in the link after the #. The app validates it again before installing.</p>
<pre id="j"></pre></main>
<script>
(async()=>{{const p=location.hash.slice(1);if(!p){{document.getElementById('d').textContent='No automation in this link.';return}}
try{{const b=atob(p.replace(/-/g,'+').replace(/_/g,'/'));const u=Uint8Array.from(b,c=>c.charCodeAt(0));
const s=new Blob([u]).stream().pipeThrough(new DecompressionStream('deflate-raw'));const txt=await new Response(s).text();const o=JSON.parse(txt);
const list=o.automations||[o];document.getElementById('t').textContent=list.length>1?('Import '+list.length+' automations'):o.name;
document.getElementById('d').textContent=list.length>1?o.name:o.description;document.getElementById('j').textContent=JSON.stringify(o,null,2);
const go=document.getElementById('go');go.href=/Android/.test(navigator.userAgent)?('intent://import?d='+p+'#Intent;scheme=routineforge;package=io.routineforge;end'):('routineforge://import?d='+p);
}}catch(e){{document.getElementById('d').textContent='This link is damaged: '+e.message}}}})();
</script></body></html>"""


def build(library: Path, out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    (out / "library").mkdir(exist_ok=True)
    (out / "i").mkdir(exist_ok=True)
    cards = []
    files = sorted(library.glob("*.json"))
    for f in files:
        doc = json.loads(f.read_text(encoding="utf-8"))
        report = validate(doc)
        if not report.ok:
            raise ValueError(f"{f.name} does not validate: {report.errors}")
        shutil.copy(f, out / "library" / f.name)
        web = pack.web_link(doc)
        chips = [*doc["tags"], *(t["type"].replace("_", " ") for t in doc["triggers"])]
        chips += [f"needs {p.replace('_', ' ')}" for p in sorted(report.permissions)]
        key = " ".join([doc["name"], doc["description"], *chips]).lower()
        cards.append(CARD.format(
            key=html.escape(key), name=html.escape(doc["name"]), desc=html.escape(doc["description"]), say=html.escape(explain(doc)),
            chips="".join(f'<span class="chip">{html.escape(c)}</span>' for c in chips),
            qr=pack.qr_svg(web), app=html.escape(pack.app_link(doc)), web=html.escape(web), id=doc["id"]))
    (out / "index.html").write_text(INDEX.format(css=CSS, n=len(files), cards="\n".join(cards)), encoding="utf-8")
    (out / "i" / "index.html").write_text(IMPORT.format(css=CSS), encoding="utf-8")
    schema_dir = Path(__file__).resolve().parents[2] / "schema"
    shutil.copytree(schema_dir, out / "schema", dirs_exist_ok=True)
    bundles = Path(__file__).resolve().parents[2] / "bundles"
    if bundles.exists():
        shutil.copytree(bundles, out / "bundles", dirs_exist_ok=True)
    return len(files)
