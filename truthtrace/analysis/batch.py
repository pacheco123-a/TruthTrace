"""两套测试一起锁定。仅评分阶段接收含 private 的数据根目录。"""
import hashlib
import json
from pathlib import Path

from ..contract import Predictor, index, parse, read_rows, require
from ..scoring import propagation
from ..verify import same, verify_gold
from .api import evaluate, predict_file
from .report import render_report

SPLITS = ("test_controlled", "test_natural")
EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def demo_predictor() -> Predictor:
    """按文本回放虚构预测，包括故意的误判和坏 JSON。无 gold 依赖。"""
    replies = {}
    for split in SPLITS:
        blind = index(read_rows(EXAMPLES / f"blind/{split}.jsonl"), "blind")
        preds = index(read_rows(EXAMPLES / f"predictions/{split}.pred.jsonl"), "pred")
        same(preds, blind, "pred")
        for key, row in blind.items():
            pred = preds[key]
            require(pred["error"] in (None, "invalid_json"), f"{key} 未支持的演示错误")
            text = "invalid JSON" if pred["error"] else json.dumps(pred["prediction"], ensure_ascii=False)
            prompt = row["source"], tuple(row["hops"])
            require(replies.setdefault(prompt, text) == text, f"{key} 相同正文的模拟回复冲突")

    def replay(source, hops):
        return replies[source, tuple(hops)]

    return replay


def _write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(content + "\n")


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2)


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _check_lock(blind_dir, run, lock):
    for split in SPLITS:
        for path in (blind_dir / f"{split}.jsonl", run / f"{split}.pred.jsonl"):
            require(lock.get(path.name) == _digest(path), f"{path.name} 与锁定记录不一致")


def predict_run(blind_dir: Path, run: Path, predictor: Predictor) -> None:
    lock = {f"{s}.jsonl": _digest(blind_dir / f"{s}.jsonl") for s in SPLITS}
    run.mkdir(parents=True, exist_ok=False)
    for split in SPLITS:
        path = run / f"{split}.pred.jsonl"
        predict_file(blind_dir / f"{split}.jsonl", path, predictor)
        require(any(row["error"] is None for row in read_rows(path)),
                f"{split} 全部预测失败，已保留失败行，请修复后换新运行目录")
        lock[path.name] = _digest(path)
    _check_lock(blind_dir, run, lock)
    _write(run / "predictions.lock.json", _json(lock))


def score_run(root: Path, run: Path, curve_path: Path, *, demo=False) -> dict:
    blind_dir = root / "blind"
    lock = parse((run / "predictions.lock.json").read_text(encoding="utf-8"))
    require(isinstance(lock, dict), "锁定记录格式错误")
    _check_lock(blind_dir, run, lock)
    metrics = {}
    for split in SPLITS:
        metrics[split] = evaluate(blind_dir / f"{split}.jsonl",
                                  root / f"private/{split}.gold.jsonl",
                                  run / f"{split}.pred.jsonl", split=split)

    natural = read_rows(root / "private/test_natural.gold.jsonl")
    verify_gold(read_rows(blind_dir / "test_natural.jsonl"), natural, "test_natural")
    curve = propagation(natural)
    report = render_report(root, run, metrics, curve, demo=demo)
    _check_lock(blind_dir, run, lock)
    # 同一批次的多个模型共用自然组曲线，禁止静默覆盖另一版。
    if curve_path.exists():
        require(parse(curve_path.read_text(encoding="utf-8")) == curve,
                f"{curve_path} 与本次裁定不一致，请检查数据版本")
    else:
        _write(curve_path, _json(curve))
    for split, stats in metrics.items():
        _write(run / f"{split}.metrics.json", _json(stats))
    _write(run / "report.html", report)
    return metrics
