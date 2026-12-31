"""A 负责。在函数内或子模块中加载教师 API，导入本文件不能发起请求。"""
from __future__ import annotations
from ..contract import Predictor


def generate(job: dict, *, student: Predictor | None = None) -> list[dict]:
    """一个 paired 任务返回 m1,m2,m3 三行，其他模式各一行。"""
    raise NotImplementedError("A 待实现：角色生成与审核；联调样例见 examples/raw/chains.jsonl")
