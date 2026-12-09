"""``rf`` command line: schema, validate, generate, pack, decode, simulate, explain, gallery."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import pack
from .schema import GENERATED, dumps
from .catalogue import BUNDLE_ID
from .validate import validate

REPO = Path(__file__).resolve().parents[2]


def _files(paths: list[str]) -> list[Path]:
    out: list[Path] = []
    for p in map(Path, paths):
        out += sorted(p.rglob("*.json")) if p.is_dir() else [p]
    return out


def cmd_schema(args: argparse.Namespace) -> int:
    drift = []
    for rel, fn in GENERATED.items():
        path = REPO / rel
        text = dumps(fn())
        if args.write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            print(f"wrote {rel}")
        elif not path.exists() or path.read_text(encoding="utf-8") != text:
            drift.append(rel)
    if drift:
        print("out of date (run `rf schema --write`):", *drift, sep="\n  ")
        return 1
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    bad = 0
    files = _files(args.paths)
    for f in files:
        report = validate(json.loads(f.read_text(encoding="utf-8")))
        status = "ok " if report.ok else "FAIL"
        if not report.ok:
            bad += 1
        if not args.quiet or not report.ok:
            perms = ", ".join(sorted(report.permissions)) or "none"
            print(f"{status} {f}  (permissions: {perms})")
            for issue in report.issues:
                print(f"     {issue}")
    print(f"{len(files) - bad}/{len(files)} valid")
    return 1 if bad else 0


def cmd_generate(args: argparse.Namespace) -> int:
    from .generate import Generator

    gen = Generator()
    requests = [args.request] if args.request else [
        line.strip() for line in Path(args.file).read_text().splitlines() if line.strip() and not line.startswith("#")
    ]
    failures = 0
    for req in requests:
        res = gen.generate(req)
        print(f"# {req}\n#   attempts: {len(res.attempts)}  valid: {res.ok}")
        for issue in res.report.issues:
            print(f"#   {issue}")
        if res.spec is None:
            failures += 1
            continue
        failures += 0 if res.ok else 1
        text = dumps(res.spec)
        if args.out:
            out = Path(args.out)
            out.mkdir(parents=True, exist_ok=True)
            (out / f"{res.spec['id']}.json").write_text(text, encoding="utf-8")
        else:
            print(text)
        if res.ok:
            print("#   import link:", pack.app_link(res.spec))
    return 1 if failures else 0


def cmd_pack(args: argparse.Namespace) -> int:
    doc = json.loads(Path(args.file).read_text(encoding="utf-8"))
    report = validate(doc)
    if not report.ok:
        for issue in report.errors:
            print(issue, file=sys.stderr)
        return 1
    print("app:", pack.app_link(doc))
    web = pack.web_link(doc)
    print("web:", web)
    if args.qr:
        pack.qr_png(web, args.qr)
        print("qr: ", args.qr)
    return 0


def cmd_decode(args: argparse.Namespace) -> int:
    payload = args.payload.split("d=", 1)[-1].split("#", 1)[-1]
    print(dumps(pack.decode(payload)), end="")
    return 0


def cmd_simulate(args: argparse.Namespace) -> int:
    from .engine import simulate

    scenario = json.loads(Path(args.scenario).read_text(encoding="utf-8"))
    autos = []
    for f in _files(args.automations):
        doc = json.loads(f.read_text(encoding="utf-8"))
        report = validate(doc)
        if not report.ok:
            print(f"skipping invalid {f}: {report.codes()}", file=sys.stderr)
            continue
        autos += doc["automations"] if "automations" in doc else [doc]
    autos += scenario.get("automations", [])
    trace, log = simulate(autos, scenario)
    for line in trace:
        if args.all or " ran " in line:
            print(line)
    if log:
        print("\nactivity log:")
        print(*("  " + l for l in log), sep="\n")
    ran = sum(" ran " in l for l in trace)
    print(f"\n{ran} runs, {len(trace) - ran} skipped by conditions, {len(autos)} automations")
    return 0


def cmd_explain(args: argparse.Namespace) -> int:
    from .explain import explain

    for path in args.files:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        report = validate(doc)
        if not report.ok:
            print(f"{path}: invalid ({', '.join(report.codes)})", file=sys.stderr)
            return 1
        autos = doc["automations"] if doc.get("schema") == BUNDLE_ID else [doc]
        for a in autos:
            print(f"{a['id']}: {explain(a)}")
    return 0


def cmd_gallery(args: argparse.Namespace) -> int:
    from .gallery import build

    n = build(Path(args.library), Path(args.out))
    print(f"gallery: {n} automations -> {args.out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="rf", description="RoutineForge automation toolkit")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("schema", help="check (default) or --write the generated schema files")
    s.add_argument("--write", action="store_true")
    s.set_defaults(fn=cmd_schema)

    s = sub.add_parser("validate", help="validate automation/bundle files or folders")
    s.add_argument("paths", nargs="+")
    s.add_argument("-q", "--quiet", action="store_true", help="only print failures")
    s.set_defaults(fn=cmd_validate)

    s = sub.add_parser("generate", help="generate automations with Claude (needs ANTHROPIC_API_KEY)")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("request", nargs="?")
    g.add_argument("--file", help="one request per line")
    s.add_argument("--out", help="write <id>.json files here instead of printing")
    s.set_defaults(fn=cmd_generate)

    s = sub.add_parser("pack", help="print share links (and a QR PNG) for a file")
    s.add_argument("file")
    s.add_argument("--qr")
    s.set_defaults(fn=cmd_pack)

    s = sub.add_parser("decode", help="decode a link or payload back to JSON")
    s.add_argument("payload")
    s.set_defaults(fn=cmd_decode)

    s = sub.add_parser("simulate", help="replay a scripted day of phone events through the reference engine")
    s.add_argument("scenario", help="scenario JSON (see docs/SIMULATOR.md)")
    s.add_argument("automations", nargs="*", default=[str(REPO / "library")])
    s.add_argument("--all", action="store_true", help="also show runs skipped by conditions")
    s.set_defaults(fn=cmd_simulate)

    s = sub.add_parser("explain", help="describe automations in plain English")
    s.add_argument("files", nargs="+")
    s.set_defaults(fn=cmd_explain)
    s = sub.add_parser("gallery", help="build the static gallery site")
    s.add_argument("--library", default=str(REPO / "library"))
    s.add_argument("--out", default=str(REPO / "site" / "dist"))
    s.set_defaults(fn=cmd_gallery)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
