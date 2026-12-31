"""统一的逐 ID 参考评分。D 可在此基础上输出图表，不要另定计算口径。"""
from .contract import LABELS, check_target, index
from .verify import same, verify_gold


def ratio(n, d):
    return n / d if d else None


def score(blind: list[dict], gold: list[dict], predictions: list[dict], split: str) -> dict:
    x, g, pairs = verify_gold(blind, gold, split)
    preds = index(predictions, "pred")
    same(preds, x, "pred")
    valid = {}
    for key, row in preds.items():
        p = row["prediction"]
        if p is not None:
            check_target(p, x[key]["source"], x[key]["hops"])
            valid[key] = p
    positions = [k for k in g if g[k]["first"] is not None]
    changed = [k for k in positions if g[k]["first"] > 0]
    clean = [k for k in positions if g[k]["first"] == 0]
    types = [k for k in g if g[k]["type"] is not None]
    hits = {k for k in positions if k in valid and valid[k]["first"] == g[k]["first"]}
    label_stats = {}
    for label in LABELS:
        actual = {k for k in types if g[k]["type"] == label}
        called = {k for k in types if k in valid and valid[k]["type"] == label}
        label_stats[label] = {
            "n":len(actual),
            "f1":ratio(2 * len(actual & called), len(actual) + len(called)) if actual else None
        }
    f1s = [v["f1"] for v in label_stats.values() if v["n"]]
    errors = [p["error"] for p in preds.values()]
    return {
        "split":split, "n":len(x), "n_first":len(positions), "n_type":len(types),
        "n_distorted":len(changed), "n_clean":len(clean), "n_pairs":len(pairs),
        "first_accuracy":ratio(len(hits), len(positions)),
        "distorted_first_accuracy":ratio(len(hits.intersection(changed)), len(changed)),
        "macro_f1":ratio(sum(f1s), len(f1s)), "by_type":label_stats,
        "false_positive_rate":ratio(sum(k in valid and valid[k]["first"] > 0 for k in clean), len(clean)),
        "pair_accuracy":ratio(sum(set(keys) <= hits for keys in pairs.values()), len(pairs)),
        "format_error_rate":ratio(sum(e in ("invalid_json", "invalid_target") for e in errors), len(x)),
        "inference_error_rate":ratio(errors.count("inference_error"), len(x))
    }


def propagation(gold: list[dict]) -> list[dict]:
    """仅用于自然组人工 gold。调用前由 verify_gold 对照 blind。"""
    rows = list(index(gold, "gold").values())
    if any(len(r["states"]) != 5 or r["pair_id"] is not None for r in rows):
        raise ValueError("仅使用 5 轮自然组记录")
    whole = [r for r in rows if None not in r["states"]]
    stats = []
    for t in range(1, 6):
        flags = [r["states"][t-1] for r in rows if r["states"][t-1] is not None]
        stats.append({"round":t,"n_current":len(flags),"n_complete":len(whole),
                      "current":ratio(sum(flags),len(flags)),
                      "cumulative":ratio(sum(1 in r["states"][:t] for r in whole),len(whole)),
                      "first_count":sum(r["first"] == t for r in rows)})
    return stats
