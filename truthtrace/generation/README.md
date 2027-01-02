# A 的第一阶段练习 · 1 月 1 至 2 日

**目标**　看懂一条通知如何变成三个版本，用一次真实请求验证教师模型，再生成一条完整链。只用虚构样例。30 条链的小试留到 1 月 3 至 5 日。

## 1 月 1 日 · 先做一次核查员

在文件资源管理器里打开有 `examples`、`tests` 和 `truthtrace` 三个文件夹的 **TruthTrace** 目录。在地址栏输入 `powershell` 并回车。用 Python 3.11 或 3.12 即可，无需安装第三方库。

```powershell
python -m truthtrace.generation demo --step
```

每次回车看一个角色的输出。去掉 `--step` 可直接看完整结果。这里回放的是 [手写样例](../../examples/raw/chains.jsonl)，即使配置了密钥也不会联网。

1. **记者**只看 B 的事实表，写一次原文。确认讲座是周二、限 50 人。这句话被三版共同使用。
2. **普通生成**一次完成转述和答案，得到 m1。它是对照组。接下来，流量编辑从同一原文重新开始。
3. **流量编辑**按计划改写。看到“周二讲座限 60 人”时，自己先写下第几轮第一次出错、哪类错误、证据是哪几个字。
4. **事实核查员**只看原文和各轮正文。检查输入中没有 `plan`。它在手写示例里漏报了，m2 仍保留这个错误。C 的学生模型还没接入时可用 `student=None`。
5. **主编**核对计划与初稿。m3 保留“第 2 轮 / 数值改变 / 50 人”。对比 m2 和 m3，找出哪一项变了。真实模型也可能第一次就答对，两版相同是允许的。
6. **自然组**另起一条音乐会通知。每次只把上一句交给下一个人。观察五次输入，不许纠偏或挑选回复，最后的 `candidate` 是 `null`。

结尾应出现 **PASS | 2 个任务，4 行 raw**。打开终端给出的 `outputs/.../raw/chains.jsonl` 看正文，打开 `logs/.../events.jsonl` 对照角色输入输出。每次会建新目录。复制末尾的复查命令，看到 jobs 为 2、raw 为 4，即可确认任务和版本配齐。

**组长收尾**　到 [仓库协作者页](https://github.com/pacheco123-a/TruthTrace/settings/access) 核对三人是否接受邀请，收齐考试日期、显卡情况和 1 月 5 日可联调时间。请 B 在 1 月 2 日给 5 条手写样例及标注说明，覆盖正常和四类失真。请 C 告知 M0 预测器进度，请 D 反馈评分自测结果。

## 1 月 2 日 · 从一次请求开始

1. 在 [DeepSeek 开放平台](https://platform.deepseek.com/api_keys) 查看可用的 API 额度并创建或使用自己的 Key。先和组员约定费用上限。密钥仅在本机输入，别复制到聊天、代码、群消息或仓库。
2. 在同一个项目目录运行下面**一条**命令。看到密钥提示后再粘贴并回车，输入不会显示。程序优先读取已有的 `DEEPSEEK_API_KEY`，否则只在本次进程使用你输入的密钥。

```powershell
python -m truthtrace.generation probe
```

看到 **API PASS** 后读记者原文，手动核对“周二”“讲座”“50 人上限”，再看估算费用。此命令只调用记者一次，最多输出 256 tokens。若事实有误，先检查 [记者提示词](prompts.py)，暂停后续请求。

3. 原文正确后，用下面的命令从头试一条完整的讲座任务。它会重新调用记者，因此原文措辞可能和上一步不同。

```powershell
python -m truthtrace.generation paired
```

正常请求 5 次，主编每退回一次会再调用编辑、核查员和主编，最多退回 2 次，总计最多 11 次。看到 **PASS | 1 个任务，3 行 raw** 后，核对三版原文相同、每版 3 轮、证据逐字来自原文。对照日志确认 m3 的判断有正文支持。通过结构校验仍需要你检查语义。

4. 预算允许时可运行 `python -m truthtrace.generation natural`。记者一次，加五轮转述，共 6 次。到这里就停，先别批量生成。

**费用与报错**　选择 [deepseek-flash](https://api-docs.deepseek.com/zh-cn/) 的非思考模式。[官方价格表](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/) 在 2027 年 1 月 1 日给出的高峰未命中输入、输出分别为每百万 tokens 2 元、8 元。代码按该口径估算，账单为准。技术失败不会自动重试，之前的成功请求可能已计费。[常见错误](https://api-docs.deepseek.com/zh-cn/quick_start/error_codes/) 中，401 检查 Key，402 检查余额，429 稍后再试。只分享错误码和角色名。

## 读代码和交接

- 从 [提示词](prompts.py) 看到 [生成流程](api.py) 的 `run_job`。先找唯一一次记者调用，再读自然组循环，最后看初稿怎样保留。[教师后端](teachers.py) 和 [命令行](__main__.py) 负责 API、回放、日志和落盘。
- 从根目录运行 `python -m truthtrace.check demo` 和 `python -m unittest discover -s tests -v`。前者检查公共样例，后者包含 [A 的测试](../../tests/test_a_generation.py)。两者都不访问真实 API。
- B 可在根目录用下面的 Python 片段验证交接。默认回放模式下，`generate(job: dict, *, student: Predictor | None = None) -> list[dict]` 只接受已有样例。新事实需要另接真实教师。公共函数显式启用 `TRUTHTRACE_TEACHER=deepseek` 并提供环境变量密钥才会联网，日常练习保持默认即可。

```python
from truthtrace.contract import read_rows
from truthtrace.generation.api import generate
from truthtrace.verify import verify_origin

job = next(x for x in read_rows("examples/jobs.jsonl") if x["id"] == "j001")
rows = generate(job, student=None)
verify_origin([job], rows)
print([r["variant"] for r in rows])  # ['m1', 'm2', 'm3']
```

**交给 B**　只发本次试跑对应的 jobs、raw 和生成记录，标明接口 v1.0、pilot、回放或真实调用、是否人工检查。样例不进正式实验。真实批量生成、断点续跑和按 pair_id 联合生成可控测试对留到后续阶段。

**同步代码**　若当前文件夹没有 .git，请保留这份本地练习。另行克隆组仓库，在克隆目录切换到自己的 `feat/a-generation` 分支，先比较远程版本，再仅同步 `truthtrace/generation/` 下的 README.md、api.py、prompts.py、teachers.py、`__main__.py` 和 `tests/test_a_generation.py`。在克隆目录重跑测试。不要上传密钥、日志、输出或缓存目录。
