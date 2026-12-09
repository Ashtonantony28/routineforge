"""Generate the v1 JSON Schemas from the catalogue (ADR 0002).

Two flavours come out of one generator:

* ``full`` is the published contract (``schema/routineforge-v1.schema.json``). It carries every
  numeric range, string pattern and array bound, and is what ``rf validate`` checks against.
* ``structured`` is the same shape with the keywords Claude's structured-output mode does not
  accept (``minimum``, ``pattern``, ``minItems``...) removed. Generation is constrained by it,
  and the validator then re-checks the output against ``full``, so dropping them loses nothing.
"""

from __future__ import annotations

import copy
import json
from typing import Any

from . import catalogue as cat

TIME_RE = r"^([01][0-9]|2[0-3]):[0-5][0-9]$"
URL_RE = r"^https://[^\s]+$"
PACKAGE_RE = r"^$|^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$"
SLUG_RE = r"^[a-z0-9][a-z0-9_-]{0,47}$"

# Keywords the structured-output schema subset rejects (Claude API docs, "JSON Schema limitations").
UNSUPPORTED = {"minimum", "maximum", "multipleOf", "minLength", "maxLength", "pattern",
               "minItems", "maxItems", "uniqueItems", "$id", "$schema", "title"}


def _field_schema(f: cat.Field) -> dict[str, Any]:
    s: dict[str, Any]
    if f.kind == "str":
        s = {"type": "string", "maxLength": 500}
    elif f.kind == "int":
        s = {"type": "integer"}
        if f.min is not None:
            s["minimum"] = f.min
        if f.max is not None:
            s["maximum"] = f.max
    elif f.kind == "bool":
        s = {"type": "boolean"}
    elif f.kind == "enum":
        s = {"type": "string", "enum": list(f.enum)}
    elif f.kind == "days":
        s = {"type": "array", "items": {"type": "string", "enum": cat.DAYS},
             "minItems": 1, "maxItems": 7, "uniqueItems": True}
    elif f.kind == "time":
        s = {"type": "string", "pattern": TIME_RE}
    elif f.kind == "url":
        s = {"type": "string", "pattern": URL_RE, "maxLength": 2000}
    elif f.kind == "package":
        s = {"type": "string", "pattern": PACKAGE_RE, "maxLength": 200}
    elif f.kind == "slug":
        s = {"type": "string", "pattern": SLUG_RE}
    else:  # pragma: no cover - guarded by test_catalogue_kinds
        raise ValueError(f.kind)
    s["description"] = f.doc
    return s


def _item_schema(it: cat.Item) -> dict[str, Any]:
    props: dict[str, Any] = {"type": {"type": "string", "const": it.type}}
    for f in it.fields:
        props[f.name] = _field_schema(f)
    return {
        "type": "object",
        "description": it.doc,
        "properties": props,
        "required": ["type", *(f.name for f in it.fields)],
        "additionalProperties": False,
    }


def _def_name(section: str, type_: str) -> str:
    return f"{section[:-1]}_{type_}"


def full_schema() -> dict[str, Any]:
    defs: dict[str, Any] = {}
    unions: dict[str, list[dict[str, str]]] = {}
    for section, items in cat.SECTIONS.items():
        unions[section] = []
        for it in items:
            name = _def_name(section, it.type)
            defs[name] = _item_schema(it)
            unions[section].append({"$ref": f"#/$defs/{name}"})
    automation = {
        "type": "object",
        "description": "One automation: when any trigger fires and every condition holds, run the actions in order.",
        "properties": {
            "schema": {"type": "string", "const": cat.SCHEMA_ID},
            "id": {"type": "string", "pattern": SLUG_RE, "description": "Unique kebab-case id"},
            "name": {"type": "string", "maxLength": 80, "description": "Short human title"},
            "description": {"type": "string", "maxLength": 500, "description": "One sentence on what it does"},
            "enabled": {"type": "boolean"},
            "tags": {"type": "array", "items": {"type": "string", "pattern": SLUG_RE}, "maxItems": 8},
            "triggers": {"type": "array", "items": {"anyOf": unions["triggers"]}, "minItems": 1, "maxItems": 8},
            "conditions": {"type": "array", "items": {"anyOf": unions["conditions"]}, "maxItems": 8},
            "actions": {"type": "array", "items": {"anyOf": unions["actions"]}, "minItems": 1, "maxItems": 30},
        },
        "required": ["schema", "id", "name", "description", "enabled", "tags",
                     "triggers", "conditions", "actions"],
        "additionalProperties": False,
    }
    defs["automation"] = automation
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://ashtonantony28.github.io/routineforge/schema/routineforge-v1.schema.json",
        "title": "RoutineForge automation v1",
        "$ref": "#/$defs/automation",
        "$defs": defs,
    }


def bundle_schema() -> dict[str, Any]:
    s = full_schema()
    s["$id"] = s["$id"].replace("v1.schema", "bundle-v1.schema")
    s["title"] = "RoutineForge bundle v1"
    s.pop("$ref")
    s["type"] = "object"
    s["properties"] = {
        "schema": {"type": "string", "const": cat.BUNDLE_ID},
        "name": {"type": "string", "maxLength": 80},
        "automations": {"type": "array", "items": {"$ref": "#/$defs/automation"}, "minItems": 1, "maxItems": 100},
    }
    s["required"] = ["schema", "name", "automations"]
    s["additionalProperties"] = False
    return s


def _strip(node: Any) -> Any:
    if isinstance(node, dict):
        # Keys under "properties"/"$defs" are names, not keywords: a field called "title" stays.
        return {k: ({n: _strip(sub) for n, sub in v.items()} if k in ("properties", "$defs") else _strip(v))
                for k, v in node.items() if k not in UNSUPPORTED}
    if isinstance(node, list):
        return [_strip(v) for v in node]
    return node


def structured_schema() -> dict[str, Any]:
    """The full schema minus keywords structured outputs rejects; root is the automation object."""
    s = copy.deepcopy(full_schema())
    root = s["$defs"].pop("automation")
    root["$defs"] = s["$defs"]
    return _strip(root)


def catalogue_json() -> dict[str, Any]:
    """Language-neutral catalogue for the Kotlin engine's drift test."""
    out: dict[str, Any] = {"schema": cat.SCHEMA_ID, "days": cat.DAYS,
                           "permissions": cat.PERMISSIONS,
                           "builtin_placeholders": list(cat.BUILTIN_PLACEHOLDERS)}
    for section, items in cat.SECTIONS.items():
        out[section] = [
            {"type": it.type, "permissions": list(it.permissions), "opens_ui": it.opens_ui,
             "background": it.background, "say": cat.SAY[section][it.type],
             "fields": [{"name": f.name, "kind": f.kind, "enum": list(f.enum), "min": f.min, "max": f.max}
                        for f in it.fields]}
            for it in items
        ]
    return out


def dumps(obj: Any) -> str:
    if isinstance(obj, str):
        return obj
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def _structured_text() -> Any:
    return structured_schema()


def _system_prompt_text() -> str:
    from .generate import system_prompt

    return system_prompt()


GENERATED = {
    "schema/routineforge-v1.schema.json": full_schema,
    # The phone app bundles these two so on-device generation uses the exact cloud prompt + schema.
    "schema/routineforge-v1.structured.json": _structured_text,
    "schema/generator-system-prompt.txt": _system_prompt_text,
    "schema/routineforge-bundle-v1.schema.json": bundle_schema,
    "schema/catalogue.json": catalogue_json,
}
