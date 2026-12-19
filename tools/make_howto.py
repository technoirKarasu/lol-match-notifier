"""README.md から、友だち用 zip に入れる share/HOW-TO-USE.txt を作る（python tools/make_howto.py）。"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOWNLOAD_LINES = ("**ダウンロード:**", "| 入れる場所", "|---", "| PC", "| スマホ", "| まとめて")


def convert(readme: str) -> str:
    lines: list[str] = []
    for line in readme.splitlines():
        if line.startswith(DOWNLOAD_LINES):
            if line.startswith("**ダウンロード:**"):
                lines += [
                    "このフォルダに入っているもの:",
                    "- LoLMatchNotifier.exe（PC のアプリ）",
                    "- lol-match-notifier.apk（スマホのアプリ）",
                    "- HOW-TO-USE.txt（この説明）",
                ]
            continue
        if line.startswith("# "):
            lines += ["LoL Match Notifier の使い方", "=========================="]
        elif line.startswith("## "):
            lines += [line[3:], "----------------"]
        elif line.startswith("### "):
            lines.append(f"[{line[4:]}]")
        elif line.startswith("**") and line.endswith("**"):
            lines.append(f"■ {line.strip('*')}")
        else:
            lines.append(line.replace("**", "").replace("`", ""))
    return "\n".join(lines).rstrip() + "\n"


if __name__ == "__main__":
    text = convert((ROOT / "README.md").read_text(encoding="utf-8"))
    (ROOT / "share" / "HOW-TO-USE.txt").write_text(text, encoding="utf-8-sig")
