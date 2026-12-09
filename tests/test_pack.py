"""M1: share links round-trip and fit in a QR code."""

import json

import pytest

from routineforge import pack

from .conftest import ROOT

LIB = sorted((ROOT / "library").glob("*.json"))


@pytest.mark.parametrize("path", LIB, ids=lambda p: p.stem)
def test_roundtrip_and_qr_size(path):
    doc = json.loads(path.read_text())
    link = pack.web_link(doc)
    assert pack.decode(link.split("#", 1)[1]) == doc
    assert len(link) < pack.MAX_QR_PAYLOAD


def test_app_link_scheme():
    doc = json.loads(LIB[0].read_text())
    link = pack.app_link(doc)
    assert link.startswith("routineforge://import?d=")
    assert pack.decode(link.split("d=", 1)[1]) == doc


def test_payload_is_url_safe():
    payload = pack.encode({"x": "?" * 300 + "/+"})
    assert set(payload) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")


def test_compression_helps_on_bundle():
    bundle = json.loads((ROOT / "bundles/starter-library.json").read_text())
    assert len(pack.encode(bundle)) < len(pack.minify(bundle)) / 3


def test_qr_svg():
    svg = pack.qr_svg("routineforge://import?d=abc")
    assert svg.lstrip().startswith("<svg")


def test_qr_rejects_huge_links():
    with pytest.raises(ValueError):
        pack.qr_svg("x" * 5000)


def test_gallery_builds(tmp_path):
    from routineforge.gallery import build

    n = build(ROOT / "library", tmp_path)
    assert n >= 50
    index = (tmp_path / "index.html").read_text()
    assert index.count('class="card"') == n and "routineforge://import?d=" in index
    assert "deflate-raw" in (tmp_path / "i/index.html").read_text()
