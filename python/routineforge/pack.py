"""Pack automations into share links and QR codes (ADR 0005).

Payload = base64url(no padding) of raw-DEFLATE of minified JSON. Raw deflate is what the browser's
``DecompressionStream('deflate-raw')`` and Android's ``java.util.zip.Inflater(nowrap=true)`` both
read, so the gallery page and the app decode the same bytes.

Two link forms carry the same payload:

* ``routineforge://import?d=<payload>`` opens the app directly (tap on the phone).
* ``https://<pages>/i/#<payload>`` opens the gallery's import page, which works from any QR
  scanner or chat app and shows the automation before handing it to the app. The payload sits
  after ``#``, so it never reaches a server.
"""

from __future__ import annotations

import base64
import json
import zlib
from typing import Any

APP_SCHEME = "routineforge://import?d="
WEB_BASE = "https://ashtonantony28.github.io/routineforge/i/#"
MAX_QR_PAYLOAD = 2900  # bytes of alphanumeric-ish text a version-40 L QR comfortably holds


def minify(doc: Any) -> str:
    return json.dumps(doc, separators=(",", ":"), ensure_ascii=False, sort_keys=False)


def encode(doc: Any) -> str:
    co = zlib.compressobj(9, zlib.DEFLATED, -15)
    raw = co.compress(minify(doc).encode("utf-8")) + co.flush()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def decode(payload: str) -> Any:
    raw = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
    return json.loads(zlib.decompress(raw, -15).decode("utf-8"))


def app_link(doc: Any) -> str:
    return APP_SCHEME + encode(doc)


def web_link(doc: Any, base: str = WEB_BASE) -> str:
    return base + encode(doc)


def qr_svg(text: str) -> str:
    import io

    import segno

    if len(text) > MAX_QR_PAYLOAD:
        raise ValueError(f"link is {len(text)} chars; too long for a reliable QR code (max {MAX_QR_PAYLOAD})")
    buf = io.BytesIO()
    segno.make(text, error="m").save(buf, kind="svg", scale=4, border=2, xmldecl=False, svgns=True)
    return buf.getvalue().decode("utf-8")


def qr_png(text: str, path: str) -> None:
    import segno

    segno.make(text, error="m").save(path, scale=8, border=2)
