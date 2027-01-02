"""D 的文件交接与案例回归，只用虚构样例。"""
import io
import json
import shutil
import tempfile
import unittest
from contextlib import chdir, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from truthtrace.analysis.api import evaluate, predict_file
from truthtrace.analysis.__main__ import main
from truthtrace.analysis.batch import demo_predictor, predict_run, score_run
from truthtrace.analysis.ui import inspect_chain
from truthtrace.contract import ContractError, read_rows, write_rows

EX = Path(__file__).resolve().parents[1] / "examples"
CTL, NAT = "test_controlled", "test_natural"


def example_score(split, pred=None):
    return evaluate(EX / f"blind/{split}.jsonl", EX / f"private/{split}.gold.jsonl",
                    pred or EX / f"predictions/{split}.pred.jsonl", split=split)


class FileTests(unittest.TestCase):
    def test_shuffled_failures_and_recovery(self):
        rows = read_rows(EX / f"predictions/{CTL}.pred.jsonl")
        stats = example_score(CTL)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "reverse.jsonl"
            write_rows(path, reversed(rows))
            self.assertEqual(example_score(CTL, path), stats)
        self.assertEqual(stats["first_accuracy"], 3/5)
        self.assertEqual(stats["format_error_rate"], 1/5)
        self.assertEqual(stats["by_type"]["范围扩大"]["f1"], 0)
        self.assertEqual(stats["pair_accuracy"], 1)
        recovery = next(r for r in rows if r["id"] == "lib_008_A")
        self.assertEqual(recovery["prediction"]["first"], 2)

    def test_undecided_type(self):
        stats = example_score(NAT)
        self.assertEqual((stats["n_first"], stats["n_type"]), (3, 2))
        self.assertEqual(stats["first_accuracy"], 2/3)
        self.assertEqual(stats["by_type"]["语气强化"]["n"], 1)
        self.assertIsNone(stats["pair_accuracy"])

    def test_failed_rows_keep_ids_and_only_two_inputs(self):
        blind = EX / f"blind/{NAT}.jsonl"
        rows = read_rows(blind)
        predictor = Mock(side_effect=["bad", "{}", RuntimeError()])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pred.jsonl"
            predict_file(blind, path, predictor)
            result = read_rows(path)
            self.assertEqual([r["id"] for r in result], [r["id"] for r in rows])
            self.assertEqual([r["error"] for r in result],
                             ["invalid_json", "invalid_target", "inference_error"])
            self.assertEqual([c.args for c in predictor.call_args_list],
                             [(r["source"], r["hops"]) for r in rows])
            self.assertTrue(all(not c.kwargs for c in predictor.call_args_list))
            self.assertEqual(example_score(NAT, path)["inference_error_rate"], 1/3)


class RunTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "data"
        self.run = Path(tmp.name) / "联调"
        self.curve = self.run / "propagation.json"
        shutil.copytree(EX / "blind", self.root / "blind")

    def test_replay_before_gold_and_report(self):
        predict_run(self.root / "blind", self.run, demo_predictor())
        self.assertTrue((self.run / "predictions.lock.json").exists())
        with self.assertRaises(FileExistsError):
            predict_run(self.root / "blind", self.run, demo_predictor())
        shutil.copytree(EX / "private", self.root / "private")
        stats = score_run(self.root, self.run, self.curve, demo=True)
        for split in (CTL, NAT):
            expected = example_score(split)
            self.assertEqual(stats[split], expected)
            file = self.run / f"{split}.metrics.json"
            self.assertEqual(json.loads(file.read_text("utf-8")), expected)
            self.assertNotIn(b"\r", file.read_bytes())
        curve = json.loads(self.curve.read_text("utf-8"))
        self.assertEqual([r["first_count"] for r in curve], [0, 0, 1, 1, 0])
        self.assertEqual(curve[-1]["current"], 2/3)
        report = (self.run / "report.html").read_text("utf-8")
        for text in ("虚构样例", "<svg", "j005", "invalid_json", "j006", "j009", "j010", "人工标注有恢复"):
            self.assertIn(text, report)

    def test_check_both_splits_before_opening_any_gold(self):
        predict_run(self.root / "blind", self.run, demo_predictor())
        for path in [self.run / f"{NAT}.pred.jsonl", self.root / f"blind/{CTL}.jsonl"]:
            original = path.read_bytes()
            path.write_bytes(original + b"\n")
            with self.assertRaisesRegex(ContractError, "锁定"):
                score_run(self.root, self.run, self.curve)
            path.write_bytes(original)
        self.assertFalse(self.curve.exists())

    def test_batch_outage_preserves_failures_without_lock(self):
        with self.assertRaisesRegex(ContractError, "全部预测失败"):
            predict_run(self.root / "blind", self.run, Mock(side_effect=RuntimeError()))
        self.assertEqual(len(read_rows(self.run / f"{CTL}.pred.jsonl")), 5)
        self.assertFalse((self.run / "predictions.lock.json").exists())

    def test_cli_loads_once_then_scores_without_model(self):
        with chdir(self.root.parent), redirect_stdout(io.StringIO()):
            with patch("truthtrace.model.api.load_predictor", return_value=demo_predictor()) as load:
                with patch("sys.argv", ["analysis", "predict", "data/blind", "runs/mock"]):
                    main()
                load.assert_called_once_with(Path("runs/mock"))
            shutil.copytree(EX / "private", self.root / "private")
            with patch("sys.argv", ["analysis", "score", "data", "outputs/mock"]):
                main()
            self.assertTrue(Path("outputs/data/propagation.json").is_file())
            self.assertTrue(Path("outputs/mock/report.html").is_file())

    def test_human_states_with_recovery_and_unknown_round(self):
        predict_run(self.root / "blind", self.run, demo_predictor())
        write_rows(self.root / f"private/{CTL}.gold.jsonl", read_rows(EX / f"private/{CTL}.gold.jsonl"))
        gold = read_rows(EX / f"private/{NAT}.gold.jsonl")
        gold[1]["states"] = [0, 0, 1, 0, 0]
        gold[2]["states"] = [0, 0, 0, 1, None]
        write_rows(self.root / f"private/{NAT}.gold.jsonl", gold)
        score_run(self.root, self.run, self.curve, demo=True)
        last = json.loads(self.curve.read_text("utf-8"))[-1]
        self.assertEqual((last["current"], last["cumulative"]), (0, 0.5))
        self.assertEqual((last["n_current"], last["n_complete"]), (2, 2))


class InterfaceTests(unittest.TestCase):
    def test_cases(self):
        predictor = demo_predictor()
        cases = {r["id"]: inspect_chain(predictor, r["source"], "\n".join(r["hops"]))
                 for r in read_rows(EX / f"blind/{CTL}.jsonl")}
        self.assertEqual(cases["lib_008_B"], ("0 · 全程正常", "无失真", ""))
        self.assertEqual(cases["lib_008_A"], ("第 2 轮", "条件丢失", "学生须提前预约"))
        self.assertEqual(cases["j007"][1], "语气强化")
        self.assertIn("invalid_json", cases["j005"][0])

    def test_input_errors_do_not_call_model(self):
        predictor = Mock(side_effect=["{}", RuntimeError("private")])
        for text in ("A\nB", "A\n\nC", "A\nB\nC\nD\nE\nF"):
            self.assertIn("输入有误", inspect_chain(predictor, "原文", text)[0])
        predictor.assert_not_called()
        for code in ("invalid_target", "inference_error"):
            result = inspect_chain(predictor, "原文", "A\nB\nC")
            self.assertIn(code, result[0])
            self.assertNotIn("private", result[0])
            self.assertEqual(result[1:], ("", ""))
