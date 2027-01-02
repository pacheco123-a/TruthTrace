"""C 的样例读取与监督边界检查。默认只依赖标准库。"""
import argparse
import json
from pathlib import Path

from ..contract import build_prompt, check_row, index, read_rows, require


def read_samples(path: Path) -> list[dict]:
    rows = read_rows(path)
    index(rows, "sample")
    return rows


def format_sample(row: dict) -> tuple[str, str]:
    check_row(row, "sample")
    prompt = build_prompt(row["source"], row["hops"])
    target = {k: row["target"][k] for k in ("first", "type", "evidence")}
    return prompt, json.dumps(target, ensure_ascii=False, separators=(",", ":"))


def encode_sample(row: dict, tokenizer, *, max_length=None) -> dict:
    """分别编码提示与答案，避免分词跨越监督边界。由因果模型内部移位。"""
    prompt, target = format_sample(row)
    prefix = tokenizer.apply_chat_template(
        [{"role": "user", "content": prompt}],
        tokenize=True, add_generation_prompt=True,
    )
    answer = tokenizer.encode(target, add_special_tokens=False)
    require(prefix and answer, "提示与目标均须有 token")
    ids = prefix + answer
    if max_length is not None:
        require(len(ids) <= max_length, f"{row['id']} 长度 {len(ids)} 超限，未截断")
    return {"input_ids": ids, "attention_mask": [1] * len(ids),
            "labels": [-100] * len(prefix) + answer}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--tokenizer", type=Path, help="可选，本地聊天分词器目录")
    parser.add_argument("--show", action="store_true", help="分别显示每个文件首条输入与目标")
    args = parser.parse_args()
    # PowerShell 可能把 *.jsonl 原样传给 Python。先检查全部输入，再加载分词器。
    paths = []
    for path in args.paths:
        if "*" in path.name or "?" in path.name:
            matches = sorted(p for p in path.parent.glob(path.name) if p.is_file())
            if not matches:
                parser.error(f"没有匹配的样例文件：{path}")
            paths.extend(matches)
        elif path.is_file():
            paths.append(path)
        else:
            parser.error(f"找不到样例文件：{path}")
    tokenizer = None
    if args.tokenizer:
        from transformers import AutoTokenizer
        tokenizer = AutoTokenizer.from_pretrained(args.tokenizer, local_files_only=True)
    for path in paths:
        rows = read_samples(path)
        for i, row in enumerate(rows):
            prompt, target = format_sample(row)
            if args.show and i == 0:
                print("输入", prompt, "\n目标", target)
            if tokenizer is not None:
                encoded = encode_sample(row, tokenizer)
                labels = encoded["labels"]
                n = labels.count(-100)
                require(labels[:n] == [-100] * n and n > 0 and labels[n:] == encoded["input_ids"][n:]
                        and tokenizer.decode(labels[n:]) == target, "监督区间错误")
                print(row["id"], "masked", n, "supervised", len(labels) - n)
        print("PASS", path, len(rows))


if __name__ == "__main__":
    main()
