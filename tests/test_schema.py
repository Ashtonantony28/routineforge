"""M0: the schema files are generated from the catalogue and accepted by structured outputs."""

import json

from jsonschema import Draft202012Validator

from routineforge import catalogue as cat
from routineforge.schema import GENERATED, UNSUPPORTED, dumps, full_schema, structured_schema


def test_generated_files_are_current(root):
    for rel, fn in GENERATED.items():
        assert (root / rel).read_text(encoding="utf-8") == dumps(fn()), f"{rel} is stale: run `rf schema --write`"


def test_full_schema_is_a_valid_2020_12_schema():
    Draft202012Validator.check_schema(full_schema())


def _walk(node):
    if isinstance(node, dict):
        yield node
        for k, v in node.items():
            if k in ("properties", "$defs"):  # name maps: their keys are field names, not keywords
                for sub in v.values():
                    yield from _walk(sub)
            else:
                yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


def test_structured_schema_uses_only_supported_keywords():
    s = structured_schema()
    for node in _walk(s):
        assert not (set(node) & UNSUPPORTED), set(node) & UNSUPPORTED
        if node.get("type") == "object":
            assert node.get("additionalProperties") is False
            assert set(node["required"]) == set(node["properties"]), "every field is required (ADR 0003)"


def test_catalogue_counts_and_kinds():
    assert (len(cat.TRIGGERS), len(cat.CONDITIONS), len(cat.ACTIONS)) == (12, 6, 21)
    kinds = {"str", "int", "bool", "enum", "days", "time", "url", "package", "slug"}
    for items in cat.SECTIONS.values():
        types = [it.type for it in items]
        assert len(types) == len(set(types))
        for it in items:
            assert set(it.permissions) <= set(cat.PERMISSIONS)
            for f in it.fields:
                assert f.kind in kinds
                assert (f.kind == "enum") == bool(f.enum)


def test_catalogue_json_lists_every_type(root):
    data = json.loads((root / "schema/catalogue.json").read_text())
    for section, items in cat.SECTIONS.items():
        assert [x["type"] for x in data[section]] == [it.type for it in items]
