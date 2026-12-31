# TruthTrace v1.0 ｜ 先读这一页

组员拿到同一个起步包后，先在电脑解压。**把 [统一开发规范](TruthTrace_统一开发规范_v1.0.md) 和 `prompts/` 中自己的那一份一起交给 GPT。** 写代码时让它在本目录现有接口上工作，缺文件就按角色提示补充。不要提交四份分别生成的完整工程。

## 先试一次

从当前目录运行下列命令。首次验证只需 Python 3.11 或 3.12，无需装第三方库、开通 API 或下载模型。

```text
python -m truthtrace.check demo
python -m unittest discover -s tests -v
```

第一条应该打印 `PASS`，第二条应该显示 `OK`。样例有故意的错标、预测失败与乱序记录。它们用于检查程序是否如实处理失败，不是实验成果。

| 谁 | 从哪里开始 | 交给 GPT 的角色说明 |
|---|---|---|
| A 组长 | `truthtrace/generation/api.py` | [A 生成与整合](prompts/A.txt) |
| B | `truthtrace/dataset/api.py` | [B 数据与标注](prompts/B.txt) |
| C | `truthtrace/model/api.py` | [C 训练与推理](prompts/C.txt) |
| D | `truthtrace/analysis/api.py` | [D 评估与界面](prompts/D.txt) |

## 包里哪些已经能用

- `truthtrace/contract.py` 保管字段、标签、提示词和单条错误处理。`verify.py` 对齐文件，`scoring.py` 复算评分和传播统计，`check.py` 提供离线命令行入口。
- `examples/` 有一套虚构的最小交接文件。普通、对抗、审核的三个样本来自同一任务。同一对可控样本包含一条全程正常链和一条中途出错后恢复的链。
- D 的 `predict_file` 和 `evaluate` 已接通公共接口。可以先用模拟预测函数联调。教师生成、数据整理、模型加载与训练、Gradio 启动均是待实现的接口，调用它们会明确提示负责人。
- 暂无生产数据、权重和 API 密钥。正式数据放在 `data/`，运行产物放在 `runs/` 和 `outputs/`，不覆盖示例。若使用 Git，这些目录默认忽略，按角色单独交付。

## 合并前

每人只提交自己的模块和对应的新测试。公共文件由 A 统一变更。交接时带上接口版本、数据版本、运行命令、实测输出、未完成项和下一位接收人。看到失败先保留原始错误与样本 ID，不要自行删行或放宽测试。
