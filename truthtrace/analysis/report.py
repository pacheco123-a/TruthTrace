"""自包含的本地报告。展示层才把比例转换为百分比。"""
from html import escape

from ..contract import LABELS, index, read_rows

NAMES = {"test_controlled": "可控组", "test_natural": "自然组"}
RATES = {
    "first_accuracy": "首错准确率", "distorted_first_accuracy": "失真链首错准确率",
    "macro_f1": "宏平均 F1", "false_positive_rate": "正常链误报率",
    "pair_accuracy": "成对正确率", "format_error_rate": "格式失败率",
    "inference_error_rate": "推理异常率",
}
COUNTS = {"n": "总量", "n_first": "位置可判", "n_type": "类型可判",
          "n_distorted": "失真链", "n_clean": "正常链", "n_pairs": "对照对数"}


def pct(value):
    return "—" if value is None else f"{value:.1%}"


def table(headers, rows):
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in row)
                   + "</tr>" for row in rows)
    return f"<div class='scroll'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def chart(curve):
    parts = ['<svg viewBox="0 0 520 243" role="img" aria-label="自然组各轮失真率，数值见下表">']
    for i in range(5):
        y = 204 - i * 46
        parts.append(f'<path stroke="#d6e3e4" d="M56 {y}H490"/>'
                     f'<text x="44" y="{y+4}" text-anchor="end">{i*25}%</text>'
                     f'<text x="{64+i*104}" y="232" text-anchor="middle">第 {i+1} 轮</text>')
    for field, color, dash in (("current", "#00796b", "none"), ("cumulative", "#c04b1f", "6 5")):
        previous = None
        for row in curve:
            if row[field] is None:
                previous = None  # 无分母的轮次断开，不能显示成 0。
                continue
            x, y = 64 + (row["round"] - 1) * 104, 204 - row[field] * 184
            if previous:
                parts.append(f'<path d="M{previous}L{x} {y}" stroke="{color}" '
                             f'stroke-dasharray="{dash}" stroke-width="3"/>')
            radius = 6 if field == "current" else 3
            parts.append(f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{color}"/>')
            previous = f"{x} {y}"
    return "".join(parts) + "</svg>"


def review_rows(root, run, split):
    gold = index(read_rows(root / f"private/{split}.gold.jsonl"), "gold")
    preds = index(read_rows(run / f"{split}.pred.jsonl"), "pred")
    for key, g in gold.items():
        p = preds[key]["prediction"]
        notes = []
        if not p:
            notes.append(preds[key]["error"])
        elif g["first"] is not None and p["first"] != g["first"]:
            notes.append("位置误判")
        if p and g["type"] is not None and p["type"] != g["type"]:
            notes.append("类型误判")
        if g["first"] is None:
            notes.append("首错未定")
        elif g["type"] is None:
            notes.append("类型未定")
        if g["first"] and 0 in g["states"][g["first"]:]:
            notes.append("人工标注有恢复")
        if notes:
            prediction = f'{p["first"]} · {p["type"]}' if p else "—"
            yield NAMES[split], key, prediction, " / ".join(notes)


def render_report(root, run, metrics, curve, *, demo):
    title = "虚构样例联调 · 不计入实验成绩" if demo else f"离线评估 · {escape(run.name)}"
    groups = list(metrics.values())
    headings = ["指标", *NAMES.values()]
    rates = table(headings, ([name, *(pct(m[k]) for m in groups)] for k, name in RATES.items()))
    counts = table(["样本量", *NAMES.values()],
                   ([name, *(m[k] for m in groups)] for k, name in COUNTS.items()))
    labels = table(["类型", "可控组 n", "F1", "自然组 n", "F1"],
                   ([label, *(v for m in groups for v in
                              (m["by_type"][label]["n"], pct(m["by_type"][label]["f1"])))]
                    for label in LABELS))
    rounds = table(["轮次", "本轮", "可判 n", "累计", "完整 n", "首错数"],
                   ((r["round"], pct(r["current"]), r["n_current"], pct(r["cumulative"]),
                     r["n_complete"], r["first_count"]) for r in curve))
    cases = [row for split in metrics for row in review_rows(root, run, split)]
    reviews = table(["测试集", "样本 ID", "预测轮次 · 类型", "复核原因"], cases) if cases else "无待复核案例"
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>TruthTrace | {title}</title>
<style>
*{{box-sizing:border-box}}body{{margin:auto;max-width:1160px;padding:4vw 3vw;background:#f1f5f5;color:#183547;
font:15px/1.6 "Segoe UI","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}}
header,b{{color:#00796b;font-weight:bold}}h1{{font-size:clamp(24px,4vw,36px);margin:6px 0}}
h2{{font-size:19px;margin:0 0 12px}}p,svg{{color:#496476;fill:currentColor}}svg{{font-size:13px;width:100%}}
main{{display:grid;grid-template-columns:1fr 1fr;gap:18px}}section{{min-width:0;background:white;padding:22px;
border:1px solid #dbe5e6;border-radius:15px}}.scroll{{overflow:auto}}table{{width:100%;border-collapse:collapse;
white-space:nowrap;font-size:14px}}th,td{{text-align:right;border-bottom:1px solid #e7efef;padding:7px}}
th:first-child,td:first-child{{text-align:left}}th{{background:#f1f7f7}}em{{font-style:normal;color:#b84117}}
section:last-child{{grid-column:1/-1}}@media(max-width:850px){{main{{grid-template-columns:1fr}}}}
</style><header>TruthTrace　/　评估报告</header><h1>{title}</h1>
<p>两套测试按 ID 独立对齐。可判样本中的失败记录保留在分母内。横线表示没有可用分母。</p>
<main><section><h2>两组指标</h2>{rates}</section><section><h2>有效样本量</h2>{counts}
<p>首错准确率包括正常链。成对正确要求两条链同时定位正确。</p></section>
<section><h2>自然组传播曲线</h2><b>━━ 本轮失真率</b>　　 <em>┅┅ 累计失真率</em>
{chart(curve)}{rounds}<p>仅使用人工逐轮状态。本轮统计可判链，累计只统计五轮完整链。两条线重合时显示双色。</p></section>
<section><h2>各类支持数与 F1</h2>{labels}<p>类型未定的链仍可参与位置评分。宏平均只纳入有真实样本的类别。</p></section>
<section><h2>案例复核</h2>{reviews}<p>轮次 0 表示预测全程正常。恢复情况来自人工逐轮标注。</p></section></main></html>"""
