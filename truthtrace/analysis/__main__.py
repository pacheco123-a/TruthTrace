"""从项目根目录执行 python -m truthtrace.analysis --help。"""
import argparse
from pathlib import Path

from .api import launch
from .batch import EXAMPLES, demo_predictor, predict_run, score_run
from .report import pct


def main():
    parser = argparse.ArgumentParser(description="TruthTrace D · 离线评估与本地案例")
    commands = parser.add_subparsers(dest="cmd", required=True)
    demo = commands.add_parser("demo", help="回放虚构预测并生成报告")
    demo.add_argument("--out", type=Path, default=Path("outputs/demo"), help="新目录")
    ui = commands.add_parser("ui", help="在本机启动 Gradio")
    mode = ui.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="虚构案例回放")
    mode.add_argument("--run-dir", type=Path, help="C 的模型运行目录")
    predict = commands.add_parser("predict", help="用 C 的预测器生成并锁定两套预测")
    predict.add_argument("blind_dir", type=Path)
    predict.add_argument("run_dir", type=Path)
    score = commands.add_parser("score", help="收到 gold 后核对锁定记录并评分")
    score.add_argument("root", type=Path, help="例如 data/v1")
    score.add_argument("run", type=Path, help="例如 outputs/v1_M3_s42_01")
    args = parser.parse_args()
    try:
        if args.cmd == "ui" and args.demo:
            from .ui import launch_demo
            launch_demo()
            return
        if args.cmd in ("ui", "predict"):
            from ..model.api import load_predictor
            predictor = load_predictor(args.run_dir)
            if args.cmd == "ui":
                launch(predictor)
            else:
                run = Path("outputs") / args.run_dir.resolve().name
                predict_run(args.blind_dir, run, predictor)
                print("两套预测已锁定", run / "predictions.lock.json")
            return
        if args.cmd == "demo":
            print("DEMO ONLY | 虚构样例联调，不计入实验成绩")
            run = args.out
            predict_run(EXAMPLES / "blind", run, demo_predictor())
            metrics = score_run(EXAMPLES, run, run / "propagation.json", demo=True)
        else:
            run = args.run
            curve = run.parent / args.root.resolve().name / "propagation.json"
            metrics = score_run(args.root, run, curve)
        for split, stats in metrics.items():
            print(split, "首错准确率", pct(stats["first_accuracy"]),
                  "位置可判", stats["n_first"], "类型可判", stats["n_type"])
        print("报告", run / "report.html")
    except (ValueError, OSError, NotImplementedError, ImportError) as exc:
        parser.exit(1, f"无法完成操作 · {exc}\n")


if __name__ == "__main__":
    main()
