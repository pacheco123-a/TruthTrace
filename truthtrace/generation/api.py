"""A 的单任务生成流程。第一阶段默认回放，不联网。"""
from __future__ import annotations
import os

from ..contract import (Predictor, check_row, check_text, exact, nonempty,
                        predict_rows, require)
from .teachers import DeepSeek, replay


def generate(job: dict, *, student: Predictor | None = None) -> list[dict]:
    """公共接口。仅明确设置 TRUTHTRACE_TEACHER=deepseek 时使用付费接口。"""
    check_row(job, "job")
    mode = os.getenv("TRUTHTRACE_TEACHER", "demo")
    require(mode in ("demo", "deepseek"), "TRUTHTRACE_TEACHER 应为 demo 或 deepseek")
    teacher = replay(job) if mode == "demo" else DeepSeek(os.getenv("DEEPSEEK_API_KEY"))
    return run_job(job, teacher, student=student)


def report(job, teacher):
    reply = teacher("记者", {"facts": job["facts"]})
    exact(reply, "source")
    require(nonempty(reply["source"]), "记者没有返回原文")
    return reply["source"]


def run_job(job, teacher, *, student=None):
    """只调一次记者。每个分支用独立的输入，失败时不返回残缺的版本。"""
    check_row(job, "job")
    if job["pair_id"] is not None and not getattr(teacher, "is_replay", False):
        raise NotImplementedError("首尾相同的可控测试对须按 pair_id 联合生成，暂不支持在线单条运行")
    source = report(job, teacher)
    n = job["n_hops"]
    base = {"id": job["id"], "source_id": job["source_id"], "source": source}

    def row(variant, hops, candidate=None):
        item = dict(base, variant=variant, hops=hops, candidate=candidate)
        check_row(item, "raw")
        require(len(hops) == n, f"{variant} 轮次与任务不符")
        return item

    if job["mode"] == "natural":
        previous, hops = source, []
        for _ in range(n):
            answer = teacher("自然转述", {"text": previous})
            exact(answer, "text")
            previous = answer["text"]
            require(nonempty(previous), "自然转述为空，停止并保留失败记录")
            hops.append(previous)
        return [row("natural", hops)]

    # 只有普通生成器、流量编辑和主编能看见计划。
    brief = {"source": source, "n_hops": n, "plan": job["plan"]}

    def edit(instructions):
        edited = teacher("流量编辑", instructions)
        exact(edited, "hops")
        check_text(source, edited["hops"])
        require(len(edited["hops"]) == n, "流量编辑返回的轮次与任务不符")
        return edited["hops"]

    if job["mode"] == "controlled":
        return [row("controlled", edit(brief))]

    single = teacher("普通生成", brief)
    exact(single, "hops candidate")
    m1 = row("m1", **single)
    instructions = brief
    for attempt in range(3):
        hops = edit(instructions)
        review = dict(brief, hops=hops)
        if student is not None:
            pred = predict_rows([dict(base, hops=hops)], student)[0]
            review["student"] = {"prediction": pred["prediction"], "error": pred["error"]}
        draft = teacher("事实核查员", {"source": source, "hops": hops})
        checked = row("m2", hops, draft)
        if attempt == 0:
            m2 = checked  # 冻结初稿；退回后也不会覆盖。
        decision = teacher("主编", dict(review, draft=draft))
        exact(decision, "action reason candidate")
        require(nonempty(decision["reason"]), "主编未说明理由")
        if decision["action"] == "accept":
            target = decision["candidate"]
            m3 = row("m3", list(hops), target)
            require(all(target[k] == job["plan"][k] for k in ("first", "type")),
                    "主编接受了与计划冲突的结果，请人工复核")
            return [m1, m2, m3]
        require(decision["action"] in ("reject", "rewrite") and decision["candidate"] is None,
                "主编的退回或拒收格式错误")
        if decision["action"] == "reject" or attempt == 2:
            raise ValueError(f"{job['id']} 整组未通过审核，原因为 {decision['reason']}")
        instructions = dict(brief, previous=hops, feedback=decision["reason"])
