"""D 负责。批量推理与评分分两步，预测时无 gold 路径。"""
from pathlib import Path
from ..contract import Predictor, predict_rows, read_rows, write_rows
from ..scoring import score


def predict_file(blind_path: Path, pred_path: Path, predictor: Predictor) -> None:
    """每个 id 输出一行。加载权重在上层完成。"""
    write_rows(pred_path, predict_rows(read_rows(blind_path), predictor))


def evaluate(blind_path: Path, gold_path: Path, pred_path: Path, *, split: str) -> dict:
    return score(read_rows(blind_path), read_rows(gold_path), read_rows(pred_path), split)


def launch(predictor: Predictor) -> None:
    """UI 仅接原文、多轮转述与预测器，不能读取盲测 gold。"""
    from .ui import build_app, serve
    serve(build_app(predictor))
