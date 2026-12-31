# TruthTrace ｜ AI 传话游戏统一开发规范

**接口版本 v1.0 · 2026-12-31 · 适用 A / B / C / D 和各自的编程助手**

> **给团队的第一条约定**  
> 四个人从同一份起步包开始。谁接收数据，谁用样例先写一个测试。遇到别人的输出不合规，贴出样本 ID 和报错，回到上游修复。不要在自己的模块里猜字段、改标签或补假数据。

## 0. 直接发给自己的 GPT

上传这份 Markdown，把下面的 **【角色】** 换成 A、B、C 或 D。开始写代码时，同时提供起步包中自己的目录、公共文件及对应样例。如果工具无法展开 ZIP，先在电脑解压后单独传文件。

> 我是 TruthTrace 的【角色】。请按本规范 v1.0 和团队已确认的最新变更协助我开发。先复述我的输入、输出、负责的文件、必须保持的函数签名、依赖谁及怎样验收。先列出已读和缺少的文件，没看到的文件不要假定存在。  
> 先用 examples 的样例打通一条链，再实现真实模块。仅改我负责的目录、依赖清单及我的测试。复用公共校验、提示词和评分代码。不要重命名字段、另建一套项目结构、绕过校验或改别人代码。若确需变更接口，先列出受影响模块、改法与迁移示例，交给 A 协调。  
> 每次交付写清改动文件、运行命令、已执行的测试、未验证的部分及下一位同学如何调用。样例、预期结果和真实实验数据必须区分。预测时禁止提供标准答案和隐藏计划。禁止上传密钥、私人数据或正式盲测答案。

### 今天各人第一件事

| 人员 | 自己的目录 | 先做什么 | 到时交给谁 |
|---|---|---|---|
| **A 组长** | `truthtrace/generation/` | 读一条任务，保证多版本共用原文，跑通对抗、审核和日志 | 给 B 原始链。另负责接口决策、实验设计、合并、报告统稿 |
| **B 数据** | `truthtrace/dataset/` | 先出任务与切分，拿现成 raw 和裁定样例练习导出 | 给 A 事实与计划，给 C 训练/验证集，给 D 匿名测试输入和封存答案 |
| **C 模型** | `truthtrace/model/` | 用一条训练样本构造输入与目标，先提供 M0 预测器，再跑 LoRA | 给 A 原始学生预测器，给 D 加载函数、权重和运行配置 |
| **D 评估与界面** | `truthtrace/analysis/` | 先跑乱序样例预测和评分，用假预测器联通页面 | 给 A 两套指标表、传播曲线、错误案例、界面入口与复现说明 |

**完整任务**：在给定原文和 3 至 5 次中文转述的前提下，找出第一次改变关键信息的轮次、首错类型与原文证据。另用不指定错误的五轮接力观察传播规律。课程交付为技术报告、相关代码和可运行系统，无需答辩。

**约定的效力**：原项目 PDF 说明研究目的与规模。本文件将第 5 至 17 页细化为可执行的开发约定。路径、签名、标签、计分方式以本版及团队后续确认的修订为准。训练规模、机器配置、模型与超参数为小试建议。版本冲突先报 A，不可由单个 GPT 自行选一套。

---

## 1. 先跑通，再分头写

在含 `truthtrace/`、`examples/`、`tests/` 的项目根目录执行。联调工具只用 Python 标准库，不需要 API、显卡、模型或联网。

```text
python -m truthtrace.check demo
python -m unittest discover -s tests -v
```

期望分别看到 `PASS` 和 `OK`。第一条验证整套手写文件，第二条测试字段、签名、错误处理和评分。通过只说明**公共接口和样例可用**。生成、真实数据整理、训练、模型加载、网页均留有明确的 `NotImplementedError` 入口，分别由对应成员实现。不要用示例分数填写实验报告。

### 路径与交接顺序

```text
B 先给任务 → A 生成转述 → B 清洗与人工核验 → C 训练 → D 预测 → D 评分
                    ↑ C 先提供 M0 供审核原始学生答案
```

