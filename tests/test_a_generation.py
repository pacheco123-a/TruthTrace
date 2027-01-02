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
from truthtrace.generation.audit import audit_m1, repeated_rounds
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


class ReviewTests(unittest.TestCase):
    @staticmethod
    def response(payload):
        content = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
        return json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": content}}],
                           "usage": {"prompt_tokens": 100, "completion_tokens": 20}}).encode()

    @patch(HTTP)
    def test_false_chief_accept_is_logged_without_export_or_retry(self, connection):
        base = replay(PAIR)
        replies = [base(role, {}) for role in ["记者", "普通生成", "流量编辑", "事实核查员", "主编"]]
        replies[2] = {"hops": ["讲座有50个名额。", "周二最多来５０人。", "讲座上限为50人。"]}
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.side_effect = [self.response(r) for r in replies]
        with TemporaryDirectory() as tmp, chdir(tmp), redirect_stdout(io.StringIO()), \
                patch.dict(os.environ, DEEPSEEK_API_KEY="dummy-for-test"):
            with self.assertRaisesRegex(ContractError, "M3.*人工复核"):
                cli.run("paired")
            events = read_rows(next(Path("logs").glob("*/events.jsonl")))
            self.assertFalse(Path("outputs").exists())
        self.assertEqual(connection.return_value.request.call_count, 5)
        self.assertEqual(events[-1]["status"], "failed")
        chief = events[-2]
        self.assertEqual(chief["result"], replies[-1])
        self.assertEqual(chief["m3_check"]["counts"], [50, 50, 50, 50])
        self.assertEqual(chief["m3_check"]["numeric_first"], 0)
        self.assertEqual(chief["error_kind"], "consistency")
        self.assertFalse(chief["will_retry"])

    def test_m3_checks_first_round_and_recovery(self):
        job = dict(PAIR, plan=dict(PAIR["plan"], recover_at=3))
        base = replay(PAIR)

        def teacher(role, data):
            if role == "流量编辑":
                return {"hops": hops}
            return base(role, data)

        for hops in (["60人", "60人", "50人"], ["50人", "60人", "60人"],
                     ["五十人", "限50人报名", "五十人"],
                     ["五十人", base("记者", {})["source"], "五十人"]):
            with self.subTest(hops=hops), self.assertRaisesRegex(ContractError, "M3"):
                run_job(job, teacher)
        hops = ["50人", "60人", "50人"]
        self.assertEqual(run_job(job, teacher)[2]["hops"], hops)

    def test_m3_rejects_wrong_plan_and_false_clean_label(self):
        base = replay(PAIR)
        normal = dict(first=0, type="无失真", evidence="")

        def teacher(role, data):
            if role == "主编":
                return dict(action="accept", candidate=normal, reason="全程正常")
            return base(role, data)

        with self.assertRaisesRegex(ContractError, "与计划不一致"):
            run_job(PAIR, teacher)
        clean_job = dict(PAIR, plan=dict(first=0, type="无失真", recover_at=None))
        with self.assertRaisesRegex(ContractError, "第2轮已出现数量变化"):
            run_job(clean_job, teacher)

    def test_m3_ambiguous_counts_request_manual_review(self):
        base = replay(PAIR)

        def teacher(role, data):
            if role == "流量编辑":
                return {"hops": ["限五十人。", "限六十人。", "仅限六十人。"]}
            return base(role, data)

        events = []
        with redirect_stdout(io.StringIO()):
            rows = run_job(PAIR, cli.trace(teacher, PAIR, events, False))
        self.assertEqual(events[-1]["m3_check"]["status"], "manual_review")
        self.assertEqual(rows[1]["candidate"]["first"], 0)
        self.assertEqual(rows[2]["candidate"]["first"], 2)

    @patch(HTTP)
    def test_chief_format_retry_and_m1_warning_survive_export(self, connection):
        # 复现 j001。首错错标是 M1 的实验结果，主编的错误则违反传输格式。
        source = "周二讲座限50人参加。"
        changed = "周二讲座限80人参加。"
        wrong = dict(first=2, type="数值改变", evidence="限50人参加")
        replies = [
            {"source": source},
            {"hops": [source, source, "周二讲座限100人参加。"], "candidate": wrong},
            {"hops": [source, changed, changed]},
            dict(wrong, evidence=source),
            {"action": "rewrite", "reason": "证据要换成失真句", "candidate": dict(wrong, evidence=changed)},
            {"action": "accept", "reason": "应引用原文", "candidate": dict(wrong, evidence="限50人")},
        ]
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.side_effect = [self.response(r) for r in replies]
        out = io.StringIO()
        with TemporaryDirectory() as tmp, chdir(tmp), redirect_stdout(out), \
                patch.dict(os.environ, DEEPSEEK_API_KEY="dummy-for-test"), patch("builtins.input", return_value=""):
            cli.run("paired", step=True)
            events = read_rows(next(Path("logs").glob("*/events.jsonl")))
            root = next(Path("outputs").iterdir())
            rows = read_rows(root / "raw/chains.jsonl")
            verify_origin(read_rows(root / "jobs.jsonl"), rows)
        self.assertEqual([e["role"] for e in events], ["记者","普通生成","流量编辑","事实核查员","主编","主编"])
        self.assertEqual([r["variant"] for r in rows], ["m1", "m2", "m3"])
        self.assertEqual(rows[0]["candidate"], wrong)
        self.assertEqual(rows[0]["hops"], replies[1]["hops"])
        self.assertEqual(rows[1]["candidate"], replies[3])
        self.assertEqual(rows[2]["candidate"], replies[5]["candidate"])
        audit = events[1]["m1_check"]
        self.assertEqual((audit["status"], audit["candidate_first"], audit["numeric_first"]), ("warning", 2, 3))
        self.assertEqual(audit["counts"], [50, 50, 50, 100])
        self.assertEqual(events[1]["repeated_rounds"], [1, 2, 3])
        self.assertEqual(events[4]["result"], replies[4])
        self.assertEqual(events[4]["error_kind"], "format")
        self.assertTrue(events[4]["will_retry"])
        self.assertEqual((events[5]["attempt"], events[5]["review_round"]), (2, 1))
        bodies = [json.loads(c.args[2]) for c in connection.return_value.request.call_args_list]
        self.assertEqual(bodies[4]["messages"][1], bodies[5]["messages"][1])
        self.assertIn("上次回复未通过校验", bodies[5]["messages"][0]["content"])
        self.assertNotIn("plan", json.dumps(bodies[3]))
        self.assertEqual(bodies[1]["temperature"], bodies[2]["temperature"])
        self.assertIn("共 6 次请求", out.getvalue())
        self.assertIn("0.002160", out.getvalue())
        self.assertNotIn("dummy-for-test", str(events) + out.getvalue())

    @patch(HTTP)
    def test_invalid_json_blank_and_bad_evidence_exhaust_retries(self, connection):
        base = replay(PAIR)
        replies = [base(role, {}) for role in ["记者", "普通生成", "流量编辑", "事实核查员"]]
        replies.extend(["{", "   ", {"action":"accept", "reason":"不合规",
                                   "candidate":dict(first=2, type="数值改变", evidence="60 人")}])
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.side_effect = [self.response(r) for r in replies]
        with TemporaryDirectory() as tmp, chdir(tmp), redirect_stdout(io.StringIO()), \
                patch.dict(os.environ, DEEPSEEK_API_KEY="dummy-for-test"):
            with self.assertRaisesRegex(ContractError, "逐字摘自 source"):
                cli.run("paired")
            events = read_rows(next(Path("logs").glob("*/events.jsonl")))
            self.assertFalse(Path("outputs").exists())
        self.assertEqual(events[-1]["status"], "failed")
        self.assertEqual([e["will_retry"] for e in events if "will_retry" in e], [True, True, False])
        self.assertEqual(connection.return_value.request.call_count, 7)

    def test_blind_retry_and_semantic_rewrite_are_separate(self):
        base = replay(PAIR)
        events = []

        def teacher(role, data):
            if role == "事实核查员":
                chat = messages(role, data)
                self.assertNotIn("plan", json.dumps(chat))
                self.assertEqual(set(json.loads(chat[1]["content"].split("\n", 1)[1])), {"source", "hops"})
                if len(events) == 3:
                    return {"invalid": True}
            if role == "主编" and len(events) == 5:
                return {"action": "rewrite", "candidate": None, "reason": "换种表达"}
            return base(role, data)

        with redirect_stdout(io.StringIO()):
            run_job(PAIR, cli.trace(teacher, PAIR, events, False))
        checks = [(e["variant"], e["review_round"], e["attempt"]) for e in events
                  if e["role"] == "事实核查员"]
        self.assertEqual(checks, [("m2", 1, 1), ("m2", 1, 2), ("m3", 2, 1)])
        self.assertNotIn("error_kind", events[5])

    def test_budget_is_shared_by_all_roles(self):
        base = replay(PAIR)
        events = []

        def teacher(role, data):
            if role in ("记者", "流量编辑", "主编") and sum(e["role"] == role for e in events) < 2:
                return {}
            if role == "主编":
                return dict(action="rewrite", reason="正文需重写", candidate=None)
            return base(role, data)

        with redirect_stdout(io.StringIO()), self.assertRaisesRegex(ContractError, "剩余请求"):
            run_job(PAIR, cli.trace(teacher, PAIR, events, False))
        self.assertEqual(len(events), 11)

    def test_probe_and_natural_do_not_retry(self):
        probe = Mock(return_value={"source": ""})
        with self.assertRaises(ContractError):
            cli.report(PAIR, cli.trace(probe, PAIR, [], False, mode="probe"))
        probe.assert_called_once()
        natural = Mock(side_effect=[{"source": "校园音乐会。"}, {"text": "音乐会。"}, {"text": ""}])
        with self.assertRaises(ContractError):
            run_job(NAT, natural)
        self.assertEqual(natural.call_count, 3)

    def test_local_checks_are_conservative(self):
        candidate = dict(first=2, type="数值改变", evidence="50 人")
        source = "讲座限 50 人。"
        hops = ["讲座最多来５０人。", "讲座有 60 个名额。", "讲座限50人！"]
        audit = audit_m1(source, hops, candidate, dict(PAIR["plan"], recover_at=3))
        self.assertEqual((audit["numeric_first"], audit["status"]), (2, "no_numeric_conflict"))
        self.assertEqual(repeated_rounds(source, hops), [3])
        self.assertEqual(audit_m1(source, hops, candidate, PAIR["plan"])["status"], "warning")
        hops[0] = "仅开放五十个名额。"
        self.assertEqual(audit_m1(source, hops, candidate, PAIR["plan"])["status"], "manual_review")
        audit = audit_m1("周三限50人，周四限20人。", hops, candidate, PAIR["plan"])
        self.assertIsNone(audit["numeric_first"])
        audit = audit_m1("计划开馆。", ["拟开馆。","确定开放。","将开馆。"],
                         dict(first=2, type="语气强化", evidence="计划"), JOBS["j007"]["plan"])
        self.assertEqual(audit["status"], "manual_review")
