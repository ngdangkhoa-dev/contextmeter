import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from contextmeter.core import estimate_tokens, scan
from contextmeter.cli import main, to_json


def write(root, rel, content, binary=False):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = "wb" if binary else "w"
    kwargs = {} if binary else {"encoding": "utf-8"}
    with open(path, mode, **kwargs) as fh:
        fh.write(content)
    return path


def test_empty_file_zero_tokens(tmp_path):
    write(tmp_path, "empty.txt", "")
    result = scan(str(tmp_path))
    assert result.total_files == 1
    assert result.total_tokens == 0


def test_ascii_formula():
    text = "a" * 400
    tokens, dense = estimate_tokens(text)
    assert dense is False
    assert tokens == 100  # 400 / 4


def test_ascii_file_scanned_with_formula(tmp_path):
    write(tmp_path, "code.py", "x" * 800)
    result = scan(str(tmp_path))
    assert result.total_tokens == 200  # 800 / 4


def test_vietnamese_uses_denser_divisor():
    # Heavily accented Vietnamese text: >2% non-ASCII characters.
    text = "Tiếng Việt có rất nhiều dấu thanh và dấu mũ trong câu này. " * 10
    tokens, dense = estimate_tokens(text)
    assert dense is True
    expected = int(len(text) / 3.2 + 0.5)
    assert tokens == expected
    # And it must cost MORE than the plain ASCII divisor would give.
    assert tokens > int(len(text) / 4.0 + 0.5)


def test_binary_file_skipped(tmp_path):
    write(tmp_path, "blob.bin", b"\x89PNG\x00\x01\x02" + b"\x00" * 100, binary=True)
    write(tmp_path, "ok.txt", "hello world")
    result = scan(str(tmp_path))
    assert result.binary_files == 1
    assert result.total_files == 1
    assert result.files[0].relpath == "ok.txt"


def test_excluded_dirs_not_scanned(tmp_path):
    write(tmp_path, "node_modules/pkg/index.js", "y" * 4000)
    write(tmp_path, ".git/config", "z" * 4000)
    write(tmp_path, "__pycache__/mod.py", "w" * 4000)
    write(tmp_path, "src/app.py", "a" * 400)
    result = scan(str(tmp_path))
    paths = [f.relpath for f in result.files]
    assert paths == [os.path.join("src", "app.py")]
    assert result.total_tokens == 100


def test_oversized_file_listed_separately(tmp_path):
    big = "b" * (2 * 1024 * 1024 + 1)
    write(tmp_path, "huge.txt", big)
    write(tmp_path, "small.txt", "tiny")
    result = scan(str(tmp_path))
    assert [rel for rel, _ in result.oversized] == ["huge.txt"]
    assert result.total_files == 1


def test_gitignore_respected(tmp_path):
    write(tmp_path, ".gitignore", "ignored.log\n")
    write(tmp_path, "ignored.log", "q" * 4000)
    write(tmp_path, "kept.txt", "k" * 400)
    result = scan(str(tmp_path))
    paths = [f.relpath for f in result.files]
    assert "ignored.log" not in paths
    assert "kept.txt" in paths


def test_json_output_parses_and_total_matches(tmp_path, capsys):
    write(tmp_path, "a.py", "a" * 800)
    write(tmp_path, os.path.join("sub", "b.py"), "b" * 400)
    rc = main([str(tmp_path), "--json"])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["total_tokens"] == 300  # (800 + 400) / 4
    assert data["total_files"] == 2
    assert data["estimate"] is True
    # JSON total must equal the terminal path's total for the same tree.
    result = scan(str(tmp_path))
    assert to_json(result, 15)["total_tokens"] == data["total_tokens"]


def test_cut_suggestions_flag_lock_and_csv(tmp_path):
    write(tmp_path, "package-lock.json", "l" * 40000)
    write(tmp_path, "data.csv", "c" * 40000)
    write(tmp_path, "main.py", "m" * 400)
    result = scan(str(tmp_path))
    from contextmeter.core import cut_suggestions

    cuts = dict((rel, tok) for rel, tok, _ in cut_suggestions(result.files))
    assert cuts["package-lock.json"] == 10000
    assert cuts["data.csv"] == 10000
    assert "main.py" not in cuts
