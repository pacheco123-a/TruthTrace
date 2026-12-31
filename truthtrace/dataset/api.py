"""B 负责。共用 check_row / verify_origin / verify_release。"""
from pathlib import Path


def prepare(root: Path, decisions: Path) -> None:
    """读 jobs.jsonl、raw/chains.jsonl 及人工裁定，写 processed、blind、private。"""
    raise NotImplementedError("B 待实现：按裁定准备三类文件；示例见 examples/")
