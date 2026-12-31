"""在 B 的隔离环境核对跨文件关系。C 的预测流程不导入、读取盲测答案。"""
from collections import defaultdict
from pathlib import Path
from .contract import VARIANTS, check_target, index, read_rows, require


def same(keys, expected, name):
    a, b = set(keys), set(expected)
    require(a == b, f"{name} 键不匹配，缺 {sorted(b-a)[:5]}，多 {sorted(a-b)[:5]}")


def verify_origin(jobs, raw):
    tasks = index(jobs, "job")
    records = index(raw, "raw")
    expected = set()
    by_event, originals, families = {}, {}, {}
    for key, job in tasks.items():
        sid, split = job["source_id"], job["split"]
        require(by_event.setdefault(sid, split) == split, f"{sid} 跨集合泄漏")
        variants = VARIANTS if job["mode"] == "paired" else (job["mode"],)
        for v in variants:
            expected.add((key, v))
            require((key, v) in records, f"缺 {key}/{v}")
            r = records[key, v]
            require(r["source_id"] == sid and len(r["hops"]) == job["n_hops"], f"{key} 事件或轮次不符")
            require(originals.setdefault(key, r["source"]) == r["source"], f"{key} 三版原文不一致")
            normalized = "".join(r["source"].split()).casefold()
            require(families.setdefault(normalized, sid) == sid, f"{key} 同文不同 source_id")
    same(records, expected, "raw")
    return tasks, records


def verify_gold(blind, gold, split):
    require(split in ("test_controlled","test_natural"), "只接受两个测试集名")
    x, g = index(blind, "blind"), index(gold, "gold")
    same(g, x, "gold")
    pairs = defaultdict(list)
    for key, item in x.items():
        ans = g[key]
        require(len(ans["states"]) == len(item["hops"]), f"{key} states 长度不符")
        if ans["type"] is not None:
            check_target({k:ans[k] for k in ("first","type","evidence")}, item["source"], item["hops"])
        if split == "test_natural":
            require(len(item["hops"]) == 5 and ans["pair_id"] is None, f"{key} 自然组轮次或配对错误")
        else:
            require(ans["type"] is not None and None not in ans["states"], f"{key} 可控组标签不全")
        if ans["pair_id"] is not None:
            pairs[ans["pair_id"]].append(key)
    for pid, keys in pairs.items():
        require(len(keys) == 2, f"{pid} 对照样本数不是 2")
        a, b = [x[k] for k in keys]
        require(a["source_id"] == b["source_id"] and a["source"] == b["source"] and
                len(a["hops"]) == len(b["hops"]) and a["hops"][-1] == b["hops"][-1] and
                a["hops"] != b["hops"], f"{pid} 首尾、长度或中间过程不合规")
        require(sorted(g[k]["first"] for k in keys)[0] == 0 and max(g[k]["first"] for k in keys) > 0
                and all(g[k]["states"][-1] == 0 for k in keys), f"{pid} 须含正常链与恢复链")
    return x, g, pairs


def verify_release(root: Path):
    root = Path(root)
    jobs, raw = verify_origin(read_rows(root/"jobs.jsonl"), read_rows(root/"raw/chains.jsonl"))
    decisions = index(read_rows(root/"private/decisions.jsonl"), "gold")
    same(decisions, [k for k, job in jobs.items() if job["split"] in
                     ("dev", "test_controlled", "test_natural")], "decisions")
    counts = {}
    for part, v in [("train", m) for m in VARIANTS] + [
            ("dev", None), ("test_controlled", None), ("test_natural", None)]:
        test = part.startswith("test_")
        name = part + (f"_{v}" if v else "")
        path = root/("blind" if test else "processed")/(name+".jsonl")
        rows = read_rows(path)
        data = index(rows, "blind" if test else "sample")
        wanted = [i for i,job in jobs.items() if job["split"] == part]
        same(data, wanted, name)
        counts[name] = len(rows)
        for key, row in data.items():
            origin = raw[key, v or jobs[key]["mode"]]
            require(all(row[k] == origin[k] for k in ("source_id","source","hops")),
                    f"{key} 文本不匹配，先回到 raw 修订")
            if v:
                require(row["target"] == origin["candidate"], f"{key}/{v} 候选标签与训练标签不同")
            if part == "dev":
                d = decisions[key]
                require(d["pair_id"] is None and len(d["states"]) == len(row["hops"])
                        and all(row["target"][k] == d[k] for k in ("first","type","evidence")),
                        f"{key} 验证集与人工裁定不一致")
        if test:
            _, gold, _ = verify_gold(rows, read_rows(root/"private"/f"{part}.gold.jsonl"), part)
            for key, ans in gold.items():
                require(ans["pair_id"] == jobs[key]["pair_id"], f"{key} pair_id 不一致")
                require(ans == decisions[key], f"{key} 测试答案与人工裁定不一致")
            if part == "test_natural":
                require(len({r["source_id"] for r in rows}) == len(rows), "自然测试事件应独立")
    return counts
