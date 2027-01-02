"""本地单条预测。演示只回放公开的虚构样例，不读取 private。"""
from ..contract import ContractError, Predictor, index, predict_rows, read_rows
from .batch import EXAMPLES, demo_predictor

CASES = {
    "lib_008_B": "正常 · 图书馆预约",
    "j007": "失真 · 校车复运",
    "lib_008_A": "恢复 · 第二轮漏掉预约，第三轮补回",
    "j005": "格式失败 · 旁听名额",
    "j006": "漏判 · 泳池使用范围",
}
ERROR_TEXT = {
    "invalid_json": "格式错误 · 返回内容不是有效的 JSON",
    "invalid_target": "格式错误 · 请检查字段、首错轮次、类型与原文证据",
    "inference_error": "推理异常 · 本条未获得预测",
}


def inspect_chain(predictor: Predictor, source: str, text: str):
    row = {"id": "ui", "source_id": "ui", "source": source, "hops": text.splitlines()}
    try:
        result, = predict_rows([row], predictor)
    except ContractError as exc:
        return f"输入有误 · {exc}", "", ""
    if code := result["error"]:
        return f"{ERROR_TEXT[code]} ({code})", "", ""
    p = result["prediction"]
    position = f"第 {p['first']} 轮" if p["first"] else "0 · 全程正常"
    return position, p["type"], p["evidence"]


def build_app(predictor: Predictor, *, demo=False):
    import gradio as gr

    mode = "虚构案例回放" if demo else "真实模型推理"
    with gr.Blocks(title=f"TruthTrace · {mode}", analytics_enabled=False) as app:
        gr.Markdown(f"# TruthTrace　/　{mode}")
        initial = ("", "")
        if demo:
            gr.Markdown("使用手写的模拟回复，包含故意保留的错误。选择案例后点击回放。")
            rows = index(read_rows(EXAMPLES / "blind/test_controlled.jsonl"), "blind")

            def choose(key):
                row = rows[key]
                return row["source"], "\n".join(row["hops"]), "", "", ""

            first_key = next(iter(CASES))
            initial = choose(first_key)[:2]
            choice = gr.Radio([(v, k) for k, v in CASES.items()], value=first_key, label="教学案例")
        else:
            gr.Markdown("请粘贴原文及 3 至 5 轮转述。每行一轮，按时间顺序排列，无需编号。")

        with gr.Row():
            with gr.Column(scale=3):
                source = gr.Textbox(value=initial[0], label="原文", lines=2, interactive=not demo)
                hops = gr.Textbox(value=initial[1], label="转述 · 每行一轮", lines=5, interactive=not demo)
                button = gr.Button("回放模拟预测" if demo else "运行模型推理", variant="primary")
            with gr.Column(scale=2):
                outputs = [gr.Textbox(label=label, interactive=False)
                           for label in ("首错轮次 / 状态", "首错类型", "原文证据")]
                gr.Markdown("轮次从 1 开始。即使后续恢复原意，仍保留首错位置。其余轮次需另行核查。")
        if demo:
            choice.change(choose, choice, [source, hops, *outputs], api_name="choose")
        else:
            for box in (source, hops):
                box.input(lambda: ("", "", ""), outputs=outputs)

        def run(original, retellings):
            return inspect_chain(predictor, original, retellings)

        button.click(run, [source, hops], outputs, api_name="inspect")
    return app


def serve(app):
    app.launch(server_name="127.0.0.1", share=False, footer_links=[], run_history=False)


def launch_demo():
    serve(build_app(demo_predictor(), demo=True))
