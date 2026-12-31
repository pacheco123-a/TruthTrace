"""C 负责。模型相关依赖请延迟导入。"""
from pathlib import Path
from ..contract import Predictor


def train(train_path: Path, dev_path: Path, run_dir: Path, *, seed: int = 42) -> None:
    """写 run_dir/manifest.json 和 adapter/。仅 M1 至 M3。"""
    raise NotImplementedError("C 待实现：训练及保存适配器")


def load_predictor(run_dir: Path) -> Predictor:
    """只加载一次。返回 predict(source: str, hops: list[str]) -> str。"""
    raise NotImplementedError("C 待实现：依据 manifest 加载模型并返回原始 JSON 文本")
