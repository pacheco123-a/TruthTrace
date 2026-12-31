"""仅检查本地文件和模块接口。不会发起 API 请求或加载 GPU。"""
import inspect
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from truthtrace.generation import api as a
from truthtrace.dataset import api as b
from truthtrace.model import api as c
from truthtrace.analysis import api as d
from truthtrace.contract import (ContractError, check_row, read_rows, write_rows, parse,
                                 predict_rows, build_prompt)
from truthtrace.verify import verify_release, verify_origin, verify_gold
from truthtrace.scoring import score, propagation

EX = Path(__file__).resolve().parents[1] / "examples"
CTL, NAT = "test_controlled", "test_natural"


def load(split):
    return [read_rows(EX/p) for p in (
        f"blind/{split}.jsonl", f"private/{split}.gold.jsonl", f"predictions/{split}.pred.jsonl")]


class SharedTests(unittest.TestCase):
    def setUp(self):
        self.x, self.g, self.pred = load(CTL)

    def test_public_parameters(self):
        for fn, names, kw in [
            (a.generate, "job student", ["student"]),
            (b.prepare, "root decisions", []),
            (c.train, "train_path dev_path run_dir seed", ["seed"]),
            (c.load_predictor, "run_dir", []),
            (d.predict_file, "blind_path pred_path predictor", []),
            (d.evaluate, "blind_path gold_path pred_path split", ["split"]),
            (d.launch, "predictor", [])]:
            params = inspect.signature(fn).parameters
            self.assertEqual(list(params), names.split(), fn.__name__)
            self.assertEqual([n for n,p in params.items() if p.kind == p.KEYWORD_ONLY], kw)
        self.assertEqual(inspect.signature(c.train).parameters["seed"].default, 42)
        self.assertIsNone(inspect.signature(a.generate).parameters["student"].default)

    def test_examples_match(self):
        self.assertEqual(verify_release(EX)[CTL], 5)

    def test_release_detects_wrong_gold_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = shutil.copytree(EX, Path(tmp)/"release")
            path = root/"private/test_controlled.gold.jsonl"
            # 仍是原文中的合法证据，但与已签收的人工裁定不同。
            path.write_text(path.read_text(encoding="utf8").replace("学生须提前预约", "提前预约"),
                            encoding="utf8")
            with self.assertRaisesRegex(ContractError, "测试答案与人工裁定不一致"):
                verify_release(root)

    def test_jobs_and_labels(self):
        rows = read_rows(EX/"jobs.jsonl")
        for r in rows:
            check_row(r, "job")
        for bad in [dict(rows[-1],plan=rows[0]["plan"]), dict(rows[-1],n_hops=4),
                    dict(rows[0],split="test_natural"),dict(rows[0],pair_id="pc01")]:
            with self.assertRaises(ContractError):
                check_row(bad, "job")

    def test_first_error_survives_recovery(self):
        self.assertEqual(self.g[0]["states"], [0,1,0])
        self.assertEqual(self.g[0]["first"], 2)
        check_row(self.g[0], "gold")
        with self.assertRaises(ContractError):
            check_row(dict(self.g[0],first=0,type="无失真",evidence=""), "gold")

    def test_strict_target(self):
        ok = dict(first=2,type="条件丢失",evidence="须提前预约")
        check_row(dict(self.x[0], target=ok), "sample")
        for change in ({"first":0},{"first":4},{"first":True},{"first":"2"},{"type":"条件遗漏"},
                       {"type":"无失真"},{"evidence":"免预约"},{"evidence":""},{"extra":1}):
            with self.subTest(change=change), self.assertRaises(ContractError):
                check_row(dict(self.x[0], target=ok | change), "sample")

    def test_gold_unknown_before_error(self):
        gold = dict(self.g[0], first=None, type=None, evidence=None, states=[None,1,0])
        check_row(gold, "gold")
        with self.assertRaises(ContractError):
            check_row(dict(gold, first=2), "gold")

    def test_sample_id_never_in_prompt(self):
        seen = []
        def spy(source, hops):
            seen.append((source,hops))
            return '{"first":0,"type":"无失真","evidence":""}'
        results = predict_rows(self.x, spy)
        self.assertEqual(seen, [(r["source"],r["hops"]) for r in self.x])
        body = json.loads(build_prompt(*seen[0]).split("\n",1)[1])
        self.assertEqual(set(body), {"source","hops"})
        self.assertEqual(body["hops"][0], {"round":1,"text":self.x[0]["hops"][0]})
        self.assertEqual(len(results), len(self.x))
        for extra in ("target","states","pair_id","mode","plan"):
            with self.assertRaises(ContractError):
                predict_rows([dict(self.x[0], **{extra:0})], spy)
        self.assertEqual(len(seen), len(self.x))

    def test_bad_output_preserves_id(self):
        def broken(source, hops):
            raise RuntimeError()
        for fn,code in [(broken, "inference_error"),(lambda *_:"bad data", "invalid_json"),
                        (lambda *_:'{"first":0,"type":"无失真","evidence":"x"}',"invalid_target"),
                        (lambda *_:'{"first":1,"first":2}',"invalid_json")]:
            row = predict_rows(self.x[:1], fn)[0]
            self.assertEqual(row, {"id":self.x[0]["id"],"prediction":None,"error":code})

    def test_unordered_scores_include_failure(self):
        stats = score(self.x,self.g,self.pred,CTL)
        self.assertEqual(stats, score(self.x,self.g,self.pred[::-1],CTL))
        self.assertEqual(stats["first_accuracy"], 3/5)
        self.assertEqual(stats["pair_accuracy"], 1)
        self.assertEqual(stats["format_error_rate"], 1/5)
        self.assertAlmostEqual(stats["macro_f1"], 8/15)

    def test_missing_duplicate_extra(self):
        for records in (self.pred[1:], self.pred+self.pred[:1],
                        self.pred+[dict(self.pred[0],id="foreign")]):
            with self.assertRaises(ContractError):
                score(self.x,self.g,records,CTL)

    def test_pair_requires_same_ending_and_distinct_path(self):
        for hops in [self.x[0]["hops"], self.x[1]["hops"][:-1]+["改了结尾"]]:
            with self.assertRaises(ContractError):
                verify_gold([self.x[0],dict(self.x[1],hops=hops)]+self.x[2:],self.g,CTL)

    def test_source_id_cannot_cross_splits(self):
        jobs, raw = read_rows(EX/"jobs.jsonl"), read_rows(EX/"raw/chains.jsonl")
        jobs[1]["source_id"] = raw[3]["source_id"] = jobs[0]["source_id"]
        with self.assertRaisesRegex(ContractError, "泄漏"):
            verify_origin(jobs,raw)

    def test_missing_variant_detected(self):
        jobs, raw = read_rows(EX/"jobs.jsonl"), read_rows(EX/"raw/chains.jsonl")
        with self.assertRaises(ContractError):
            verify_origin(jobs,[r for r in raw if r["variant"]!="m2"])

    def test_unknown_type_scored_only_on_position(self):
        x,g,p = load(NAT)
        stats = score(x,g,p,NAT)
        self.assertEqual((stats["n_first"],stats["n_type"]), (3,2))
        self.assertIsNone(stats["pair_accuracy"])
        self.assertEqual(stats["first_accuracy"],2/3)

    def test_current_vs_cumulative(self):
        _,g,_ = load(NAT)
        g[1]["states"] = [0,0,1,0,0]
        g[2]["states"] = [0,0,0,1,None]
        last = propagation(g)[-1]
        self.assertEqual((last["current"],last["cumulative"]), (0,1/2))
        self.assertEqual((last["n_current"],last["n_complete"]), (2,2))

    def test_roundtrip_from_predictor_to_d(self):
        with tempfile.TemporaryDirectory() as temp:
            dest=Path(temp)/"中文路径"/"test.pred.jsonl"
            blind=EX/"blind/test_controlled.jsonl"
            def fake(source,hops):
                return '{"first":0,"type":"无失真","evidence":""}'
            d.predict_file(blind,dest,fake)
            stats=d.evaluate(blind,EX/"private/test_controlled.gold.jsonl",dest,split=CTL)
            self.assertEqual(stats["first_accuracy"],1/5)
            self.assertEqual(stats["pair_accuracy"],0)
            self.assertIsNone(json.loads(dest.read_text("utf8").splitlines()[0])["error"])
            with self.assertRaises(FileExistsError):
                write_rows(dest,self.x)

    def test_non_json_lines_and_duplicate_keys_rejected(self):
        for bad in ('{"x":1,"x":2}', '{"x":NaN}'):
            with self.assertRaises(ContractError):
                parse(bad)
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/"broken.jsonl"
            p.write_text('{"id":"a"}\n\n',encoding="utf8")
            with self.assertRaisesRegex(ContractError, ":2 "):
                read_rows(p)


if __name__ == "__main__":
    unittest.main()
