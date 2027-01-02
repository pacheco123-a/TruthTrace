# D 组评估与界面 · 接口 1.0

第一阶段使用 `examples/` 中的虚构数据（demo-v1）。在项目根目录运行 `python -m truthtrace.analysis demo` 后，双击 `outputs/demo/report.html` 即可离线查看评估报告。若使用了 `--out`，请打开指定目录下的 `report.html`。

报告包含两组指标、各类 F1 和样本数、自然传播曲线及待复核的样本 ID。演示结果仅供联调，不能作为正式实验成绩。

## 在项目根目录复跑

Python 3.11 或 3.12。前两条检查起步包和单元测试，第三条只依赖标准库，生成新的 `outputs/demo/`。若目录已经存在，使用 `--out outputs/demo_02` 等新路径。

```powershell
python -m truthtrace.check demo
python -m unittest discover -s tests -v
python -m truthtrace.analysis demo
```

模拟预测器按 ID 对齐乱序的手写预测，再按原文及完整转述回放原始字符串。对 `j005` 用一段非法 JSON 触发公共解析错误。所有结果经 `predict_rows` 校验，失败保留原 ID。可用公共命令独立复核。

```powershell
python -m truthtrace.check score examples test_controlled examples/predictions/test_controlled.pred.jsonl
python -m truthtrace.check score examples test_natural examples/predictions/test_natural.pred.jsonl
python -m truthtrace.check curve examples
```

| 联调检查 | 可控组 | 自然组 |
| --- | --- | --- |
| 首错正确数 / 位置可判数 | 3/5 | 2/3 |
| 类型可判数 | 5 | 2 |
| 成对正确数 / 对数 | 1/1 | 无配对，保存 null |
| 格式失败数 / 总数 | 1/5 | 0/3 |

- `lib_008_A` 第二轮漏掉预约条件，第三轮恢复。预测仍为 `{"first":2,"type":"条件丢失","evidence":"学生须提前预约"}`。与它同结尾的 `lib_008_B` 为全程正常。
- `j006` 漏判了范围扩大。`j009` 的类型正确、轮次错误。`j010` 只评分位置。
- 自然组曲线只使用已核验的人工 `states`。本轮分母排除当轮未定，累计分母固定为五轮全部可判的链数。样例两条线重合，第三轮为 1/3，第四至五轮为 2/3。JSON 保留原始精度。

## 本地案例页面

页面单独依赖 Gradio。新机器可在独立环境内执行以下命令。本机已验证 Python 3.11.2 与 Gradio 6.34.0。

```powershell
python -m venv .venv-d
.\.venv-d\Scripts\python.exe -X utf8 -m pip install -r truthtrace/analysis/requirements.txt
.\.venv-d\Scripts\python.exe -m truthtrace.analysis ui --demo
```

浏览器打开终端打印的本机地址。选择正常、失真、恢复、格式失败或漏判，点击“回放模拟预测”。只回放固定样例，不读 gold。真实模式提供可编辑的原文与 3 至 5 行转述，按钮显示“运行模型推理”。首错位置不能说明其余各轮的状态。用 Ctrl+C 关闭服务。

## B、C 到 D，再交给 A

B 先给 `blind/` 下两个测试集。C 提供可重载的 `load_predictor(run_dir)`、运行配置、权重及环境。当前 C 的加载函数仍为占位，以下命令供到货后使用。将示例运行编号替换为 C 的实际目录名。真实页面需在能加载 C 模型的环境安装本模块依赖。

```powershell
python -m truthtrace.analysis predict data/v1/blind runs/v1_M3_s42_01
python -m truthtrace.analysis ui --run-dir runs/v1_M3_s42_01
```

模型每次运行仅加载一次，单条只接收 `predict(source, hops)`。批处理写入新的 `outputs/v1_M3_s42_01/`。各组保留逐条 `*.pred.jsonl`。若某套全部失败，保留失败文件并停止，修复后换新运行编号。

两套预测写完后，保留 `predictions.lock.json`，将锁定记录交给 B 备案。它记录两份输入与两份预测的 SHA-256 摘要，可检查文件变动。文件隔离和 gold 开放时间仍由团队控制。所有待评运行锁定后再由 B 开放同版本的 `private/*.gold.jsonl`。

```powershell
python -m truthtrace.analysis score data/v1 outputs/v1_M3_s42_01
```

评分前先检查两套输入和预测的摘要。A 接收每个运行的两份预测、两份 `*.metrics.json`、`report.html` 和该数据版本共用的 `outputs/v1/propagation.json`。相同曲线可复用，内容冲突时停止。复核单套可用 `python -m truthtrace.check score data/v1 test_natural outputs/v1_M3_s42_01/test_natural.pred.jsonl`。

已有 Python 接口均在 `truthtrace.analysis.api`。直接调用文件接口时，调用方负责先锁定全部预测，再取得 gold。批量交接推荐使用上述分步命令。

```python
def predict_file(blind_path: Path, pred_path: Path, predictor: Predictor) -> None: ...
def evaluate(blind_path: Path, gold_path: Path, pred_path: Path, *, split: str) -> dict: ...
def launch(predictor: Predictor) -> None: ...
```

## 交接范围

本阶段验证了样例及模拟模型调用。全组 30 条逻辑链小试的 40 行 raw 由 A、B 交接，不能直接作为 D 的两套盲测输入。正式数据、真实模型推理与异机复现尚待上游交付。
