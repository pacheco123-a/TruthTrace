import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from truthtrace.contract import ContractError, LABELS, build_prompt, write_rows
from truthtrace.model.data import encode_sample, format_sample, main, read_samples

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "examples/processed"
PILOT = ROOT / "truthtrace/dataset/fixtures/b_pilot_samples.jsonl"


class CharacterTokenizer:
    def apply_chat_template(self, messages, *, tokenize, add_generation_prompt):
        assert tokenize and add_generation_prompt
        return list(map(ord, messages[0]["content"] + "\n助手\n"))

    def encode(self, text, *, add_special_tokens):
        assert not add_special_tokens
        return list(map(ord, text))


class ModelDataTests(unittest.TestCase):
    def test_cli_expands_literal_pattern_alongside_explicit_file(self):
        output = io.StringIO()
        with patch("sys.argv", ["data", str(PILOT), str(DATA / "*.jsonl")]), redirect_stdout(output):
            main()
        expected = [PILOT, *sorted(DATA.glob("*.jsonl"))]
        self.assertEqual(output.getvalue().splitlines(),
                         [f"PASS {p} {len(read_samples(p))}" for p in expected])

    def test_cli_rejects_unmatched_pattern(self):
        error = io.StringIO()
        pattern = str(DATA / "no_such_file_*.jsonl")
        with patch("sys.argv", ["data", str(PILOT), pattern]), redirect_stderr(error), \
                redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as raised:
            main()
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("no_such_file_", error.getvalue())

    def test_pilot(self):
        rows = read_samples(PILOT)
        self.assertCountEqual([r["target"]["type"] for r in rows], LABELS)
        for row in rows:
            prompt, target = format_sample(row)
            self.assertEqual(prompt, build_prompt(row["source"], row["hops"]))
            self.assertEqual(json.loads(target), row["target"])
            self.assertNotIn(row["source_id"], prompt)
            self.assertNotIn(row["id"], prompt)
        for i in (1, 3):
            self.assertEqual(rows[i]["target"]["first"], 2)

    def test_same_text_different_labels(self):
        m2, m3 = [read_samples(DATA / f"train_m{i}.jsonl")[0] for i in (2, 3)]
        self.assertEqual(format_sample(m2)[0], format_sample(m3)[0])
        self.assertNotEqual(format_sample(m2)[1], format_sample(m3)[1])

    def test_mask(self):
        for path in DATA.glob("*.jsonl"):
            for row in read_samples(path):
                prompt, target = format_sample(row)
                batch = encode_sample(row, CharacterTokenizer())
                n = len(prompt + "\n助手\n")
                self.assertEqual(batch["labels"], [-100] * n + list(map(ord, target)))
                self.assertEqual(batch["input_ids"][n:], batch["labels"][n:])
                self.assertEqual(batch["attention_mask"], [1] * (n + len(target)))
                with self.assertRaises(ContractError):
                    encode_sample(row, CharacterTokenizer(), max_length=n)

    def test_bad_rows(self):
        row = read_samples(DATA / "train_m1.jsonl")[0]
        for patch in ({"variant": "m1"}, {"hops": []},
                      {"target": dict(row["target"], evidence="不存在")}):
            with self.assertRaises(ContractError):
                format_sample(dict(row, **patch))
        with TemporaryDirectory() as d:
            path = Path(d) / "duplicate.jsonl"
            write_rows(path, [row, row])
            with self.assertRaises(ContractError):
                read_samples(path)