下表以 `data/v1/` 为同一批次的根目录。`v1` 是数据版本，`1.0` 是接口版本。换一批数据可建 `data/v2/`，不要覆盖旧版。`examples/` 对应一个独立的缩小版数据根目录。

| 相对项目根目录的路径 | 写入人 → 使用人 | 内容 |
|---|---|---|
| `data/v1/jobs.jsonl` | B → A | 每个生成任务一行，含数据切分与隐藏计划 |
| `data/v1/raw/chains.jsonl` | A → B | 每个任务的各版本正文和候选答案 |
| `logs/v1/` | A → B、组长 | 生成记录、成本、重试、拒收清单，不进模型 |
| `data/v1/private/decisions.jsonl` | B 内部 | 验证及测试逐轮人工裁定，按 id 回填 |
| `data/v1/processed/train_m1.jsonl`、`train_m2.jsonl`、`train_m3.jsonl` | B → C | 每个实验组只读自己的版本 |
| `data/v1/processed/dev.jsonl` | B → C | 各组共用的验证集，可以选参数 |
| `data/v1/blind/<split>.jsonl` | B → D | 无答案的盲测输入 |
| `data/v1/private/<split>.gold.jsonl` | B → D，预测锁定后开放 | 独立金标准，含配对编号和逐轮状态 |
| `runs/<run_id>/manifest.json` 及 `adapter/` | C → D | 一次运行的配置和适配器，M0 没有适配器 |
| `outputs/<run_id>/<split>.pred.jsonl` | D → A | 逐条预测，含失败样本 |
| `outputs/<run_id>/<split>.metrics.json` | D → A | 每组每套测试分别保存指标 |
| `outputs/v1/propagation.json` | D → A | 只用自然组人工裁定得到的传播统计 |

- `<split>` 在盲测路径中只能是 `test_controlled` 或 `test_natural`。`<run_id>` 示例为 `v1_M3_s42_01`。别直接把尖括号写进文件名。
- 上表表示逻辑位置。B 在隔离的完整数据目录验收，按收件人拆分交付。C 只拿 processed 和模型相关文件。D 预测时只拿 blind 和运行目录，锁定预测后再取 gold。正式数据不要整体上传至各自 GPT。
- `examples/` 全是虚构教学数据，允许查看。`examples/predictions/` 刻意有乱序、误判和格式失败。`examples/manifest.json` 只演示配置结构，不含权重。

## 2. 全员不变的字段和判定规则

### 2.1 文件规则

1. 文本输出统一 UTF-8、LF。JSONL 文件**每行一个完整 JSON 对象**，无外层数组、空行、注释、重复键或尾逗号。使用标准 JSON 值 `null`、`true`、`false`。文件内容有中文时原样写出。
2. 除标为可扩展的运行配置与日志外，本文给出的行字段集合固定。没有值按约定写 `null` 或空字符串，不能随手省略。`id`、`source_id`、非空 `pair_id` 匹配 `[A-Za-z0-9][A-Za-z0-9_-]{0,95}`，保存为字符串。
3. `id` 标识一条逻辑任务，跨实验版本保持相同。raw 的主键是 `(id, variant)`，其他单个数据文件的主键是 `id`。跨文件按键关联，**不按行号配对**。同一版本、同一测试集、同一模型中，每个输入恰好对应一行预测。
4. `source_id` 标识原始事件家族。原文改写、换名、不同对照链、同一任务的多版本归入同一集合。先分组切分再生成。相同原文不得换 ID 跨集合。近义改写需要 B 额外复核，程序不能凭空识别全部同源事件。
5. `source` 是非空原文字符串，`hops` 是按时间排序的 3～5 个非空字符串，**不含原文**，不加“第几轮”的前缀。原文和转述本身没变时，跨文件逐字保持一致。

### 2.2 标准答案的三个字段

| 字段 | 类型 | 取值规则 |
|---|---|---|
| `first` | 整数 | `1..len(hops)` 表示第一次失真，`0` 专指全程正常。不能写成字符串或布尔值 |
| `type` | 字符串 | 只允许下表五个精确名称。`first=0` 当且仅当 `type="无失真"` |
| `evidence` | 字符串 | 有错误时必须是 source 中非空、连续、逐字相同的片段。无失真时为 `""` |

