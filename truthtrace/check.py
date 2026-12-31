"""python -m truthtrace.check --help"""
import argparse
import json
from pathlib import Path

from .contract import index, read_rows
from .verify import verify_origin, verify_release
from .scoring import score, propagation


def run_eval(root, split, pred):
    return score(read_rows(root/"blind"/f"{split}.jsonl"),
                 read_rows(root/"private"/f"{split}.gold.jsonl"),
                 read_rows(pred), split)


def demo():
    base = Path(__file__).resolve().parent.parent / "examples"
    paths = ["test_controlled", "test_natural"]
    counts = verify_release(base)
    print("DEMO ONLY | synthetic interface checks, NOT model scores")
    print("release", counts)
    for split in paths:
        metrics = run_eval(base, split, base/"predictions"/f"{split}.pred.jsonl")
        print(split, "rows:", metrics["n"], "aligned")
    print("PASS")


def main():
    arg = argparse.ArgumentParser(description="TruthTrace v1.0 / 本地校验，不访问网络")
    sub = arg.add_subparsers(required=True, dest="cmd")
    sub.add_parser("demo")
    f = sub.add_parser("file")
    f.add_argument("kind", choices=["job","raw","sample","blind","gold","pred"])
    f.add_argument("path", type=Path)
    for name in ("origin","release","score","curve"):
        s = sub.add_parser(name)
        s.add_argument("root", type=Path)
        if name == "score":
            s.add_argument("split", choices=["test_controlled","test_natural"])
            s.add_argument("pred", type=Path)
    a = arg.parse_args()
    try:
        if a.cmd == "demo":
            demo()
            return
        if a.cmd == "file":
            result = {"rows":len(index(read_rows(a.path), a.kind))}
        elif a.cmd == "origin":
            jobs, raw = verify_origin(read_rows(a.root/"jobs.jsonl"), read_rows(a.root/"raw/chains.jsonl"))
            result = {"jobs":len(jobs), "raw":len(raw)}
        elif a.cmd == "release":
            result = verify_release(a.root)
        elif a.cmd == "curve":
            from .verify import verify_gold
            gold = read_rows(a.root/"private/test_natural.gold.jsonl")
            verify_gold(read_rows(a.root/"blind/test_natural.jsonl"), gold, "test_natural")
            result = propagation(gold)
        else:
            result = run_eval(a.root, a.split, a.pred)
    except (ValueError, OSError) as exc:
        arg.exit(1, f"FAIL: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
