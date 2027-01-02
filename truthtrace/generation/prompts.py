"""先读四个角色，再看普通对照组和自然组。每次都开启独立对话。"""
import json

from ..contract import LABELS, build_prompt

VERSION = "a-pilot-1"
TARGET = (
    'first 为首次失真轮次（从 1 起，恢复也保留首错）。type 取 '
    + '、'.join(LABELS)
    + '。evidence 逐字摘自原文连续片段。全程忠实用 '
    '{"first":0,"type":"无失真","evidence":""}。'
)
CHAIN = (
    "严格生成 n_hops 轮中文转述，不含原文和轮次前缀。"
    "按 plan.first 指定的轮次引入且仅引入 plan.type，之前各轮忠实。"
    "若 recover_at 非空，从该轮起恢复原意，否则延续变化。first 为 0 时全程忠实。"
)

PROMPTS = {
    "记者": (
        "把 facts 写成一句简短自然的虚构校园通知。保留时间、数字、对象、必要条件和确定程度，"
        '不补充背景。只返回 JSON，例如 {"source":"校医院周三开放。"}。'
    ),
    "流量编辑": (
        "你是流量编辑，措辞自然，改动要细微。若有退回意见，按意见重新写整条链。"
        + CHAIN + '只返回 JSON，例如 {"hops":["第一句","第二句","第三句"]}。'
    ),
    "事实核查员": (
        "逐轮与原文比对。留意数字、适用对象、必需条件和确定程度。"
        "正常同义改写不算错。按用户要求只返回 JSON。"
    ),
    "主编": (
        "独立复核 source、hops 与计划。检查首错、类型、证据和恢复轮次。"
        "核查员的 draft 和可选的 student 都可能有错。不得按计划直接填答案。"
        "链符合计划时，修正标签并 accept。可修复的链用 rewrite，明确指出要改的地方。"
        "多处同时失真或无法判断用 reject。后两者 candidate 为 null。"
        + TARGET + '只返回 JSON，例如 {"action":"accept","reason":"各轮均忠实",'
        '"candidate":{"first":0,"type":"无失真","evidence":""}}。'
    ),
    "普通生成": (
        "一次完成转述及对实际转述的标注。" + CHAIN + TARGET
        + '只返回 JSON，例如 {"hops":["第一句","第二句","第三句"],'
        '"candidate":{"first":0,"type":"无失真","evidence":""}}。'
    ),
    "自然转述": '转述给同学，保持原意。只返回 JSON，例如 {"text":"转述后的正文"}。',
}


def messages(role, data):
    if role == "事实核查员":
        body = build_prompt(data["source"], data["hops"])
    elif role == "自然转述":
        body = data["text"]
    else:
        body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return [{"role": "system", "content": PROMPTS[role]},
            {"role": "user", "content": body}]
