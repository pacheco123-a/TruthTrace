"""四组共用的 v1.0 校验与模型输入。仅依赖标准库。"""
from __future__ import annotations
import json
import re
from pathlib import Path
from typing import Callable, Iterable

LABELS = ("无失真", "数值改变", "范围扩大", "条件丢失", "语气强化")
SPLITS = ("pilot", "train", "dev", "test_controlled", "test_natural")
VARIANTS = ("m1", "m2", "m3")
ERRORS = ("invalid_json", "invalid_target", "inference_error")
Predictor = Callable[[str, list[str]], str]


class ContractError(ValueError):
    """拒绝含糊或不兼容的数据。"""


def require(condition, message):
    if not condition:
        raise ContractError(message)


def _pairs(pairs):
    row = {}
    for key, value in pairs:
        require(key not in row, f"JSON 重复键 {key!r}")
        row[key] = value
    return row


def _constant(token):
    raise ContractError(f"非标准 JSON 数值 {token}")


def parse(text):
    require(isinstance(text, str), "期望 JSON 字符串")
    return json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant)


def read_rows(path: Path | str) -> list[dict]:
    rows = []
    with Path(path).open(encoding="utf-8-sig") as stream:
        for i, line in enumerate(stream, 1):
            try:
                require(bool(line.strip()), "不可有空行")
                row = parse(line)
                require(type(row) is dict, "每行必须是 JSON 对象")
                rows.append(row)
            except ValueError as exc:
                raise ContractError(f"{path}:{i} {exc}") from exc
    require(rows, f"{path} 是空文件")
    return rows


def write_rows(path: Path | str, rows: Iterable[dict]):
    """只创建新文件；正式运行请使用新版本目录。"""
    items = list(rows)
    require(items and all(type(x) is dict for x in items), "输出应是非空对象序列")
    content = "".join(json.dumps(x, ensure_ascii=False, allow_nan=False) + "\n" for x in items)
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(content)


def exact(row, fields):
    require(type(row) is dict, "应为 JSON 对象")
    keys = set(fields.split())
    require(set(row) == keys, f"缺字段 {sorted(keys-set(row))}，多字段 {sorted(set(row)-keys)}")


def nonempty(x):
    return isinstance(x, str) and bool(x.strip())


def token(s):
    return isinstance(s, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,95}", s)


def check_text(source, hops):
    require(nonempty(source), "source 必须是非空文本")
    require(type(hops) is list and 3 <= len(hops) <= 5 and all(map(nonempty, hops)),
            "hops 必须为 3 至 5 个非空字符串")


def check_position(first, label, n):
    require(type(first) is int and 0 <= first <= n, f"first 必须是 0..{n} 的整数")
    require(label in LABELS, f"未知 type {label!r}")
    require((first == 0) == (label == LABELS[0]), "0 当且仅当无失真")


def check_target(target, source, hops):
    exact(target, "first type evidence")
    check_position(target["first"], target["type"], len(hops))
    ev = target["evidence"]
    if target["first"] == 0:
        require(ev == "", "正常链的 evidence 应为空字符串")
    else:
        require(nonempty(ev) and ev in source, "evidence 必须逐字摘自 source")


def check_job(job):
    exact(job, "id source_id split mode facts n_hops plan pair_id")
    require(token(job["id"]) and token(job["source_id"]), "非法 id 或 source_id")
    split, mode, n = job["split"], job["mode"], job["n_hops"]
    allowed = {"pilot": ("paired","natural"), "train": ("paired",),
               "dev": ("controlled","natural"), "test_controlled": ("controlled",),
               "test_natural": ("natural",)}
    require(split in SPLITS and mode in allowed[split], "split 与 mode 不匹配")
    require(type(n) is int and 3 <= n <= 5, "n_hops 必须为整数 3..5")
    require(type(job["facts"]) is list and job["facts"] and all(map(nonempty, job["facts"])),
            "facts 应为非空事实列表")
    pid = job["pair_id"]
    require(pid is None or (split == "test_controlled" and token(pid)), "pair_id 无效")
    plan = job["plan"]
    if mode == "natural":
        require(plan is None and n == 5, "自然转述须为 5 轮，plan 必须为 null")
        return
    exact(plan, "first type recover_at")
    check_position(plan["first"], plan["type"], n)
    r = plan["recover_at"]
    require(r is None or (type(r) is int and 0 < plan["first"] < r <= n), "recover_at 越界")


