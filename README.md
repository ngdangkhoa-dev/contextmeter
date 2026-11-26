# ContextMeter 📏

**Before you paste your repo into an AI, know what it costs.**

ContextMeter scans a folder and estimates how many tokens it would take to
feed the whole thing to an AI assistant. It names the files that eat your
context window, shows how the total stacks up against common context budgets
(128k / 200k / 1M), and suggests what to leave out — so your prompt budget
goes to the code that matters, not to a 400 KB lock file.

## Quickstart

No dependencies — Python 3.9+ standard library only.

```bash
# run it straight from the repo, no install needed
python -m contextmeter.cli path/to/your/project

# or install the `contextmeter` command
pip install .
contextmeter path/to/your/project
contextmeter                 # defaults to the current directory
contextmeter . --top 25      # show more rows in the top-files table
contextmeter . --json        # full machine-readable report on stdout
```

## Example output

```
ContextMeter — scanning: /home/you/my-project
NOTE: token counts are heuristic ESTIMATES (chars/4, or chars/3.2 for non-ASCII-dense text), not any vendor's real tokenizer.

Text files counted : 132
Binary files skipped: 9
Estimated tokens   : 148,203

TOP 15 hungriest files:
      tokens   share  path
      41,209   27.8%  package-lock.json
      18,540   12.5%  docs/guide.md
       ...

Against common context budgets:
     128,000 tokens: 115.79% used  ██████████████████████████████
     200,000 tokens:  74.10% used  ██████████████████████░░░░░░░░
   1,000,000 tokens:  14.82% used  ████░░░░░░░░░░░░░░░░░░░░░░░░░░

CONSIDER EXCLUDING (41,209 tokens could be saved):
      41,209  package-lock.json — lock file — generated, rarely useful to an AI
```

## How the estimate works

This is a **heuristic estimate, not a real tokenizer**. ContextMeter does not
use OpenAI's, Anthropic's, Google's, or anyone else's tokenizer. The method
is intentionally simple, transparent, and close enough for budgeting:

| Text kind | Estimate |
|---|---|
| Mostly-ASCII text (typical code, English prose) | `tokens ≈ characters / 4` |
| Non-ASCII-dense text (> 2% non-ASCII characters — e.g. Vietnamese and other heavily accented scripts, CJK) | `tokens ≈ characters / 3.2` |

Accented and multi-byte scripts generally tokenize less efficiently than
plain ASCII, so those files get the denser divisor. Expect the estimate to be
in the right ballpark — good enough to decide "this fits" or "this needs
trimming" — but never treat it as an exact count.

Scanning rules:

- Binary files (NUL byte in the header, or not decodable as UTF-8) are
  skipped and counted separately.
- Files larger than **2 MB** are skipped and listed separately as oversized.
- `.git/`, `node_modules/`, `.venv/`, `venv/`, `__pycache__/`, `dist/`, and
  `build/` are always excluded.
- A **basic** `.gitignore` at the root is respected (plain names, directory
  names, and `*` globs; negations and anchored paths are not supported).

The "consider excluding" list flags lock files (`package-lock.json`,
`poetry.lock`, …), minified bundles and source maps (`*.min.js`, `*.map`),
data files (`*.csv`, `*.tsv`), and very large JSON/Markdown/text files — and
tells you how many estimated tokens you'd save by leaving them out.

## Limitations

- The estimate can drift from a real tokenizer's count, especially for
  minified code, base64 blobs, emoji-heavy text, or languages not covered by
  the two-divisor heuristic.
- `.gitignore` support is basic (see above) — nested `.gitignore` files are
  not read.
- Symlinks are followed the way `os.walk` follows them by default (file
  symlinks are read; directory symlinks are not descended into).

## The Boss series

ContextMeter is part of a small family of practical vibe-coding tools by
K-tech:

- **BossEye** 👁️ — a visual acceptance gate: your AI says "done", BossEye
  checks the screenshots before you believe it.
  https://github.com/ngdangkhoa-dev/bosseyes

## Tiếng Việt

ContextMeter đo ước tính một thư mục/repo tốn bao nhiêu token nếu bạn nạp
toàn bộ cho AI: nó chỉ mặt những file ngốn ngữ cảnh nhất, đối chiếu với các
ngân sách phổ biến (128k / 200k / 1M) và gợi ý cắt bỏ lock file, file minify,
file dữ liệu lớn… Số token là **ước tính heuristic** (ký tự ÷ 4, hoặc ÷ 3,2
cho văn bản nhiều dấu như tiếng Việt), không phải tokenizer chính thức của
hãng nào.

## License

MIT © 2026 Nguyen Dang Khoa / K-tech
