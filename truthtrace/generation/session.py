"""一次任务内的模型调用、结构校验、费用记录与有限重试。"""
from collections import Counter
from json import JSONDecodeError
from time import perf_counter

from ..contract import ContractError, check_target, check_text, exact, nonempty, require
from .audit import audit_candidate, repeated_rounds
from .prompts import VERSION

LIMITS = {"paired": 11, "probe": 1, "natural": 6, "controlled": 2}
# 给本轮后续角色预留请求次数，避免费用耗尽时启动一条注定跑不完的链。
AFTER = {"记者": 4, "普通生成": 3, "流量编辑": 2, "事实核查员": 1, "主编": 0}


def validate_reply(role, data, result):
    """只校验格式和证据出处。正文是否符合计划由后续审核处理。"""
    if role in ("记者", "自然转述"):
        field = "source" if role == "记者" else "text"
        exact(result, field)
        require(nonempty(result[field]), f"{field} 不能为空")
    elif role in ("普通生成", "流量编辑"):
        exact(result, "hops candidate" if role == "普通生成" else "hops")
        check_text(data["source"], result["hops"])
        require(len(result["hops"]) == data["n_hops"], "转述轮次与任务不符")
        if role == "普通生成":
            check_target(result["candidate"], data["source"], result["hops"])
    elif role == "事实核查员":
        check_target(result, data["source"], data["hops"])
    elif role == "主编":
        exact(result, "action reason candidate")
        require(nonempty(result["reason"]), "主编未说明理由")
        require(result["action"] in ("accept", "rewrite", "reject"), "主编 action 无效")
        if result["action"] == "accept":
            check_target(result["candidate"], data["source"], data["hops"])
        else:
            require(result["candidate"] is None, "rewrite 和 reject 的 candidate 必须为 null")


class Session:
    def __init__(self, teacher, job, events=None, step=False, *, mode=None):
        self.teacher = teacher
        self.job = job
        self.events = events if events is not None else []
        self.verbose = events is not None or step
        self.step = step
        self.is_replay = getattr(teacher, "is_replay", False) is True
        model = getattr(teacher, "model", None)
        self.model = model if isinstance(model, str) else "offline-replay"
        self.mode = mode or job["mode"]
        self.turns = Counter()
        self.remaining = LIMITS[self.mode]

    def __call__(self, role, data):
        self.turns[role] += 1
        turn = self.turns[role]
        variant = {"记者": "source", "普通生成": "m1", "自然转述": "natural",
                   "主编": "m3"}.get(role, "m2" if turn == 1 else "m3")
        if self.mode == "controlled" and role == "流量编辑":
            variant = "controlled"
        reserve = AFTER[role] if self.mode == "paired" else 0
        require(self.remaining > reserve, "剩余请求次数不足以完成审核，整组停止")
        hint = ""
        for attempt in range(1, 4):
            event = dict(id=self.job["id"], variant=variant, role=role,
                         model=self.model,
                         prompt_version=VERSION, attempt=attempt, request=data)
            if role == "自然转述":
                event["round"] = turn
            elif role in ("流量编辑", "事实核查员", "主编"):
                event["review_round"] = turn
            if hint:
                event["format_hint"] = hint
            if self.step:
                print(f"\n{role} 这次能看见 {data}")
                input("按回车看这一步的输出 > ")
            self.remaining -= 1
            start = perf_counter()
            try:
                response = self.teacher(role, dict(data, _format_hint=hint) if hint else data)
                event["result"] = response
                validate_reply(role, data, response)
            except (ContractError, JSONDecodeError) as exc:
                retry = self.mode == "paired" and attempt < 3 and self.remaining > reserve
                event.update(error=type(exc).__name__, error_kind="format",
                             reason=str(exc), will_retry=retry)
                if not retry:
                    raise ContractError(f"{role} 输出不合规（第 {attempt} 次），{exc}") from exc
                # 固定提示，避免把异常文本、标签或其他角色的回答泄露给核查员。
                hint = "\n上次回复未通过校验。请根据原输入重新返回完整 JSON，检查字段、类型和原文证据。"
                if role == "主编":
                    hint += ("若正文正确请 accept 并直接给出合法标签，证据只能逐字复制 source。"
                             "若需改正文或拒收，candidate 必须为 null，不能同时给出答案。")
                if self.verbose:
                    print(f"{role} 输出格式错误（{exc}），仅重试该角色，第 {attempt}/2 次")
                continue
            except Exception as exc:
                event.update(error=type(exc).__name__, error_kind="technical", will_retry=False)
                raise
            finally:
                event["elapsed_ms"] = round((perf_counter() - start) * 1000)
                usage = getattr(self.teacher, "usage", None)
                event.update(usage if isinstance(usage, dict) else {"estimate_cny": 0})
                self.events.append(event)

            if self.step:
                print(f"{role} 返回 {response}")
            if role in ("普通生成", "流量编辑"):
                repeated = repeated_rounds(data["source"], response["hops"])
                event["repeated_rounds"] = repeated
                if repeated and self.verbose:
                    rounds = "、".join(map(str, repeated))
                    print(f"{role} 措辞提示 | 第 {rounds} 轮与原文或前轮句式重复")
            if role == "普通生成" or (role == "主编" and response["action"] == "accept"):
                hops = response["hops"] if role == "普通生成" else data["hops"]
                audit = audit_candidate(data["source"], hops, response["candidate"], data["plan"],
                                        check_partial=variant == "m3")
                event[f"{variant}_check"] = audit
                note = "，".join(audit["warnings"]) or (
                    "未发现数量冲突" if audit["status"] == "no_numeric_conflict" else "需人工核对语义")
                # 在格式重试循环的异常处理之外拦截，保留主编原始回复，不追加请求。
                if variant == "m3" and audit["warnings"]:
                    reason = f"{self.job['id']} M3 一致性冲突，整组停止，请人工复核。{note}"
                    event.update(error="ContractError", error_kind="consistency",
                                 reason=reason, will_retry=False)
                    raise ContractError(reason)
                if self.verbose:
                    print(f"{variant.upper()} 一致性检查 | {note}，保留原始候选标签")
            return response