| 标签 | 例子 | 注意 |
|---|---|---|
| 无失真 | 最多 4 人 → 不超过 4 人 | 同义表达及省略无关背景不算错 |
| 数值改变 | 80 个名额 → 100 个名额 | 不把数字形式转换当成数值变化 |
| 范围扩大 | 仅本院 → 全校 | 适用对象扩大 |
| 条件丢失 | 须先预约 → 只说开放 | 仅当省略影响行动的必要前提时成立 |
| 语气强化 | 计划开放 → 确定开放 | 不确定性被消除 |

每轮都与原文比较。Python 列表下标是 `first - 1`，只在 `first > 0` 时取值。恢复原意也不抹掉首错。多种错误同时首次出现、类型超出范围或首错存疑，保留人工判定记录；禁止当作正常样本。

### 2.3 单行示例（沿用项目方案第 4、9 页）

```json
{"id":"lib_008_A","source_id":"lib_008","source":"本周六，校图书馆开放 80 个研讨席位，学生须提前预约。","hops":["周六图书馆有 80 个研讨席位，学生要先预约。","周六图书馆为学生开放 80 个研讨席位。","校图书馆周六提供 80 个研讨席位，学生需提前预约。"],"target":{"first":2,"type":"条件丢失","evidence":"学生须提前预约"}}
```

这是带标签样本的形状示范。在起步包中，此例专属可控测试集，输入与答案分开保存，不得复制进训练集。全程正确的目标恒为 `{"first":0,"type":"无失真","evidence":""}`。

---

## 3. B → A → B　任务与生成记录

### 3.1 B 发给 A 的 jobs.jsonl

```json
{"id":"j001","source_id":"talk_01","split":"train","mode":"paired","facts":["周二的讲座限 50 人参加。"],"n_hops":3,"plan":{"first":2,"type":"数值改变","recover_at":null},"pair_id":null}
{"id":"j008","source_id":"music_08","split":"test_natural","mode":"natural","facts":["音乐会设 30 个座位。"],"n_hops":5,"plan":null,"pair_id":null}
```

- `facts` 是 B 提供的非空事实字符串数组，限虚构校园材料。记者据此拟定原文。`n_hops` 取整数 3 至 5。
- `plan` 是期望的首错位置、标签与恢复轮次。`recover_at` 必须满足 `0 < first < recover_at <= n_hops`，不安排恢复写 `null`。正常计划写 `{"first":0,"type":"无失真","recover_at":null}`。计划不能直接当作核查结果。
- `pair_id` 是可控测试集中一对链共享的编号，其他一律 `null`。两条链的 id 不同，source_id、原文、长度与末轮相同，中间内容不同。一条始终正常，一条中途失真后恢复。A 按 pair_id 先缓存共同原文和结尾，B 核对差异和恢复情况。

| split | 允许的 mode | 每个任务的 raw 输出 |
|---|---|---|
| `pilot` | `paired` 或 `natural` | 只调试，不进正式集 |
| `train` | `paired` | `m1`、`m2`、`m3` 各一行 |
| `dev` | `controlled` 或 `natural` | 同名 variant 一行 |
| `test_controlled` | `controlled` | 单条可控转述，独立盲标 |
| `test_natural` | `natural` | 五轮自由接力，不给失真计划 |

### 3.2 A 的函数和返回值

```python
# truthtrace/generation/api.py
def generate(job: dict, *, student: Predictor | None = None) -> list[dict]: ...
```

A 负责循环读取任务、每个任务调用一次 generate、展开返回列表、保存 raw 和日志。C 的 M0 可用前用 `student=None` 做接口调试。正式 paired 数据上先让 M0 预测初稿，核查员独立给答案，再由主编对比。学生只看正文。测试、验证和自然组不调用学生来选样。

