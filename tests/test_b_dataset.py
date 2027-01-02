from pathlib import Path
import unittest

from truthtrace.contract import ContractError, index, read_rows


ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "truthtrace" / "dataset" / "fixtures" / "b_pilot_samples.jsonl"


class BPilotSamplesTests(unittest.TestCase):
    def test_five_samples_follow_public_contract_and_cover_all_labels(self):
        rows = read_rows(SAMPLES)
        indexed = index(rows, "sample")
        self.assertEqual(len(indexed), 5)
        self.assertEqual(
            {row["target"]["type"] for row in rows},
            {"无失真", "数值改变", "范围扩大", "条件丢失", "语气强化"},
        )

    def test_samples_use_distinct_source_families_and_include_recovery(self):
        rows = read_rows(SAMPLES)
        self.assertEqual(len({row["source_id"] for row in rows}), 5)
        # A later faithful hop does not erase an already observed first error.
        self.assertEqual(rows[1]["target"]["first"], 2)
        self.assertIn("40 个羽毛球场时段", rows[1]["hops"][2])
        self.assertEqual(rows[3]["target"]["first"], 2)
        self.assertIn("安全培训", rows[3]["hops"][2])
        self.assertIn("线上预约", rows[3]["hops"][2])

    def test_duplicate_ids_are_rejected(self):
        rows = read_rows(SAMPLES)
        with self.assertRaises(ContractError):
            index(rows + [rows[0]], "sample")


if __name__ == "__main__":
    unittest.main()
