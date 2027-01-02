# C · 第一阶段样例读取（接口 v1.0）

徐文才负责模型训练与推理。本阶段从 B 接收带标签的 JSONL，核对读取、输入和监督区间。下一阶段由 C 向 A 提供基座预测器，向 D 提供加载接口与运行配置。当前没有训练结果或可用权重。

## 复现

从仓库根目录运行，使用 Python 3.11 或 3.12 即可。下面的命令适用于 Windows PowerShell 和 Bash。脚本会按文件名排序展开 `*.jsonl`，如果没有匹配的文件，会提示检查路径。也可以直接传入多个文件名。

```powershell
python -m truthtrace.model.data truthtrace/dataset/fixtures/b_pilot_samples.jsonl "examples/processed/*.jsonl" --show
python -m truthtrace.check demo
python -m unittest discover -s tests -v
```

仓库自带的样例应输出 5 行 `PASS`，分别对应 B 的 5 条校准样例、dev 和三份训练文件。后四份文件各有 1 条记录。

每个文件独立检查字段、重复 ID、轮数、标签及证据。跨组可复用同一任务 ID。读取时保留 B 提供的原始目标，即使不同版本的标注相互矛盾。输入仅由公共 build_prompt(source, hops) 构造，轮次从 1 开始。

```python
from pathlib import Path
from truthtrace.model.data import read_samples, format_sample

rows = read_samples(Path("truthtrace/dataset/fixtures/b_pilot_samples.jsonl"))
prompt, target = format_sample(rows[1])
print(target)
# {"first":2,"type":"数值改变","evidence":"40 个羽毛球场时段"}
```

该样例第 2 轮将 40 改为 48，第 3 轮恢复为 40，仍保留首错。正常链使用 0、无失真和空证据。

## 可选的分词检查

安装本目录的 [requirements.txt](requirements.txt)，并将环境变量 `TOKENIZER_DIR` 指向已有的本地聊天分词器目录。无需模型权重。在 PowerShell 中运行

```powershell
python -m truthtrace.model.data truthtrace/dataset/fixtures/b_pilot_samples.jsonl "examples/processed/*.jsonl" --tokenizer "$env:TOKENIZER_DIR"
```

在 Bash 中运行

```bash
python -m truthtrace.model.data truthtrace/dataset/fixtures/b_pilot_samples.jsonl "examples/processed/*.jsonl" --tokenizer "$TOKENIZER_DIR"
```

encode_sample(row, tokenizer, max_length=...) 将聊天提示及助手起始标记的 labels 置为 -100，保留完整注意力，仅监督目标 JSON。超长直接报错。检查时从监督区间解码并与目标逐字比对。

使用 Qwen/Qwen2.5-0.5B-Instruct 分词器（7ae557604adf67be50417f59c2c2f167def9a775）在 Python 3.9.6 下验证了 B 的 5 条手写样例、M1/M2/M3 各 1 条和 dev 1 条。train_m1 的 j001 屏蔽 200 个 token，监督 18 个 token。分词器仅供联调，正式基座待定。examples/manifest.json 为示意配置，不能直接加载。
