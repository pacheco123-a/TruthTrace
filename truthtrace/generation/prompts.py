"""先读四个角色，再看普通对照组和自然组。每次都开启独立对话。"""
import json

from ..contract import LABELS, build_prompt

VERSION = "a-pilot-2"
TARGET = (
    'first 为首次失真轮次（从 1 起，恢复也保留首错）。type 取 '
    + '、'.join(LABELS)
    + '。evidence 只从 source 连续、逐字复制，保留原有空格和数字，优先选能证明错误的短语。'
    '例如原文“限24人”，转述“限36人”，证据应为“限24人”。禁止摘录转述中改过的值。全程忠实用 '
    '{"first":0,"type":"无失真","evidence":""}。'
)
CHAIN = (
    "生成恰好 n_hops 轮自然的中文转述，数组里不放原文，不加轮次、角色、引号或点评。"
    "设想通知依次传给班委、群里的同学、室友。每轮用自己的话复述上一句，"
    "交替变换主语、语序和句式，不照抄、不只换数字或标点。"
    "例如‘报名须带学生证’可转述为‘想报名的同学得带上学生证’，再说‘带好学生证才能报名’。"
    "不得编造背景、改变时间、凭空增加限制或改变确定程度，除非计划明确要求。"
    "hops[0] 是第1轮，hops[1] 是第2轮。只在 plan.first 指定轮次首次引入 plan.type，"
    "之前忠实；后续延续同一变化，不再叠加新错。若 recover_at 非空，从该轮起恢复原意。"
    "first 为 0 时全程忠实。"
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
        "正常同义改写不算错。证据只摘原文中相关的连续短语，保留空格，不摘失真后的词。"
        "按用户要求只返回 JSON。"
    ),
    "主编": (
        "你是主编。先独立逐轮比较 source 与 hops，找出实际首错、类型和恢复轮次，再核对计划。"
        "draft 和可选的 student 都只是参考。只返回一个 JSON 对象，严格选择下列一种。"
        "① 正文符合计划就 accept。若只有标签或证据有误，直接在 candidate 纠正，绝不退回正文。"
        "整句 source 也是有效证据，可缩短为原文中的关键短语。"
        + TARGET
        + '例如 source 为“报名限24人。”、第2轮改为36人时，'
        '{"action":"accept","reason":"第2轮首次改变人数上限",'
        '"candidate":{"first":2,"type":"数值改变","evidence":"限24人"}}。'
        '② 仅在转述正文需要改写时用 rewrite，指出具体轮次和改法，candidate 必须是 JSON null。'
        '例如 {"action":"rewrite","reason":"应在第2轮首次失真，第1轮请保留原意","candidate":null}。'
        '③ 首错歧义或多处同时出错无法可靠判定时，'
        '{"action":"reject","reason":"两处事实同时首次改变","candidate":null}。'
    ),
    "普通生成": (
        "一次完成转述及对实际转述的标注。" + CHAIN
        + "写完后从第1轮起重新对照原文检查。candidate 必须描述实际写出的 hops，不能照抄 plan。"
        + TARGET
        + '只返回 JSON，例如 {"hops":["第一句","第二句","第三句"],'
        '"candidate":{"first":0,"type":"无失真","evidence":""}}。'
    ),
    "自然转述": '转述给同学，保持原意。只返回 JSON，例如 {"text":"转述后的正文"}。',
}


def messages(role, data):
    # 重试提示由本地校验器给出，单独放在 system 中，不把上次回答拼进对话。
    data = dict(data)
    hint = data.pop("_format_hint", "")
    if role == "事实核查员":
        body = build_prompt(data["source"], data["hops"])
    elif role == "自然转述":
        body = data["text"]
    else:
        body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return [{"role": "system", "content": PROMPTS[role] + hint},
            {"role": "user", "content": body}]
