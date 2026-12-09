# HTML 리포트 작성법

리포트는 `report_body.html`(본문 조각)로 쓰고 `scripts/build_html.py`로 감싼다. CSS(`assets/report.css`)와 Pretendard 폰트는 스크립트가 넣는다. 본문에는 `<style>`을 쓰지 않고 아래 클래스만 쓴다.

```
python .claude/skills/company-screening/scripts/build_html.py screening/<회사>_<날짜>/report_body.html --title "<회사> 스크리닝" --out screening/<회사>_<날짜>/report.html
```

완성 예시는 [../assets/example_report_body.html](../assets/example_report_body.html)(나라스페이스테크놀로지). 새 리포트는 이 파일의 구조를 그대로 따라 쓰고 내용만 바꾼다.

## 디자인 규칙
- 색은 의미가 있을 때만 쓴다. 빨강 ▲ = 증가, 파랑 ▼ = 감소(`.up`, `.down`, `.arr`). 판정 신호는 `.sig.ok / .warn / .bad`.
- 핵심 숫자 6~8개만 맨 위 남색 띠(`.sr-board`)에 올린다. 나머지는 표로 보낸다.
- 표 숫자 열은 `td.r`(오른쪽 정렬). 대상 회사 행은 `tr.is-me`, 체크리스트 구분 행은 `tr.is-group`.
- 출처는 문장 끝 `<a href="...">↗</a>`로 단다.
- 확인 못 한 값은 `<span class="muted">확인 불가</span>`.

## 섹션별 부품 (report_template.md의 0~11 순서)

| 섹션 | 부품 |
|---|---|
| 머리 | `header` > `.sr-kicker`, `.sr-mast`(`.sr-title` + `<small>`시장·종목코드/"비상장"), `.sr-verdict.is-go/.is-cond/.is-hold`, `.sr-stamps`>`.sr-stamp`, `.sr-intro`, `.sr-board` |
| 바로가기 | `nav.sr-nav` > `a[href="#s0"]` … |
| 0 요약 | (필요 시) `.sr-alert`, `.sr-lede`(한 줄 결론), `.sr-grid2` 안에 `.sr-list.is-plus` / `.sr-list.is-minus`, 체크리스트 `.sr-table` |
| 1~3 개요·주주·재무 | `.sr-table`, 핵심 비율은 `.sr-cards`>`.sr-card.is-ok/.is-warn/.is-bad`(`-l` 라벨, `-v` 값, `-n` 설명) |
| 4 사업·특허 | 특허 건수 카드 3개 + 기술 분야별 표 |
| 5 산업 | `.sr-chain`>`.sr-stage`(`b` 단계명, `span` 설명, `em` 표시; 대상 회사 `.is-me`, 확장 방향 `.is-next`), 단계별 표, 5가지 질문 표, 시장 규모 카드 |
| 6 경쟁 | 비교 표(대상 회사 `tr.is-me`) + `.sr-list.is-dot` 시사점 |
| 7 Peer | `.sr-funnel`>`.sr-step`(`.sr-step-l` 단계, `.sr-step-bar` 남은 회사; 아래로 갈수록 `margin-right` 키움, 마지막은 남색) + 제외 이유 |
| 8 회수 | `.sr-grid2` 문단 + `.sr-cards` |
| 9 리스크 | 표, 구분은 `<span class="tag">` |
| 10 IR 질문 | `ol.sr-qs` > `li`질문`<span>`확인하려는 것`</span>` |
| 11 출처 | `.sr-grid2` 안 `ul.sr-src`, 마지막 `p.sr-foot` |

섹션 머리: `<section id="sN"><div class="sr-block-h"><h2 class="sr-h2"><span class="no">0N</span>제목</h2><span class="sr-sub">부제</span></div> …</section>`
