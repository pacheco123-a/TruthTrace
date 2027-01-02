"""本地一致性检查。只返回线索，不改写原文、转述或标签。"""
import re
from unicodedata import normalize


def _compact(text):
    return re.sub(r"\s+", "", normalize("NFKC", text))


def repeated_rounds(source, hops):
    """标出和原文或前面某轮仅数字、空白、标点不同的轮次。"""
    seen, rounds = set(), []
    for i, text in enumerate([source, *hops]):
        pattern = re.sub(r"\d+", "#", re.sub(r"[^\w]", "", _compact(text)))
        if pattern in seen:
            rounds.append(i)
        seen.add(pattern)
    return rounds


def _count(text):
    # 只比较单个明确的阿拉伯数字人数或名额。多个数字、日期、复杂单位交给人判断。
    text = _compact(text)
    if len(re.findall(r"\d+", text)) != 1:
        return None
    match = re.search(r"(?<![\d.负+-])(\d{1,8})(?:个人|个名额|人(?!次|民币)|名|位|个座位|席)", text)
    return int(match[1]) if match else None


def audit_candidate(source, hops, candidate, plan, *, check_partial=False):
    """计划、候选答案、正文线索分别记录，避免把计划当成真实首错。"""
    first, label = candidate["first"], candidate["type"]
    numeric_first = None
    warnings = []
    if (first, label) != (plan["first"], plan["type"]):
        warnings.append("候选首错或类型与计划不一致")
    if first and _compact(hops[first - 1]) == _compact(source):
        warnings.append(f"标注的第{first}轮与原文相同")

    values = [_count(text) for text in [source, *hops]]
    if None not in values:
        numeric_first = next((i for i, value in enumerate(values) if value != values[0]), 0)
        if label == "数值改变" and first != numeric_first:
            observed = f"第{numeric_first}轮" if numeric_first else "未观察到变化"
            warnings.append(f"候选标注第{first}轮，正文人数或名额首次变化为{observed}")

    # M1 保留全链可判才提示数量冲突的口径。M3 还核对可单独判定的轮次。
    if numeric_first is not None or (check_partial and values[0] is not None):
        for i, value in enumerate(values[1:], 1):
            if value is None:
                continue
            changed = value != values[0]
            if plan["type"] == "数值改变":
                recovery = plan["recover_at"]
                expected = plan["first"] <= i and (recovery is None or i < recovery)
                if changed != expected:
                    warnings.append(f"第{i}轮数量变化或恢复与计划不一致")
            elif changed and (not first or i < first):
                warnings.append(f"正文第{i}轮已出现数量变化，请核对首错")
                break

    status = "manual_review"
    if warnings:
        status = "warning"
    elif numeric_first is not None and label in ("数值改变", "无失真"):
        status = "no_numeric_conflict"
    return {"status": status, "candidate_first": first, "candidate_type": label,
            "numeric_first": numeric_first, "counts": values, "warnings": warnings}


# 保留已有脚本的导入名。
audit_m1 = audit_candidate
