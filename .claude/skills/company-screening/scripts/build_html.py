#!/usr/bin/env python3
"""리포트 본문(HTML 조각)에 공통 디자인(assets/report.css)을 입혀 한 파일짜리 report.html을 만든다.

사용: python build_html.py report_body.html --title "나라스페이스테크놀로지 스크리닝" --out report.html
본문 조각은 <div class="sr"> ... </div> 하나로 감싸서 쓴다. 쓸 수 있는 블록은 assets/report_template.html 참고.
"""
import argparse
import html
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FONT = ('<link rel="stylesheet" crossorigin '
        'href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">')


def build(body: str, title: str) -> str:
    css = (ROOT / "assets" / "report.css").read_text(encoding="utf-8")
    return (f'<!DOCTYPE html>\n<html lang="ko"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{html.escape(title)}</title>{FONT}<style>\n{css}\n</style></head>\n'
            f'<body>\n{body}\n</body></html>\n')


def main():
    p = argparse.ArgumentParser()
    p.add_argument("body")
    p.add_argument("--title", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    out = Path(a.out)
    out.write_text(build(Path(a.body).read_text(encoding="utf-8"), a.title), encoding="utf-8")
    print(f"저장: {out}")


if __name__ == "__main__":
    main()
