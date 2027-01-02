# TruthTrace ｜ AI 传话游戏

给定一段原文和 3 至 5 轮中文转述，找出首次失真的轮次、类型和原文证据。即使后面恢复了原意，也保留首次出错的位置。自然传播实验另用五轮自由转述观察失真与恢复。

**当前进度**　第一阶段的生成、样例读取、离线评估和网页回放已接通。第二阶段开始小试。正式数据导出、M0 模型加载与微调仍待实现。接口约定见[统一开发规范 v1.0](TruthTrace_统一开发规范_v1.0.md)。

## 离线快速验证

在包含 `truthtrace/`、`examples/` 和 `tests/` 的仓库根目录运行。以下命令仅需 Python 3.11 或 3.12 标准库，无需密钥、联网或模型权重。

```powershell
python -m truthtrace.check demo
python -m unittest discover -s tests -v
python -m truthtrace.generation demo
python -m truthtrace.model.data truthtrace/dataset/fixtures/b_pilot_samples.jsonl "examples/processed/*.jsonl"
python -m truthtrace.analysis demo
```

1. 公共自检应打印 `PASS`，单元测试应显示 `OK`。
2. A 回放 2 个任务，导出 4 行原始记录。按终端打印的命令复查任务和结果。日志保存在 `logs/`。
3. C 读取 B 的校准样例和 `examples/processed/`，每个文件各打印一行 `PASS`。
4. D 使用 `examples/` 的手写预测生成报告。双击 `outputs/demo/report.html` 查看。若目录已存在，用 `python -m truthtrace.analysis demo --out outputs/demo_02` 指定新目录。

样例刻意保留错标、格式失败和乱序记录，用于验证程序能如实记录错误。演示分数不得用于实验结论。

## 分工与下一步

| 负责人及角色提示词 | 当前可用 | 接下来交付 |
|---|---|---|
| [A 生成与整合](prompts/A.txt) | [离线回放和 DeepSeek 单任务生成](truthtrace/generation/README.md)，支持三版对照、自然接力、有限重试和日志 | 读取 B 的任务清单，补齐批量生成、失败恢复和费用统计 |
| [B 数据与标注](prompts/B.txt) | [5 条校准样例和标注说明](truthtrace/dataset/fixtures/b_pilot_annotation_notes.md) | 先交小试任务，再检查原始链。实现 [prepare](truthtrace/dataset/api.py) 导出正式数据 |
| [C 训练与推理](prompts/C.txt) | [样例读取、提示词构造和答案监督区间检查](truthtrace/model/README.md) | 先实现 [load_predictor](truthtrace/model/api.py) 并交付可重载的 M0，再接入微调训练 |
| [D 评估与界面](prompts/D.txt) | [批量预测、预测锁定、评分、HTML 报告和 Gradio 案例回放](truthtrace/analysis/README.md) | 拿到 C 的模型后验证真实批量推理和网页 |

### 可选运行方式

- **交互网页**　按 [D 的说明](truthtrace/analysis/README.md) 在独立环境安装 Gradio，使用该环境的 Python 运行 `python -m truthtrace.analysis ui --demo`，打开终端显示的本机地址。
- **真实教师调用**　A 的 `probe`、`paired` 和 `natural` 会调用 DeepSeek，可能产生费用。按 [A 的说明](truthtrace/generation/README.md) 在本机提供密钥，确认预算后再运行。

## 第二阶段小试

B 先给 A 20 个 `split=pilot` 任务。10 个 `paired` 各保存普通版 M1、核查初稿 M2 和审核版 M3，另有 10 个 `natural` 各保存一条五轮接力。共 **40 行 raw、30 条逻辑链**，M2 是单独留存的初稿。小试数据仅供调试。

A 保留 M1 和 M2 的原始结果。若主编接受的 M3 与计划或可核实的正文线索冲突，程序停止整组导出。B 按任务 ID 查看日志中的 `m3_check`，人工复核首错、类型、证据和恢复情况。

若小试数据位于 `data/pilot/`，收到文件后按顺序核对

```powershell
python -m truthtrace.check file job data/pilot/jobs.jsonl
python -m truthtrace.check file raw data/pilot/raw/chains.jsonl
python -m truthtrace.check origin data/pilot
```

最后一条应显示 20 个任务和 40 行 raw。正式发布时由 B 在隔离目录运行 `release` 校验。C 只接收训练和验证数据，D 先用盲测输入预测并锁定结果，再接收标准答案评分。

## 合并前

在自己的功能分支开发并提交对应测试，公共文件由 A 统一维护。合并前重跑公共自检和单元测试，说明接口与数据版本、实测结果、待验证项和接收人。失败时保留原始错误与样本 ID。

密钥、虚拟环境、权重、`data/`、`logs/`、`runs/` 和 `outputs/` 留在本地。交接时按角色分发所需文件，避免覆盖 `examples/`。
