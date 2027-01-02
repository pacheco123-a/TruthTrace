"""两种教师后端。回放只认教学样例，联网只用官方固定地址。"""
import json
from http.client import HTTPException, HTTPSConnection
from pathlib import Path

from ..contract import index, nonempty, parse, read_rows, require
from .prompts import messages

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def replay(job):
    """把现有手写样例拆成各角色的返回值，供离线联调。"""
    jobs = index(read_rows(EXAMPLES / "jobs.jsonl"), "job")
    key = job["id"]
    require(key in jobs and (job == jobs[key] or job == dict(jobs[key], split="pilot")),
            "离线回放仅支持未改动的 examples 任务，不能为新事实编造答案")
    rows = index(read_rows(EXAMPLES / "raw/chains.jsonl"), "raw")
    first = rows[key, "m1" if job["mode"] == "paired" else job["mode"]]
    texts = iter(first["hops"])

    def answer(role, data):
        if role == "记者":
            return {"source": first["source"]}
        if role == "自然转述":
            return {"text": next(texts)}
        if role == "普通生成":
            return {"hops": first["hops"], "candidate": first["candidate"]}
        if role == "流量编辑":
            return {"hops": rows[key, "m2"]["hops"] if job["mode"] == "paired" else first["hops"]}
        if role == "事实核查员":
            return rows[key, "m2"]["candidate"]
        if role == "主编":
            return {"action": "accept", "reason": "回放手写审核结果",
                    "candidate": rows[key, "m3"]["candidate"]}
        raise ValueError("未知角色")

    answer.is_replay = True
    return answer


class DeepSeek:
    model = "deepseek-flash"

    def __init__(self, key):
        if not nonempty(key) or not key.isascii() or any(c.isspace() for c in key):
            raise ValueError("请在本机提供有效的 DEEPSEEK_API_KEY，勿发到聊天中")
        self._key = key
        self.usage = {}

    def __call__(self, role, data):
        # 每次只有一组 system / user 消息，不携带历史。技术错误不自动重试。
        self.usage = {}
        body = {
            "model": self.model, "messages": messages(role, data),
            "response_format": {"type": "json_object"},
            "thinking": {"type": "disabled"}, "stream": False,
            "temperature": 0.7 if role == "自然转述" else 0.2,
            "max_tokens": 256 if role in ("记者", "自然转述") else 768,
        }
        conn = HTTPSConnection("api.deepseek.com", timeout=60)
        try:
            conn.request("POST", "/chat/completions", json.dumps(body).encode(),
                         {"Authorization": f"Bearer {self._key}", "Content-Type": "application/json"})
            response = conn.getresponse()
            if response.status != 200:
                hint = {401: "检查密钥", 402: "检查 API 余额", 429: "请求过快，稍后再试"}
                raise RuntimeError(f"DeepSeek HTTP {response.status}，{hint.get(response.status, '检查接口状态')}")
            result = json.loads(response.read())
        except (OSError, HTTPException) as exc:
            raise RuntimeError(f"DeepSeek 连接失败（{type(exc).__name__}），未重试") from None
        finally:
            conn.close()

        usage = result.get("usage") or {}
        self.usage = {k: usage.get(k) for k in ("prompt_tokens", "completion_tokens")}
        inp, out = self.usage.values()
        if type(inp) is int and type(out) is int:
            # 按 2027-01-01 官方 Flash 高峰未命中价估算，实际以账单为准。
            self.usage["estimate_cny"] = (2 * inp + 8 * out) / 1_000_000
        choices = result.get("choices")
        require(choices and choices[0].get("finish_reason") == "stop", "模型输出未正常结束")
        text = choices[0]["message"]["content"]
        require(nonempty(text), "模型返回空内容")
        return parse(text)