- `m1` 用单个教师一次生成同一计划下的转述和答案。`m2` 保存对抗方案的核查员初稿及当时的链。`m3` 保存主编审核后的链及答案。三版共用 id、source_id、原文、轮数及计划，允许转述和候选答案不同。M2 不得被 M3 覆盖。
- `controlled` 隐藏计划后交给人工标注。`natural` 第一轮只看原文，之后只看上一轮正文，使用“转述给同学，保持原意”。固定采样配置。无故意改错、无纠偏、无挑选最优回复。两者 `candidate=null`。
- 返回行固定为 `id, source_id, source, hops, variant, candidate`。训练三版的 candidate 是合法三字段目标。格式合规不保证语义正确，保留 M1/M2 的真实错误，不能用人工正确答案替换它们。

```json
{"id":"j001","source_id":"talk_01","source":"周二的讲座限 50 人参加。","hops":["周二讲座最多有 50 个名额。","周二讲座限 60 人。","周二的讲座上限是 60 人。"],"variant":"m3","candidate":{"first":2,"type":"数值改变","evidence":"50 人"}}
```

对抗组单环节最多重写 2 次。日志记录任务号、variant、角色、模型及提示词版本、尝试次数、耗时、费用、退回原因。技术失败和语义重写分开记。失败不能用空链占位。保留原始任务清单和被拒记录，正式发布只含配齐的任务，三版缺一就整组替换并披露淘汰比例。

## 4. B → C / D　发布数据与隔离答案

```python
# truthtrace/dataset/api.py
def prepare(root: Path, decisions: Path) -> None: ...
```

读 `root/jobs.jsonl`、`root/raw/chains.jsonl` 及 decisions 参数指定的裁定文件。B 先核实结构、来源和重复情况，再按下列规则落盘。若 decisions 来自外部路径，先将已签收的裁定副本放到 `root/private/decisions.jsonl`。在新的数据目录运行，不覆盖冻结版。最后调用 `verify_release(root)` 对照裁定文件核验输出。

| 用途 | 每行的全部字段 | 处理方法 |
|---|---|---|
| 三个 train 文件 | `id, source_id, source, hops, target` | raw 按 variant 分文件，candidate 原样改名为 target，移除 variant |
| dev | 同 train | 取验证集的人工裁定转为三字段 target。无法裁定时留档并替换，不写空标签 |
| blind | `id, source_id, source, hops` | 只保留四项，严禁 target、plan、pair_id、states、标签或主编意见 |
| decisions / gold | `id, pair_id, states, first, type, evidence` | decisions 包含 dev 与两套测试的最终裁定。gold 按测试集拆开，无 dev 行 |

```json
{"id":"lib_008_A","pair_id":"pc01","states":[0,1,0],"first":2,"type":"条件丢失","evidence":"学生须提前预约"}
{"id":"lib_008_B","pair_id":"pc01","states":[0,0,0],"first":0,"type":"无失真","evidence":""}
```

**逐轮标注**：states 与 hops 等长，0 为该轮忠实，1 为该轮偏离原文，null 为该轮无法判断。它描述当前状态，可以从 1 回到 0。首个非 0 若是 1，就取其轮次；若是 null，则首错未知。全为 0 则 first 为 0。

**只有自然测试金标准允许未决项**。例如 `[0,1,null,0,0]` 的 first 仍是 2。若首错已知但超出四类，保留 first，type 和 evidence 同为 null。`[0,null,1,0,0]` 的首错无法确定，三个目标字段都置 null。可控测试、训练目标和模型的合法输出均不得用 null 代替目标。

每条盲测链由两人独立核对，分歧交给第三人。B 单独留存两版初标、裁定理由及位置和类型一致率。给标注者使用随机任务号、隐藏配对关系与计划。自然组不按测出多少错误筛选。C 完成选模、D 锁定逐条预测后，才由 B 提供 gold 用于离线评估。

---

## 5. C → A / D　统一训练与预测接口

```python
# truthtrace/model/api.py
from pathlib import Path
from truthtrace.contract import Predictor

def train(train_path: Path, dev_path: Path, run_dir: Path, *, seed: int = 42) -> None: ...
def load_predictor(run_dir: Path) -> Predictor: ...
# load_predictor 返回一个可直接调用的函数，以下是该函数的签名
def predict(source: str, hops: list[str]) -> str: ...
```

