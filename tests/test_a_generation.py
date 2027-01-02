"""A 第一阶段。用手写样例和模拟 HTTP 响应，所有测试离线执行。"""
import io
import json
import os
import unittest
from contextlib import chdir, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from truthtrace.contract import ContractError, index, read_rows
from truthtrace.generation import __main__ as cli
from truthtrace.generation.api import generate, run_job
from truthtrace.generation.prompts import messages
from truthtrace.generation.teachers import DeepSeek, replay
from truthtrace.verify import verify_origin

EX = Path(__file__).resolve().parents[1] / "examples"
JOBS = index(read_rows(EX / "jobs.jsonl"), "job")
PAIR, NAT = JOBS["j001"], JOBS["j008"]
HTTP = "truthtrace.generation.teachers.HTTPSConnection"


@patch.dict(os.environ, TRUTHTRACE_TEACHER="demo")
class GenerationTests(unittest.TestCase):
    @patch(HTTP)
    def test_default_offline_preserves_fixture(self, connection):
        rows = generate(PAIR) + generate(NAT)
        verify_origin([PAIR, NAT], rows)
        self.assertEqual(rows, [r for r in read_rows(EX / "raw/chains.jsonl")
                                if r["id"] in ("j001", "j008")])
        with self.assertRaises(ContractError):
            generate(dict(PAIR, facts=["不同的讲座。"]))
        connection.assert_not_called()

    def test_one_reporter_and_blind_checker(self):
        calls = []
        student = Mock(return_value="bad json")
        rows = run_job(PAIR, cli.trace(replay(PAIR), PAIR, calls, False), student=student)
        self.assertEqual([x["role"] for x in calls], ["记者","普通生成","流量编辑","事实核查员","主编"])
        self.assertEqual(len({r["source"] for r in rows}), 1)
        self.assertEqual(calls[0]["request"], {"facts": PAIR["facts"]})
        student.assert_called_once_with(rows[1]["source"], rows[1]["hops"])
        self.assertEqual(calls[-1]["request"]["student"]["error"], "invalid_json")
        data = calls[3]["request"]
        self.assertEqual(set(data), {"source", "hops"})
        text = messages("事实核查员", data)[1]["content"]
        self.assertNotIn("plan", text)
        self.assertNotIn("j001", text)
        self.assertEqual([x["candidate"]["first"] for x in rows], [2, 0, 2])

    def test_natural_sees_only_previous_text(self):
        events, student = [], Mock()
        row, = run_job(NAT, cli.trace(replay(NAT), NAT, events, False), student=student)
        self.assertEqual(len(row["hops"]), 5)
        self.assertIsNone(row["candidate"])
        student.assert_not_called()
        previous = [row["source"]] + row["hops"][:-1]
        self.assertEqual([e["request"] for e in events[1:]], [{"text": x} for x in previous])
        for event, text in zip(events[1:], previous, strict=True):
            chat = messages("自然转述", event["request"])
            self.assertEqual(len(chat), 2)
            self.assertEqual(chat[1]["content"], text)

    def test_rewrite_does_not_replace_first_draft(self):
        base = replay(PAIR)
        reviews = []

        def teacher(role, data):
            if role == "主编":
                reviews.append(data)
                if len(reviews) == 1:
                    return {"action": "rewrite", "candidate": None, "reason": "调整措辞"}
            if role == "流量编辑" and "feedback" in data:
                return {"hops": ["周二讲座有 50 个名额。", "周二可去 65 人。", "周二限 65 人。"]}
            return base(role, data)

        _, before, after = run_job(PAIR, teacher)
        self.assertEqual(len(reviews), 2)
        self.assertIn("60", before["hops"][1])
        self.assertIn("65", after["hops"][1])
        self.assertEqual(before["candidate"]["first"], 0)

    def test_retry_bound_and_rejection(self):
        base = replay(PAIR)
        for action, count in [("rewrite", 11), ("reject", 5)]:
            def answer(role, data):
                if role == "主编":
                    return {"action": action, "candidate": None, "reason": "有歧义"}
                return base(role, data)
            teacher = Mock(side_effect=answer)
            with self.assertRaisesRegex(ValueError, "整组"):
                run_job(PAIR, teacher)
            self.assertEqual(teacher.call_count, count)

    @patch(HTTP)
    def test_mock_api_and_logs(self, connection):
        result = {"choices": [{"finish_reason": "stop", "message": {
            "content": json.dumps({"source": "周二讲座限 50 人。"})}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20}}
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps(result).encode()
        out = io.StringIO()
        with TemporaryDirectory() as tmp, chdir(tmp), redirect_stdout(out), \
                patch.dict(os.environ, DEEPSEEK_API_KEY="dummy-for-test"):
            cli.run("probe")
            log = next(Path("logs").glob("*/events.jsonl"))
            self.assertEqual(read_rows(log)[0]["estimate_cny"], 0.00036)
            self.assertNotIn("dummy-for-test", log.read_text("utf8") + out.getvalue())
            self.assertFalse(Path("outputs").exists())
        self.assertIn("API PASS", out.getvalue())
        connection.assert_called_once_with("api.deepseek.com", timeout=60)
        request = connection.return_value.request
        request.assert_called_once()
        method, url, body, headers = request.call_args.args
        self.assertEqual((method, url), ("POST", "/chat/completions"))
        self.assertEqual(headers["Authorization"], "Bearer dummy-for-test")
        self.assertEqual(json.loads(body)["response_format"], {"type": "json_object"})
        self.assertEqual(json.loads(body)["max_tokens"], 256)

    @patch(HTTP)
    def test_api_failure_no_retry_no_partial_file(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 401
        with TemporaryDirectory() as tmp, chdir(tmp), redirect_stdout(io.StringIO()), \
                patch.dict(os.environ, DEEPSEEK_API_KEY="dummy-for-test"):
            with self.assertRaisesRegex(RuntimeError, "401"):
                cli.run("paired")
            self.assertFalse(Path("outputs").exists())
            self.assertEqual(read_rows(next(Path("logs").glob("*/events.jsonl")))[-1]["status"], "failed")
        connection.return_value.request.assert_called_once()

    @patch(HTTP)
    def test_missing_key_and_empty_json(self, connection):
        with self.assertRaises(ValueError):
            DeepSeek(None)
        connection.assert_not_called()
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"choices":[{"finish_reason":"stop","message":{"content":"  "}}]}'
        with self.assertRaisesRegex(ContractError, "空内容"):
            run_job(NAT, DeepSeek("dummy-for-test"))
        connection.return_value.request.assert_called_once()

    @patch(HTTP)
    def test_demo_is_always_offline_and_repeatable(self, connection):
        with TemporaryDirectory() as tmp, chdir(tmp), redirect_stdout(io.StringIO()), \
                patch.dict(os.environ, TRUTHTRACE_TEACHER="deepseek"), patch("builtins.input", return_value=""):
            cli.run("demo", step=True)
            cli.run("demo")
            roots = list(Path("outputs").iterdir())
            self.assertEqual(len(roots), 2)
            for root in roots:
                jobs = read_rows(root / "jobs.jsonl")
                rows = read_rows(root / "raw/chains.jsonl")
                self.assertTrue(all(j["split"] == "pilot" for j in jobs))
                self.assertEqual(len(rows), 4)
                verify_origin(jobs, rows)
        connection.assert_not_called()
