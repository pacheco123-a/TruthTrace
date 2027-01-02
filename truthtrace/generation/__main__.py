"""在 TruthTrace 根目录执行 python -m truthtrace.generation demo。"""
import argparse
import getpass
import os
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from time import perf_counter

from ..contract import index, read_rows, write_rows
from ..verify import verify_origin
from .api import report, run_job
from .prompts import VERSION
from .teachers import EXAMPLES, DeepSeek, replay


def api_key():
    key = os.getenv("DEEPSEEK_API_KEY")
    if key:
        return key
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError("请在本机 PowerShell 运行，或配置 DEEPSEEK_API_KEY")
    return getpass.getpass("粘贴 DeepSeek API Key 后回车（输入不显示，仅本次有效）> ").strip()


def trace(teacher, job, events, step):
    counts = Counter()
    model = getattr(teacher, "model", "offline-replay")

    def ask(role, data):
        counts[role] += 1
        variant = {"记者": "source", "普通生成": "m1", "自然转述": "natural",
                   "主编": "m3"}.get(role, "m2" if counts[role] == 1 else "m3")
        event = dict(id=job["id"], variant=variant, role=role, model=model,
                     prompt_version=VERSION, attempt=1 if variant == "natural" else counts[role],
                     request=data)
        if variant == "natural":
            event["round"] = counts[role]
        if step:
            print(f"\n{role} 这次能看见 {data}")
            input("按回车看这一步的输出 > ")
        start = perf_counter()
        try:
            result = teacher(role, data)
            event["result"] = result
        except Exception as exc:
            event["error"] = type(exc).__name__
            raise
        finally:
            event["elapsed_ms"] = round((perf_counter() - start) * 1000)
            event.update(getattr(teacher, "usage", {"estimate_cny": 0}))
            events.append(event)
        if step:
            print(f"{role} 返回 {result}")
        return result

    return ask


def show(rows):
    print(f"\n{rows[0]['id']} 原文  {rows[0]['source']}")
    name = {"m1": "普通生成", "m2": "核查初稿", "m3": "主编审核", "natural": "自然接力"}
    for row in rows:
        print(f"  {row['variant']} {name[row['variant']]}")
        for i, text in enumerate(row["hops"], 1):
            print(f"    第{i}轮  {text}")
        ans = row["candidate"]
        if ans is None:
            print("    未提供候选答案，留给人工标注")
        elif ans["first"] == 0:
            print("    候选判断为无失真")
        else:
            print(f"    候选首错在第{ans['first']}轮，{ans['type']}，原文证据“{ans['evidence']}”")


def run(mode, step=False):
    examples = index(read_rows(EXAMPLES / "jobs.jsonl"), "job")
    ids = {"demo": ["j001", "j008"], "probe": ["j001"],
           "paired": ["j001"], "natural": ["j008"]}[mode]
    jobs = [dict(examples[key], split="pilot") for key in ids]
    live = mode != "demo"
    client = None
    if live:
        limit = {"probe": 1, "paired": 11, "natural": 6}[mode]
        print(f"联网试跑 {DeepSeek.model}，仅发送虚构教学材料，最多 {limit} 次请求，可能计费。")
        client = DeepSeek(api_key())
    else:
        print("离线回放 | 手写教学样例 | 0 次联网，不计费，不用于实验")
    name = f"a_{mode}_{datetime.now():%Y%m%d_%H%M%S_%f}"
    root = Path("outputs") / name
    log = Path("logs") / name / "events.jsonl"
    events, rows = [], []
    try:
        for job in jobs:
            ask = trace(client or replay(job), job, events, step)
            if mode == "probe":
                source = report(job, ask)
                print(f"API PASS | 记者原文  {source}")
                return
            group = run_job(job, ask)
            show(group)
            rows.extend(group)
        verify_origin(jobs, rows)
        write_rows(root / "jobs.jsonl", jobs)
        write_rows(root / "raw/chains.jsonl", rows)
        print(f"\nPASS | {len(jobs)} 个任务，{len(rows)} 行 raw | 仅限联调")
        print(f"结果  {root / 'raw/chains.jsonl'}")
        print(f"复查  python -m truthtrace.check origin {root}")
    except Exception as exc:
        events.append({"id": job["id"], "status": "failed", "error": type(exc).__name__,
                       "reason": str(exc) if isinstance(exc, (ValueError, RuntimeError)) else "运行中断"})
        raise
    finally:
        if events:
            write_rows(log, events)
            print(f"日志  {log}")
            calls = [e for e in events if "role" in e]
            if live and calls and all("estimate_cny" in e for e in calls):
                cost = sum(e["estimate_cny"] for e in calls)
                print(f"共 {len(calls)} 次请求，按高峰未命中价估算 {cost:.6f} 元，以账单为准")


def main():
    parser = argparse.ArgumentParser(description="A 第一阶段。默认离线，其他模式使用 DeepSeek 计费接口。")
    parser.add_argument("mode", choices=["demo", "probe", "paired", "natural"],
                        nargs="?", default="demo", help="回放 / 只试记者 / 生成三版 / 自然接力")
    parser.add_argument("--step", action="store_true", help="在每个角色回答前暂停，观察它能看到的内容")
    args = parser.parse_args()
    try:
        run(args.mode, args.step)
    except (ValueError, RuntimeError, OSError, EOFError, KeyError, TypeError) as exc:
        parser.exit(1, f"FAIL | {exc}\n")


if __name__ == "__main__":
    main()
