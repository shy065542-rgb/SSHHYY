---
name: company-screening
description: 회사명을 주면 OpenDART(개요·재무·주주·공시)와 KIPRIS(특허) 공개 데이터를 모으고, 그 회사가 속한 산업과 밸류체인 위치를 분석하고, 같은 업종의 상장 Peer 후보와 경쟁사 특허를 비교해 신기술금융(VC) 관점의 예비 스크리닝 리포트를 투자요청서 흐름으로 작성한다. "○○ 스크리닝해줘", "○○ 투자 검토", "○○ 분석해줘", "○○ 피어 찾아줘" 같은 요청에 쓴다.
---

# 회사 예비 스크리닝 (신기술금융 관점)

회사명 하나로 공개 데이터를 모아 **예비 검토 메모**를 만든다. 결과물은 투자요청서의 앞 단계, 즉 "IR을 잡을 만한 회사인가"를 판단하는 자료다.

역할 분담:
- `scripts/screen.py`는 **모으고, 정리하고, 계산한다** (DART, KIPRIS).
- Claude는 **찾고, 묻고, 판단한다** (웹 조사, 경쟁사·Peer 선정 논리, 리스크, IR 질문, 예비 의견).

## 준비 확인 (처음 한 번)

1. 환경변수 `DART_API_KEY`가 있는지 확인한다. 없으면 [references/data_sources.md](references/data_sources.md)의 발급 방법을 안내하고 멈춘다. 키 값은 대화에 붙여넣지 말고 환경변수로만 설정하라고 말한다.
2. `KIPRIS_API_KEY`가 없으면 특허 단계는 건너뛰고, 웹 검색(KIPRIS 사이트, 기사)으로 보완한다고 알린다.
3. 상장 Peer 후보를 쓰려면 상장사 업종 캐시가 필요하다. `~/.cache/company-screening/listed_universe.jsonl`이 없으면 다음을 실행한다(최초 1회, 약 10분):
   `python .claude/skills/company-screening/scripts/screen.py build-universe`

## 절차

### 1단계: 회사 특정
```
python .claude/skills/company-screening/scripts/screen.py search "<회사명>"
```
- 후보가 여러 개면 사용자에게 어느 회사인지 묻는다(고유번호 8자리로 지정).
- DART에 없으면 공시 대상이 아닌 초기 스타트업일 수 있다. 웹 조사만으로 진행하고 리포트에 "공시 데이터 없음"을 분명히 적는다.

### 2단계: 웹으로 사업 파악 (경쟁사 후보 찾기)
WebSearch로 다음을 확인한다: 무슨 사업을 하는지, 핵심 기술·제품, 최근 투자 유치(라운드·금액·투자사), 주요 경쟁사 2~4곳, 상장 준비 기사(주관사 선정, 상장예비심사 청구).
- 출처 URL을 모두 기록한다. 기사 내용과 공시 숫자가 다르면 공시를 우선한다.

### 3단계: 데이터 수집
```
python .claude/skills/company-screening/scripts/screen.py all "<회사명 또는 고유번호>" --competitors "경쟁사1,경쟁사2" --out screening
```
- 결과: `screening/<회사>_<날짜>/snapshot.md`(표 정리)와 `data.json`(원자료). snapshot.md를 읽는다.
- 재무가 "사업보고서 API 결과 없음"이면 비상장 외감법인일 가능성이 크다. 공시 목록에서 최신 감사보고서 접수번호를 찾아 원문을 받는다:
  `python .claude/skills/company-screening/scripts/screen.py audit-text <접수번호> --out screening/<회사>_<날짜>`
  받은 텍스트에서 재무상태표·손익계산서 핵심 숫자와 **감사의견**, **계속기업 불확실성** 문구를 직접 찾아 적는다.