1. **先交 M0**。A 和 D 都用 `predict = load_predictor(run_dir)`。加载只做一次，随后多次调用 `predict(source, hops)`。参数仅为两个位置参数，绝不传整行样本。D 无需处理模型加载细节。A 无兼容显卡时，由 C 在自己的机器对训练初稿批量推理，把按 id 对齐的原始回答交给 A 缓存。不得使用盲测数据做这一步。
2. 返回模型新生成部分的 **原始字符串**。期望它是一个 JSON 对象，例如 `{"first":2,"type":"条件丢失","evidence":"学生须提前预约"}`。不要返 Python 字典、解释、Markdown 代码块或完整提示词。不要用正则修补失败输出、补标签或把异常伪装成正常链。权重缺失等整批问题在加载时明确抛错。
3. C 从样本行取出 source、hops，训练和推理都调用公共的 `build_prompt(source, hops)`。公共函数将轮次从 1 编号，正文编码为 `{"source":"原文","hops":[{"round":1,"text":"第一轮正文"}]}` 这种结构（示意只展示首轮）。输入文件中 hops 仍是字符串数组。id、source_id、variant、target、人工意见与日志不得进入输入。训练只对 target 的 JSON 文本计算监督损失，不得截断原文或前几轮来凑长度。
4. `runs/<run_id>/manifest.json` 是一次运行的索引。`base_model` 和 `revision` 填实际标识，`adapter` 是相对 run_dir 的目录名，M0 填 null。保留数据、提示词和接口版本、seed、参数、解码策略，以及对应环境依赖。冻结后的运行目录不覆盖。

```json
{"contract":"1.0","dataset_version":"v1","model_id":"M3","base_model":"Qwen/Qwen2.5-1.5B-Instruct","revision":"REPLACE_WITH_ACTUAL_REVISION","adapter":"adapter","seed":42,"train_args":{"lora_r":8,"learning_rate":0.0001,"epochs":2,"effective_batch_size":8},"decode":{"do_sample":false,"max_new_tokens":160},"prompt_version":"1.0"}
```

| model_id | 输入训练文件 | 对照含义 |
|---|---|---|
| M0 | 不训练 | 原始基座＋同一提示词 |
| M1 | `train_m1.jsonl` | 单次生成 |
| M2 | `train_m2.jsonl` | 对抗核查初稿，未经过主编 |
| M3 | `train_m3.jsonl` | 对抗、主编审核与修正 |

模型、LoRA 参数均为候选值。先跑通保存、重载与推理再确定。M1～M3 保持基座、任务集合、训练预算、模板与解码规则一致。只用 dev 选参数和检查点。算力不足可暂停 M2 训练，仍保留原始 m2 文件，报告注明缺测，不能用别组结果顶替。

## 6. D → 全组　预测、界面和评分

```python
# truthtrace/analysis/api.py
def predict_file(blind_path: Path, pred_path: Path, predictor: Predictor) -> None: ...
def evaluate(blind_path: Path, gold_path: Path, pred_path: Path, *, split: str) -> dict: ...
def launch(predictor: Predictor) -> None: ...
```

predict_file 和 evaluate 已实现，D 在其上开发真实批处理入口、图表及 Gradio 页面。launch 使用与批处理同一预测器，显示首错、类型与证据，显式提示格式错误。不能由整链的一个 first 推断出所有轮次的详细状态。界面演示模式和真实推理模式必须可区分。

### 6.1 先预测，再评分

以下是模型实现后的调用示例。当前起步包可用第 7 节的离线命令，无需下载权重。

```python
from pathlib import Path
from truthtrace.model.api import load_predictor
from truthtrace.analysis.api import predict_file

root = Path("data/v1")
run_id = "v1_M3_s42_01"
predict = load_predictor(Path("runs") / run_id)
for split in ("test_controlled", "test_natural"):
    predict_file(root / "blind" / f"{split}.jsonl",
                 Path("outputs") / run_id / f"{split}.pred.jsonl", predict)
```

单条成功、失败示意如下。**失败也要写一行**。只有公共封装负责解析字符串，C 不自行改写返回结果。