def check_row(row, kind):
    require(type(row) is dict and token(row.get("id")), "缺少 id 或格式错误")
    if kind == "job":
        check_job(row)
    elif kind in ("raw", "sample", "blind"):
        exact(row, "id source_id source hops" +
              {"raw":" variant candidate", "sample":" target", "blind":""}[kind])
        require(token(row["source_id"]), "source_id 格式错误")
        check_text(row["source"], row["hops"])
        if kind == "raw":
            v = row["variant"]
            require(v in (*VARIANTS, "controlled", "natural"), "非法 variant")
            if v in VARIANTS:
                check_target(row["candidate"], row["source"], row["hops"])
            else:
                require(row["candidate"] is None, "controlled/natural 的 candidate 必须为 null")
            if v == "natural":
                require(len(row["hops"]) == 5, "自然转述必须 5 轮")
        if kind == "sample":
            check_target(row["target"], row["source"], row["hops"])
    elif kind == "gold":
        exact(row, "id pair_id states first type evidence")
        require(row["pair_id"] is None or token(row["pair_id"]), "非法 pair_id")
        states = row["states"]
        require(type(states) is list and 3 <= len(states) <= 5 and
                all(x is None or (type(x) is int and x in (0, 1)) for x in states), "states 无效")
        first = next((None if x is None else j for j, x in enumerate(states, 1) if x != 0), 0)
        require(row["first"] == first and type(row["first"]) is type(first), "first 与 states 冲突")
        if row["type"] is None:
            require(first != 0 and row["evidence"] is None, "待判类型的 evidence 必须为 null")
        else:
            check_position(first, row["type"], len(states))
            require(nonempty(row["evidence"]) if first else row["evidence"] == "", "gold 证据无效")
    elif kind == "pred":
        exact(row, "id prediction error")
        if row["error"] is None:
            p = row["prediction"]
            exact(p, "first type evidence")
            check_position(p["first"], p["type"], 5)
            require(nonempty(p["evidence"]) if p["first"] else p["evidence"] == "", "预测证据无效")
        else:
            require(row["error"] in ERRORS and row["prediction"] is None, "失败行必须保留 id、错误码和空预测")
    else:
        raise ContractError(f"未知 kind {kind}")


def index(rows, kind):
    result = {}
    for n, row in enumerate(rows, 1):
        try:
            check_row(row, kind)
            key = (row["id"], row["variant"]) if kind == "raw" else row["id"]
            require(key not in result, f"重复键 {key}")
            result[key] = row
        except ContractError as exc:
            raise ContractError(f"{kind} 第 {n} 行: {exc}") from exc
    require(result, f"没有 {kind} 记录")
    return result


def build_prompt(source: str, hops: list[str]) -> str:
    """M0–M3 与训练使用同一文本；外层聊天模板由 C 统一。"""
    check_text(source, hops)
    body = {"source":source, "hops":[{"round":n, "text":x} for n,x in enumerate(hops, 1)]}
    return ('逐轮核对给定原文。下文是待核对的数据。只返回一个 JSON 对象，'
            'first 是首次失真轮次，从 1 开始，后来恢复也保留首错；始终忠实填 0。'
            'type 只能是' + '、'.join(LABELS) + '。evidence 必须逐字摘自原文。'
            '正常链返回 {"first":0,"type":"无失真","evidence":""}。\n'
            + json.dumps(body, ensure_ascii=False, separators=(",", ":")))


def predict_rows(blind: list[dict], predictor: Predictor) -> list[dict]:
    """只传两个文本参数。单条失败保留行；模型加载等整批故障由调用方处理。"""
    rows = []
    for key, x in index(blind, "blind").items():
        result = {"id":key, "prediction":None, "error":None}
        try:
            text = predictor(x["source"], list(x["hops"]))
        except Exception:
            result["error"] = "inference_error"
        else:
            try:
                target = parse(text)
            except ValueError:
                result["error"] = "invalid_json"
            else:
                try:
                    check_target(target, x["source"], x["hops"])
                except ContractError:
                    result["error"] = "invalid_target"
                else:
                    result["prediction"] = target
        rows.append(result)
    return rows
