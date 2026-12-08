# SSHHYY
## company-screening 스킬

회사명을 넣으면 OpenDART(개요·재무·주주·공시)와 KIPRIS(특허)로 공개 데이터를 모으고, 상장 Peer 후보와 경쟁사 특허를 비교해 예비 스크리닝 메모를 만드는 Claude Code 스킬입니다.

- 위치: `.claude/skills/company-screening/`
- 준비: 환경변수 `DART_API_KEY`(필수), `KIPRIS_API_KEY`(특허용, 선택). 자세한 내용은 `references/data_sources.md`
- 최초 1회: `python .claude/skills/company-screening/scripts/screen.py build-universe` (상장사 업종 캐시)
- 사용: Claude Code에서 `/company-screening 회사명` 또는 "○○ 스크리닝해줘"
- 테스트: `cd .claude/skills/company-screening && python -m unittest discover -s tests`