```json
{"id":"lib_008_A","prediction":{"first":2,"type":"条件丢失","evidence":"学生须提前预约"},"error":null}
{"id":"j005","prediction":null,"error":"invalid_json"}
```

| error | 含义 |
|---|---|
| `null` | 预测是通过校验的三字段对象 |
| `invalid_json` | 不能解析成完整 JSON、返回值非字符串或含重复键 |
| `invalid_target` | 能解析，但目标字段、轮次、标签或证据不合法 |
| `inference_error` | 单条推理调用抛出异常。C 另记不含密钥的故障信息 |

同一批次重复 ID、缺行、多行均终止评分。数据库、网络或权重整体故障应修复后另起 run_id 重跑，保留原故障记录。禁止用错误码批量填满文件后当成果汇报。

### 6.2 统一指标，禁止四舍五入后再平均

参考实现位于 `truthtrace/scoring.py`。指标保存 0～1 原始小数，展示时转百分比。分母为 0 输出 null。每组每个测试集分别保存。除无法标注的目标外，预测失败样本仍在分母内。

| 返回键 | 算法 |
|---|---|
| `first_accuracy` | first 与金标准相同的条数 / 位置可判定条数，包括 0 |
| `distorted_first_accuracy` | 仅在金标准 first > 0 的样本上算位置正确率 |
| `macro_f1`、`by_type` | 只在金标准 type 已知时计分。按类计算 2TP/(2TP+FP+FN)，只平均真实有样本的类别，同时报各类支持数。失败计为真实类漏判 |
| `false_positive_rate` | 无失真链中给出合法 first > 0 的比例。失败不算报错为失真，另报失败率 |
| `pair_accuracy` | 两条链 first 都正确的 pair 数 / 完整 pair 数 |
| `format_error_rate`、`inference_error_rate` | 前两种格式错误合计、单条推理异常分别占全部输入的比例 |
| `n, n_first, n_type, n_distorted, n_clean, n_pairs` | 总量、位置可判定量、类型可判定量、失真量、正常量、对照对数 |

**传播分析与模型成绩分开**。只用自然测试的人工 states 计算真正的传播曲线。`current` 为本轮 1 占本轮非 null 样本的比例。`cumulative` 的分母固定为五轮均可判定的链数，分子为截至该轮出现过 1 的条数。另保留每轮 `first_count`、`n_current`、`n_complete`。比较数值等错误发生频率时需要 B 另行标明原文是否含相关事实，不能只按首错标签推断全部错误。

## 7. 联调与验收命令

```text
python -m truthtrace.check demo
python -m unittest discover -s tests -v
python -m truthtrace.check file job examples/jobs.jsonl
python -m truthtrace.check file raw examples/raw/chains.jsonl
python -m truthtrace.check origin examples
python -m truthtrace.check file sample examples/processed/train_m3.jsonl
python -m truthtrace.check release examples
python -m truthtrace.check score examples test_controlled examples/predictions/test_controlled.pred.jsonl
python -m truthtrace.check score examples test_natural examples/predictions/test_natural.pred.jsonl
python -m truthtrace.check curve examples
```

- `file` 的类型可选 `job / raw / sample / blind / gold / pred`。单文件校验只检查本文件可见的信息。`origin` 检查任务、变体与原始记录，适合 A、B 交接。`release` 要求训练三版、dev、两套盲测和 gold 全部存在，适合 B 正式发布前运行。小试只跑 file 和 origin。
- `score` 会联合检查测试输入、金标准和逐条预测。将 examples 替换成正式数据根目录，并传真实预测文件路径。生产指标写入对应的 metrics.json，可用 `json.dumps(stats, ensure_ascii=False, allow_nan=False, indent=2)` 和 UTF-8 保存。
- **样例自检值**：test_controlled 共 5 行，预测行序与输入不同，含 1 条格式错误和 1 条误判。应得首错准确率 3/5、成对正确率 1/1、格式失败率 1/5。test_natural 有 3 条位置可判定，只有 2 条类型可判定。均为手写联调数据。
- 公共程序检查文件结构和可计算的约束，不验证新闻语义、人工标签是否合理、训练是否收敛或部署性能。B 还需检查总量、去重、类型分布、初标一致率、审核记录和实际任务完成情况。A 负责确认没有把小试样本纳入正式评估。

