# 데이터 출처와 설정

## 인증키 발급과 설정
| 키 | 발급처 | 비용 | 쓰는 곳 |
|---|---|---|---|
| `DART_API_KEY` | OpenDART (opendart.fss.or.kr) → 인증키 신청 | 무료, 하루 약 2만 건 | 회사 개요, 재무, 주주, 공시, 상장사 업종 |
| `KIPRIS_API_KEY` | KIPRIS Plus (plus.kipris.or.kr) → 회원가입 후 API 신청 | 무료 개발용 계정 있음 | 특허·실용신안 |

키는 대화에 붙여넣지 말고 환경변수로만 설정한다.
- Windows PowerShell: `setx DART_API_KEY "발급받은키"` (새 터미널부터 적용)
- macOS·Linux: `~/.zshrc` 또는 `~/.bashrc`에 `export DART_API_KEY="발급받은키"`

## 무엇을 어디서 가져오는가
| 항목 | API | 비고 |
|---|---|---|
| 회사 찾기 | DART `corpCode.xml` | 상장·비상장 포함 고유번호 전체. 7일 캐시 |
| 개요 | DART `company.json` | 대표, 설립일, 업종코드(KSIC), 주소, 시장 구분 |
| 공시 목록 | DART `list.json` | 최근 5년. 감사보고서·증권신고서 등 링크 |
| 재무 숫자 | DART `fnlttSinglAcntAll.json` | **사업보고서 제출 회사만** 나온다 |
| 최대주주 | DART `hyslrSttus.json` | 사업보고서 제출 회사만 |
| 공시 원문 | DART `document.xml` | 감사보고서 원문을 텍스트로 저장 (비상장 외감법인 재무 확인용) |
| 업종 중분류 이름 | 스크립트 내장 KSIC 중분류표 | 앞 2자리만. 세부 분류명은 통계분류포털(kssc.kostat.go.kr) |
| 밸류체인 단계별 상장사 | 상장사 업종 캐시 + `industry` 명령 | 업종코드 앞자리로 조회 |
| 상장 Peer | DART `company.json`을 상장사 전체에 1회 호출해 캐시 | KSIC 앞자리 일치로 후보 추림 |
| 특허 | KIPRIS Plus `getWordSearch` | 회사명으로 검색 후 출원인 이름으로 걸러냄 |

## 알려진 한계
- 초기 스타트업은 DART 공시 대상이 아닌 경우가 많다. 이때는 웹 자료(투자 유치 기사, 회사 홈페이지, 정부과제)로 보완한다.
- 비상장 외감법인의 재무 숫자는 API로 나오지 않는다. 감사보고서 원문에서 읽어야 한다.
- 업종코드(KSIC)는 회사가 신고한 대표 업종이라 실제 사업과 다를 수 있다. Peer는 반드시 사업 유사성으로 다시 거른다.
- 특허 출원인 이름이 회사명과 다르게 등록된 경우(영문명, 옛 상호) 누락될 수 있다. 의심되면 다른 이름으로 다시 검색한다.
- KIND(상장예비심사 현황 등)는 공식 API가 없어 이 스킬에서 자동 수집하지 않는다. 필요하면 KIND 사이트를 직접 확인하거나 기사로 확인한다.
- 캐시 위치: `~/.cache/company-screening/` (환경변수 `COMPANY_SCREENING_CACHE`로 변경 가능)