### 4단계: 산업 분석 (밸류체인)
[references/industry_framework.md](references/industry_framework.md)를 따른다.
1. 산업을 좁게 정의한다: 대분류 → 세부 산업 → 실제 경쟁 시장. snapshot의 업종코드·중분류와 실제 사업이 다르면 그 점을 적는다.
2. WebSearch로 증권사 산업 리포트, 정부·협회 통계, 같은 업종 상장사 사업보고서의 "사업의 내용"을 찾아 밸류체인을 4~6단계로 나눈다.
3. 각 단계의 상장사를 찾는다. 단계마다 해당할 업종코드(KSIC) 앞자리를 정하고:
   `python .claude/skills/company-screening/scripts/screen.py industry <코드1,코드2,...>`
   결과에서 실제로 그 단계 사업을 하는 회사만 골라 표에 넣는다(이름만 보고 넣지 말고 사업 내용을 확인).
4. 대상 회사 위치를 표시하고, 그 자리가 좋은 자리인지 5가지 질문(이익률, 교섭력, 진입장벽, 대체 위험, 가치 이동)으로 판단한다.
5. 시장 규모는 실제 경쟁 시장 기준으로, 출처와 기준 연도를 달아 적는다.
- 밸류체인 표의 상장사는 Peer 후보(같은 단계)와 전략적 인수 후보(앞뒤 단계)로 다시 쓴다.

### 5단계: 판단과 작성
[references/criteria.md](references/criteria.md)의 체크리스트로 판정하고, [references/report_template.md](references/report_template.md)의 0~11 구조로 쓴다.

- **결과물은 디자인된 HTML이다.** [references/html_report.md](references/html_report.md)를 읽고, [assets/example_report_body.html](assets/example_report_body.html)의 구조를 따라 `screening/<회사>_<날짜>/report_body.html`을 쓴 뒤 감싼다:
  `python .claude/skills/company-screening/scripts/build_html.py screening/<회사>_<날짜>/report_body.html --title "<회사> 스크리닝" --out screening/<회사>_<날짜>/report.html`
  사용자가 마크다운을 원할 때만 report.md도 쓴다.
- **이미 상장한 회사**면 "비상장 투자 대상" 대신 상장사 메자닌(CB·BW·RCPS 사모)이나 구주(블록딜) 관점으로 판정하고, 요약 맨 위 `.sr-alert`에 그 점을 적는다.
- **KIPRIS가 오류**(키 만료, 서비스 미신청)면 DART 정기보고서의 지적재산권 표(document.xml 원문)로 특허 건수를 채우고, 출처와 한계에 적는다.

- **상장 Peer**: 스크립트가 준 업종코드(KSIC) 일치 후보는 출발점일 뿐이다. 사용자가 컬리 IPO 때 쓴 방식처럼 걸러서 2~4개로 좁힌다.
  1. 업종 유사성(업종코드) → 2. 사업 유사성(매출 구성, 고객, 사업 모델) → 3. 재무 유사성(흑자 여부, 규모) → 4. 일반 기준(상장 6개월 경과 등)
  - 선정한 이유와 **제외한 이유**를 모두 적는다. 해외 상장사가 더 적합하면 그 점도 말한다.
- **경쟁사 비교**: 밸류체인에서 같은 단계에 있는 회사끼리 비교한다. 특허 수·등록 비율·주요 IPC, 투자 유치 규모, 매출 규모를 표로 비교한다.
- **IR 사전 질문**: 공시와 웹 자료로 확인할 수 없었던 것을 질문 10개로 만든다. "확인하려는 것"을 질문 옆에 적는다.

## 원칙
- 숫자를 지어내지 않는다. 확인 못 한 항목은 "확인 불가"로 두고 어떻게 확인할지 적는다.
- 모든 숫자에 출처(DART 접수번호 링크, 기사 URL)를 단다. 금액은 억원 단위로 통일한다.
- 공개 데이터만 쓴다. 회사 내부 자료(실제 투자요청서, 투심 자료, IR 비공개 자료)를 넣거나 인용하지 않는다. 사용자가 그런 자료를 주면 구조만 참고하고 내용은 쓰지 않는다고 말한다.
- 판정은 "예비 의견"이다. 투자 권유나 확정 판단처럼 쓰지 않는다.
- 마지막에 사용자에게 한 줄 결론, 판정, report.html 경로를 알려준다.