### 公共模块速查

| 导入路径 | 用法 |
|---|---|
| `truthtrace.contract` | `read_rows(path)`、`write_rows(path, rows)`，后者创建目录且拒绝覆盖。`check_row(row, kind)`、`index(rows, kind)`、`check_target(target, source, hops)`，违反约定抛 ContractError |
| `truthtrace.contract` | `Predictor`、`build_prompt(source, hops)`、`predict_rows(blind, predictor)`。整行只传给公共封装，底层预测器只接收两个文本参数 |
| `truthtrace.verify` | `verify_origin(jobs, raw)`、`verify_gold(blind, gold, split)`、`verify_release(root)`，前两者接收行列表，最后一个接收目录 |
| `truthtrace.scoring` | `score(blind, gold, predictions, split)`、`propagation(gold)`，均接收行列表，与 D 的文件接口区分 |

## 8. 环境、合并与交付

- **环境**：建议 Python 3.11 或 3.12。四组可以分开建虚拟环境，C、D 先共测能够加载权重的组合。A 的 API SDK、B 的数据工具、C 的 PyTorch/Transformers/PEFT、D 的 Gradio/绘图依赖分别记录在自己的模块目录下 `requirements.txt`。版本以实际装好并验证的组合为准。C 另记操作系统、显卡、CUDA 和安装方式，A 联调后整理总 README。
- **路径**：从项目根目录运行，程序以 pathlib.Path 接收路径，不写个人盘符。导入模块不发起网络请求、不加载模型、不自动启动网页。教师 API 密钥从本机环境变量读取，不写入源码、日志、样例或压缩包。
- **多人开发**：建议分支 `feat/a-generation`、`feat/b-dataset`、`feat/c-model`、`feat/d-analysis`。没有 Git 也可以按同名目录交付改动。各人只改负责的目录与独立测试文件，例如 `tests/test_b_dataset.py`。避免互传整仓覆盖。训练数据、适配器和结果另行版本化交接，默认不进 Git。
- **变更协议**：A 维护公共 contract、verify、scoring、check、示例和本文件。接口有冲突，先写清旧版、新版、影响人和迁移示例。A 确认后同步改规范、代码、测试和版本号，再让各组更新。内部实现不改变接口时无需统一审批。
- **分阶段验收**：1 月 5 日前完成 30 条逻辑链的小试，10 个 paired 任务产生 10 条普通链和 10 条对抗链，初稿另存；10 个 natural 任务另产 10 条。因此 raw 共 40 行，不能把 m2 当作第 4 组独立事件。1 月 10 日冻结数据，15 日锁定主实验，20 日换人复现，22 日截止。原计划为 500 个配对任务、60 条 dev、两套盲测各 60 条，按小试资源调整并记版本。
- **交接消息**：角色 / 接口版本 / 数据版本 / 路径或分支 / 新增依赖 / 运行命令 / 一条输入输出 / 已通过测试 / 未验证项 / 接收人。合并后由接收人重跑，不以“我电脑上能跑”代替验收。

### 谁检查谁

- [ ] **B→A**　5 条手写样例覆盖正常和四种错误，校验通过后统一字段。
- [ ] **A→B**　任务和 raw 对齐，配对版共用原文，审核前后均保留，自然组未注入计划。
- [ ] **B→C/D**　完成 release 检查，再拆包分发。测试答案、计划和审批记录不随推理输入发出。
- [ ] **C→A/D**　新进程能重载 M0 与已训练适配器，预测函数只收两个参数，真实推理失败会留下记录。
- [ ] **D→A**　两套测试各有逐条预测、有效分母、指标和可重算命令。UI 至少能演示正常、失真、恢复三种案例。
- [ ] **A→全组**　异机或新环境验收。技术报告直接写入课程平台，开头注明团队及姓名，代码与系统按平台要求提交。
