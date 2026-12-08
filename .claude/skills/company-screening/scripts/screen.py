#!/usr/bin/env python3
"""회사 스크리닝 데이터 수집기 (OpenDART + KIPRIS Plus).

회사명을 넣으면 공개 데이터로 예비 검토에 필요한 자료를 모은다.
판단과 해석은 Claude가 하고, 이 스크립트는 "모으고, 정리하고, 계산하는" 일만 한다.

필요한 환경변수
  DART_API_KEY    OpenDART 인증키 (https://opendart.fss.or.kr 에서 무료 발급)
  KIPRIS_API_KEY  KIPRIS Plus 서비스키 (특허 조회에만 필요, 없으면 특허 단계는 건너뜀)

사용 예
  python screen.py search 컬리
  python screen.py profile 컬리 --out ./screening
  python screen.py peers 컬리
  python screen.py patents 컬리 --competitors "오아시스,쿠팡"
  python screen.py all 컬리 --competitors "오아시스"
  python screen.py industry 2611,2612        # 업종코드별 상장사 (밸류체인 단계별)
  python screen.py build-universe          # 상장사 업종코드 캐시 (최초 1회, 약 10분)
  python screen.py audit-text <접수번호>    # 감사보고서 원문을 텍스트로 저장

외부 패키지 없이 파이썬 표준 라이브러리만 쓴다 (Python 3.9+).
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

DART_BASE = "https://opendart.fss.or.kr/api"
KIPRIS_BASE = "https://plus.kipris.or.kr/kipo-api/kipi/patUtiModInfoSearchSevice"
USER_AGENT = "company-screening/1.0 (python-urllib)"
CACHE_DIR = Path(os.environ.get("COMPANY_SCREENING_CACHE", Path.home() / ".cache" / "company-screening"))

DART_STATUS = {
    "000": "정상",
    "010": "등록되지 않은 인증키",
    "011": "사용할 수 없는 인증키",
    "012": "접근할 수 없는 IP",
    "013": "조회된 데이터가 없음",
    "014": "파일이 존재하지 않음",
    "020": "요청 제한 초과 (하루 약 2만 건)",
    "021": "조회 가능한 회사 개수 초과",
    "100": "필드의 부적절한 값",
    "101": "부적절한 접근",
    "800": "시스템 점검 중",
    "900": "정의되지 않은 오류",
}
CORP_CLS = {"Y": "유가증권시장", "K": "코스닥", "N": "코넥스", "E": "기타(비상장)"}

# 한국표준산업분류(KSIC) 중분류(앞 2자리) 이름. 참고용이며, 세부 분류명은 통계분류포털(kssc.kostat.go.kr)에서 확인.
KSIC_DIVISIONS = {
    "01": "농업", "02": "임업", "03": "어업", "05": "석탄·원유·천연가스 광업", "06": "금속 광업",
    "07": "비금속광물 광업", "08": "광업 지원 서비스업", "10": "식료품 제조업", "11": "음료 제조업",
    "12": "담배 제조업", "13": "섬유제품 제조업", "14": "의복·모피제품 제조업", "15": "가죽·가방·신발 제조업",
    "16": "목재·나무제품 제조업", "17": "펄프·종이제품 제조업", "18": "인쇄·기록매체 복제업",
    "19": "코크스·석유정제품 제조업", "20": "화학물질·화학제품 제조업(의약품 제외)", "21": "의료용 물질·의약품 제조업",
    "22": "고무·플라스틱제품 제조업", "23": "비금속 광물제품 제조업", "24": "1차 금속 제조업",
    "25": "금속가공제품 제조업", "26": "전자부품·컴퓨터·영상·음향·통신장비 제조업",
    "27": "의료·정밀·광학기기 및 시계 제조업", "28": "전기장비 제조업", "29": "기타 기계·장비 제조업",
    "30": "자동차·트레일러 제조업", "31": "기타 운송장비 제조업", "32": "가구 제조업", "33": "기타 제품 제조업",
    "34": "산업용 기계·장비 수리업", "35": "전기·가스·증기 공급업", "36": "수도업", "37": "하수·폐수 처리업",
    "38": "폐기물 처리·원료 재생업", "39": "환경 정화·복원업", "41": "종합 건설업", "42": "전문직별 공사업",
    "45": "자동차·부품 판매업", "46": "도매·상품 중개업", "47": "소매업(자동차 제외)", "49": "육상 운송업",
    "50": "수상 운송업", "51": "항공 운송업", "52": "창고·운송관련 서비스업", "55": "숙박업", "56": "음식점·주점업",
    "58": "출판업(소프트웨어 포함)", "59": "영상·오디오 기록물 제작·배급업", "60": "방송업", "61": "우편·통신업",
    "62": "컴퓨터 프로그래밍·시스템 통합·관리업", "63": "정보서비스업", "64": "금융업", "65": "보험·연금업",
    "66": "금융·보험 관련 서비스업", "68": "부동산업", "70": "연구개발업", "71": "전문 서비스업",
    "72": "건축기술·엔지니어링·과학기술 서비스업", "73": "기타 전문·과학·기술 서비스업",
    "74": "사업시설 관리·조경 서비스업", "75": "사업 지원 서비스업", "76": "임대업(부동산 제외)",
    "84": "공공행정·국방", "85": "교육 서비스업", "86": "보건업", "87": "사회복지 서비스업",
    "90": "창작·예술·여가 서비스업", "91": "스포츠·오락 서비스업", "94": "협회·단체", "95": "개인·소비용품 수리업",
    "96": "기타 개인 서비스업",
}


def ksic_division(code: str) -> str:
    return KSIC_DIVISIONS.get((code or "")[:2], "")

# 재무 핵심 계정: (표시 이름, account_id 후보, 계정명 후보)
KEY_ACCOUNTS = [
    ("매출액", ["ifrs-full_Revenue"], ["매출액", "수익(매출액)", "영업수익", "매출"]),
    ("영업이익", ["dart_OperatingIncomeLoss"], ["영업이익", "영업이익(손실)", "영업손실"]),
    ("당기순이익", ["ifrs-full_ProfitLoss"], ["당기순이익", "당기순이익(손실)", "당기순손실"]),
    ("자산총계", ["ifrs-full_Assets"], ["자산총계"]),
    ("부채총계", ["ifrs-full_Liabilities"], ["부채총계"]),
    ("자본총계", ["ifrs-full_Equity"], ["자본총계"]),
    ("자본금", ["ifrs-full_IssuedCapital"], ["자본금"]),
    ("현금및현금성자산", ["ifrs-full_CashAndCashEquivalents"], ["현금및현금성자산"]),
]
REPORT_KEYWORDS = ["감사보고서", "사업보고서", "반기보고서", "분기보고서", "증권신고서", "투자설명서",
                   "주요사항보고서", "최대주주", "주식등의대량보유", "합병", "유상증자", "전환사채"]


class ScreeningError(Exception):
    """사용자에게 그대로 보여줄 수 있는 오류."""


# --------------------------------------------------------------------------- 공통
def _http_get(url: str, params: dict, timeout: int = 30) -> bytes:
    full = f"{url}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(full, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        body = e.read()[:300].decode("utf-8", "replace")
        raise ScreeningError(f"HTTP {e.code} ({url}): {body}") from e
    except urllib.error.URLError as e:
        raise ScreeningError(f"접속 실패 ({url}): {e.reason}") from e


def normalize_name(name: str) -> str:
    """'(주)컬리', '주식회사 컬리', '컬리 Inc.' -> '컬리'."""
    s = name or ""
    s = re.sub(r"\(주\)|㈜|주식회사|\(유\)|유한회사|\(사\)|사단법인", "", s)
    s = re.sub(r"(?i)\b(co\.?,?\s*ltd\.?|inc\.?|corp\.?|corporation|limited)\b", "", s)
    return re.sub(r"[\s\.,·]", "", s).lower()


def _to_int(v) -> int | None:
    if v is None:
        return None
    s = str(v).replace(",", "").strip()
    if s in ("", "-"):
        return None
    try:
        return int(float(s))
    except ValueError:
        return None


def _eok(v: int | None) -> str:
    """원 -> 억원 문자열."""
    if v is None:
        return "-"
    return f"{v / 1e8:,.1f}"


# --------------------------------------------------------------------------- DART
def dart_key() -> str:
    key = os.environ.get("DART_API_KEY", "").strip()
    if not key:
        raise ScreeningError("DART_API_KEY 환경변수가 없습니다. https://opendart.fss.or.kr 에서 인증키를 발급받아 설정하세요.")
    return key


def dart_json(endpoint: str, **params) -> dict:
    data = _http_get(f"{DART_BASE}/{endpoint}", {"crtfc_key": dart_key(), **params})
    try:
        js = json.loads(data.decode("utf-8"))
    except ValueError as e:
        raise ScreeningError(f"DART 응답을 읽을 수 없습니다 ({endpoint})") from e
    status = js.get("status", "")
    if status not in ("000", "013"):
        raise ScreeningError(f"DART 오류 {status}: {DART_STATUS.get(status, js.get('message', ''))}")
    return js


def load_corp_codes(refresh: bool = False) -> list[dict]:
    """DART 고유번호 전체 목록 (상장·비상장 포함). 7일 캐시."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache = CACHE_DIR / "corp_codes.json"
    if cache.exists() and not refresh and time.time() - cache.stat().st_mtime < 7 * 86400:
        return json.loads(cache.read_text(encoding="utf-8"))
    raw = _http_get(f"{DART_BASE}/corpCode.xml", {"crtfc_key": dart_key()}, timeout=120)
    corps = parse_corp_code_zip(raw)
    cache.write_text(json.dumps(corps, ensure_ascii=False), encoding="utf-8")
    return corps


def parse_corp_code_zip(raw: bytes) -> list[dict]:
    if not raw.startswith(b"PK"):   # 오류일 때는 zip 대신 XML/JSON 메시지가 온다
        txt = raw[:300].decode("utf-8", "replace")
        m = re.search(r"<status>(\d+)</status>", txt) or re.search(r'"status"\s*:\s*"(\d+)"', txt)
        code = m.group(1) if m else "?"
        raise ScreeningError(f"DART 고유번호 목록 오류 {code}: {DART_STATUS.get(code, txt)}")
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        xml_bytes = zf.read(zf.namelist()[0])
    root = ET.fromstring(xml_bytes)
    out = []
    for el in root.iter("list"):
        out.append({
            "corp_code": (el.findtext("corp_code") or "").strip(),
            "corp_name": (el.findtext("corp_name") or "").strip(),
            "stock_code": (el.findtext("stock_code") or "").strip(),
            "modify_date": (el.findtext("modify_date") or "").strip(),
        })
    return out


def search_corp(name: str, corps: list[dict], limit: int = 10) -> list[dict]:
    """정확히 일치 > 앞부분 일치 > 포함 순서. 같은 단계 안에서는 상장사·최근 갱신 우선."""
    q = normalize_name(name)
    if not q:
        return []
    scored = []
    for c in corps:
        n = normalize_name(c["corp_name"])
        if n == q:
            rank = 0
        elif n.startswith(q):
            rank = 1
        elif q in n:
            rank = 2
        else:
            continue
        scored.append((rank, 0 if c["stock_code"] else 1, -int(c["modify_date"] or 0), c))
    scored.sort(key=lambda x: x[:3])
    return [s[3] for s in scored[:limit]]


def resolve_corp(query: str, corps: list[dict]) -> dict:
    """8자리 고유번호면 그대로, 아니면 이름으로 찾는다. 후보가 여럿이면 오류로 목록을 보여준다."""
    if re.fullmatch(r"\d{8}", query):
        for c in corps:
            if c["corp_code"] == query:
                return c
        raise ScreeningError(f"고유번호 {query}를 찾지 못했습니다.")
    hits = search_corp(query, corps)
    if not hits:
        raise ScreeningError(f"'{query}'와 일치하는 회사가 DART에 없습니다. DART 공시 대상이 아닌 회사일 수 있습니다(웹 자료로 보완).")
    exact = [h for h in hits if normalize_name(h["corp_name"]) == normalize_name(query)]
    if len(exact) == 1:
        return exact[0]
    if len(hits) == 1:
        return hits[0]
    lines = [f"  {h['corp_code']}  {h['corp_name']}  {'상장 ' + h['stock_code'] if h['stock_code'] else '비상장'}" for h in hits]
    raise ScreeningError("후보가 여러 개입니다. 고유번호(8자리)로 다시 지정하세요:\n" + "\n".join(lines))


def company_overview(corp_code: str) -> dict:
    js = dart_json("company.json", corp_code=corp_code)
    keep = ["corp_name", "corp_name_eng", "stock_code", "ceo_nm", "corp_cls", "jurir_no", "bizr_no",
            "adres", "hm_url", "ir_url", "induty_code", "est_dt", "acc_mt"]
    out = {k: js.get(k, "") for k in keep}
    out["corp_cls_name"] = CORP_CLS.get(out["corp_cls"], out["corp_cls"])
    out["ksic_division"] = ksic_division(out["induty_code"])
    if out["est_dt"]:
        try:
            est = dt.datetime.strptime(out["est_dt"], "%Y%m%d").date()
            out["years_since_est"] = round((dt.date.today() - est).days / 365.25, 1)
        except ValueError:
            pass
    return out


def filings(corp_code: str, years: int = 5) -> list[dict]:
    end = dt.date.today()
    bgn = end.replace(year=end.year - years)
    items, page = [], 1
    while True:
        js = dart_json("list.json", corp_code=corp_code, bgn_de=bgn.strftime("%Y%m%d"),
                       end_de=end.strftime("%Y%m%d"), page_no=page, page_count=100)
        items += js.get("list", []) or []
        if page >= int(js.get("total_page", 1) or 1) or page >= 10:
            break
        page += 1
    out = []
    for it in items:
        out.append({
            "date": it.get("rcept_dt", ""), "report": (it.get("report_nm") or "").strip(),
            "rcept_no": it.get("rcept_no", ""), "filer": it.get("flr_nm", ""),
            "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={it.get('rcept_no', '')}",
        })
    return out


def pick_account(rows: list[dict], ids: list[str], names: list[str]) -> dict | None:
    for r in rows:
        if r.get("account_id") in ids:
            return r
    for nm in names:
        for r in rows:
            if (r.get("account_nm") or "").replace(" ", "") == nm:
                return r
    return None


def financials(corp_code: str, years: int = 3) -> dict:
    """사업보고서 제출 회사만 API로 숫자가 나온다. 없으면 감사보고서 원문을 봐야 한다."""
    this_year = dt.date.today().year
    for bsns_year in range(this_year - 1, this_year - 4, -1):   # 가장 최근 사업보고서 찾기
        for fs_div in ("CFS", "OFS"):
            js = dart_json("fnlttSinglAcntAll.json", corp_code=corp_code, bsns_year=str(bsns_year),
                           reprt_code="11011", fs_div=fs_div)
            rows = js.get("list") or []
            if not rows:
                continue
            table = {}
            for label, ids, names in KEY_ACCOUNTS:
                r = pick_account(rows, ids, names)
                if r:
                    table[label] = {
                        str(bsns_year): _to_int(r.get("thstrm_amount")),
                        str(bsns_year - 1): _to_int(r.get("frmtrm_amount")),
                        str(bsns_year - 2): _to_int(r.get("bfefrmtrm_amount")),
                    }
            return {"source": "DART 사업보고서 API", "basis": "연결" if fs_div == "CFS" else "별도",
                    "latest_year": bsns_year, "unit": "원", "accounts": table,
                    "ratios": financial_ratios(table, bsns_year)}
    return {"source": None, "note": "사업보고서 재무 API 결과 없음. 비상장 외감법인이면 감사보고서 원문(audit-text)으로 확인하세요."}


def financial_ratios(table: dict, latest: int) -> dict:
    def g(label, y):
        return (table.get(label) or {}).get(str(y))
    out = {}
    for y in (latest, latest - 1, latest - 2):
        rev, op, ni = g("매출액", y), g("영업이익", y), g("당기순이익", y)
        liab, eq, cap = g("부채총계", y), g("자본총계", y), g("자본금", y)
        r = {}
        if rev and op is not None:
            r["영업이익률(%)"] = round(op / rev * 100, 1)
        if eq and liab is not None and eq > 0:
            r["부채비율(%)"] = round(liab / eq * 100, 1)
        if eq is not None and cap:
            r["자본잠식"] = "완전잠식" if eq < 0 else ("부분잠식" if eq < cap else "없음")
        prev = g("매출액", y - 1)
        if rev and prev:
            r["매출성장률(%)"] = round((rev / prev - 1) * 100, 1)
        if r:
            out[str(y)] = r
    cash, op_l = g("현금및현금성자산", latest), g("영업이익", latest)
    if cash is not None and op_l is not None and op_l < 0:
        out["런웨이(개월, 영업손실 기준 단순추정)"] = round(cash / (-op_l) * 12, 1)
    return out


def major_shareholders(corp_code: str) -> list[dict]:
    this_year = dt.date.today().year
    for bsns_year in range(this_year - 1, this_year - 4, -1):
        js = dart_json("hyslrSttus.json", corp_code=corp_code, bsns_year=str(bsns_year), reprt_code="11011")
        rows = js.get("list") or []
        if rows:
            return [{"year": bsns_year, "name": r.get("nm", ""), "relation": r.get("relate", ""),
                     "stock_kind": r.get("stock_knd", ""), "ratio_end(%)": r.get("trmend_posesn_stock_qota_rt", "")}
                    for r in rows]
    return []


def audit_report_text(rcept_no: str, out_dir: Path) -> Path:
    """감사보고서·사업보고서 원문(zip 안의 XML)을 태그를 걷어낸 텍스트로 저장."""
    raw = _http_get(f"{DART_BASE}/document.xml", {"crtfc_key": dart_key(), "rcept_no": rcept_no}, timeout=120)
    if not raw.startswith(b"PK"):
        raise ScreeningError(f"원문을 받을 수 없습니다: {raw[:200].decode('utf-8', 'replace')}")
    texts = []
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        for nm in zf.namelist():
            body = zf.read(nm).decode("utf-8", "replace")
            body = re.sub(r"<(TD|TE|TH)[^>]*>", " | ", body, flags=re.I)
            body = re.sub(r"</?(TR|P|TITLE|BR)[^>]*>", "\n", body, flags=re.I)
            body = re.sub(r"<[^>]+>", "", body)
            body = re.sub(r"&nbsp;|&#160;", " ", body)
            body = re.sub(r"[ \t]+", " ", body)
            texts.append(re.sub(r"\n\s*\n+", "\n", body))
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"document_{rcept_no}.txt"
    path.write_text("\n\n".join(texts), encoding="utf-8")
    return path


# --------------------------------------------------------------------------- 상장 Peer
def universe_path() -> Path:
    return CACHE_DIR / "listed_universe.jsonl"


def build_universe(limit: int | None = None, sleep: float = 0.12) -> int:
    """상장사 전체의 업종코드(KSIC)를 DART 기업개황으로 모아 캐시한다. 중간에 끊겨도 이어서 진행."""
    corps = [c for c in load_corp_codes() if c["stock_code"]]
    path = universe_path()
    done = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                done.add(json.loads(line)["corp_code"])
            except (ValueError, KeyError):
                pass
    todo = [c for c in corps if c["corp_code"] not in done][: limit or None]
    with path.open("a", encoding="utf-8") as f:
        for i, c in enumerate(todo, 1):
            try:
                ov = company_overview(c["corp_code"])
            except ScreeningError as e:
                if "020" in str(e):
                    print("DART 일일 요청 한도 도달. 내일 이어서 실행하면 됩니다.", file=sys.stderr)
                    break
                continue
            f.write(json.dumps({"corp_code": c["corp_code"], "corp_name": ov["corp_name"] or c["corp_name"],
                                "stock_code": c["stock_code"], "corp_cls": ov["corp_cls"],
                                "induty_code": ov["induty_code"], "est_dt": ov["est_dt"]}, ensure_ascii=False) + "\n")
            if i % 200 == 0:
                print(f"  {i}/{len(todo)}", file=sys.stderr)
            time.sleep(sleep)
    return len(done) + len(todo)


def load_universe() -> list[dict]:
    path = universe_path()
    if not path.exists():
        return []
    rows = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
            rows[r["corp_code"]] = r
        except (ValueError, KeyError):
            pass
    return list(rows.values())


def find_peers(induty_code: str, universe: list[dict], exclude: str = "", max_n: int = 30) -> dict:
    """KSIC 업종코드 앞자리 일치 단계: 5자리(세세분류) > 4자리(세분류) > 3자리(소분류)."""
    code = (induty_code or "").strip()
    result = {"target_induty_code": code, "levels": []}
    if not code:
        return result
    seen = set()
    for n in (5, 4, 3, 2):
        if len(code) < n:
            continue
        pre = code[:n]
        hits = [u for u in universe if (u.get("induty_code") or "").startswith(pre)
                and u["corp_code"] != exclude and u["corp_code"] not in seen]
        if hits:
            hits.sort(key=lambda u: (u.get("corp_cls") not in ("Y", "K"), u.get("corp_name", "")))
            for h in hits:
                seen.add(h["corp_code"])
            result["levels"].append({"prefix": pre, "digits": n, "count": len(hits),
                                     "companies": [{"name": h["corp_name"], "stock_code": h["stock_code"],
                                                    "market": CORP_CLS.get(h.get("corp_cls", ""), h.get("corp_cls", "")),
                                                    "induty_code": h.get("induty_code"), "est_dt": h.get("est_dt")}
                                                   for h in hits[:max_n]]})
        if sum(lv["count"] for lv in result["levels"]) >= max_n:
            break
    return result


def industry_listing(prefixes: list[str], universe: list[dict], max_n: int = 40) -> list[dict]:
    """업종코드 앞자리별 상장사 목록. 밸류체인 각 단계(소재·부품·장비·완제품·유통 등)의 상장사를 찾을 때 쓴다."""
    out = []
    for pre in prefixes:
        pre = pre.strip()
        hits = sorted((u for u in universe if (u.get("induty_code") or "").startswith(pre)),
                      key=lambda u: (u.get("corp_cls") not in ("Y", "K"), u.get("corp_name", "")))
        sub = Counter((u.get("induty_code") or "")[:max(len(pre) + 1, 3)] for u in hits)
        out.append({"prefix": pre, "division": ksic_division(pre), "count": len(hits),
                    "sub_codes": sub.most_common(10),
                    "companies": [{"name": h["corp_name"], "stock_code": h["stock_code"],
                                   "market": CORP_CLS.get(h.get("corp_cls", ""), h.get("corp_cls", "")),
                                   "induty_code": h.get("induty_code")} for h in hits[:max_n]]})
    return out


# --------------------------------------------------------------------------- KIPRIS
def kipris_key() -> str | None:
    key = os.environ.get("KIPRIS_API_KEY", "").strip()
    return urllib.parse.unquote(key) if key else None


def parse_kipris_xml(xml_bytes: bytes) -> tuple[int, list[dict]]:
    root = ET.fromstring(xml_bytes)
    code = root.findtext(".//header/resultCode")
    if code and code.strip() not in ("00", "0"):
        raise ScreeningError(f"KIPRIS 오류 {code}: {root.findtext('.//header/resultMsg') or ''}")
    total = _to_int(root.findtext(".//body/totalCount") or root.findtext(".//totalCount")) or 0
    fields = ["applicationNumber", "inventionTitle", "applicantName", "applicationDate", "registerStatus",
              "registerNumber", "registerDate", "openDate", "ipcNumber", "astrtCont"]
    items = [{f: (it.findtext(f) or "").strip() for f in fields} for it in root.iter("item")]
    return total, [i for i in items if i["applicationNumber"]]


def patents_for(applicant: str, pages: int = 3, rows: int = 100) -> dict:
    """회사명으로 키워드 검색 후, 출원인 이름이 회사명과 맞는 건만 남긴다."""
    key = kipris_key()
    if not key:
        return {"skipped": "KIPRIS_API_KEY 없음 (특허 단계 건너뜀)"}
    target = normalize_name(applicant)
    found, total_hits = [], 0
    for page in range(1, pages + 1):
        raw = _http_get(f"{KIPRIS_BASE}/getWordSearch", {"word": applicant, "patent": "true", "utility": "true",
                                                         "pageNo": page, "numOfRows": rows, "ServiceKey": key})
        total_hits, items = parse_kipris_xml(raw)
        found += [i for i in items if target and target in normalize_name(i["applicantName"])]
        if page * rows >= total_hits:
            break
    return summarize_patents(applicant, found, total_hits)


def summarize_patents(applicant: str, items: list[dict], keyword_hits: int) -> dict:
    status = Counter(i["registerStatus"] or "미상" for i in items)
    ipc = Counter()
    for i in items:
        for part in re.split(r"[|,;]", i["ipcNumber"]):
            part = part.strip()
            if len(part) >= 4:
                ipc[part[:4]] += 1
    recent = sorted(items, key=lambda i: i["applicationDate"], reverse=True)[:10]
    return {"applicant": applicant, "keyword_hits": keyword_hits, "matched": len(items),
            "registered": status.get("등록", 0), "status": dict(status), "top_ipc": ipc.most_common(5),
            "recent": [{"date": i["applicationDate"], "title": i["inventionTitle"], "status": i["registerStatus"],
                        "ipc": i["ipcNumber"], "app_no": i["applicationNumber"]} for i in recent]}


# --------------------------------------------------------------------------- 출력
def snapshot_markdown(d: dict) -> str:
    ov = d.get("overview", {})
    L = [f"# {ov.get('corp_name', d.get('query'))} 스크리닝 데이터", "",
         f"- 수집일: {d['collected_at']} / 출처: OpenDART, KIPRIS Plus (공개 데이터)", ""]
    if ov:
        L += ["## 1. 회사 개요", "| 항목 | 내용 |", "|---|---|"]
        for k, label in [("corp_name", "회사명"), ("ceo_nm", "대표"), ("est_dt", "설립일"), ("years_since_est", "업력(년)"),
                         ("corp_cls_name", "시장"), ("stock_code", "종목코드"), ("induty_code", "업종코드(KSIC)"), ("ksic_division", "업종 중분류"),
                         ("adres", "주소"), ("hm_url", "홈페이지"), ("acc_mt", "결산월")]:
            L.append(f"| {label} | {ov.get(k, '') or '-'} |")
        L.append("")
    fin = d.get("financials") or {}
    if fin.get("accounts"):
        y = fin["latest_year"]
        yrs = [str(y - 2), str(y - 1), str(y)]
        L += [f"## 2. 재무 ({fin['basis']}, 단위: 억원, {fin['source']})", "| 계정 | " + " | ".join(yrs) + " |",
              "|---|" + "---|" * len(yrs)]
        for label, vals in fin["accounts"].items():
            L.append(f"| {label} | " + " | ".join(_eok(vals.get(x)) for x in yrs) + " |")
        L += ["", "**비율**", "```", json.dumps(fin.get("ratios", {}), ensure_ascii=False, indent=1), "```", ""]
    elif fin:
        L += ["## 2. 재무", f"- {fin.get('note', '')}", ""]
    if d.get("shareholders"):
        L += ["## 3. 최대주주 및 특수관계인", "| 이름 | 관계 | 지분율(%) |", "|---|---|---|"]
        L += [f"| {s['name']} | {s['relation']} | {s['ratio_end(%)']} |" for s in d["shareholders"]]
        L.append("")
    if d.get("filings"):
        key_f = [f for f in d["filings"] if any(k in f["report"] for k in REPORT_KEYWORDS)][:20]
        L += ["## 4. 주요 공시 (최근 5년)", "| 날짜 | 공시 | 링크 |", "|---|---|---|"]
        L += [f"| {f['date']} | {f['report']} | {f['url']} |" for f in key_f]
        L.append("")
    pat = d.get("patents") or {}
    if pat.get("matched") is not None:
        L += ["## 5. 특허·실용신안 (KIPRIS)", f"- 출원인 일치 {pat['matched']}건 (등록 {pat['registered']}건), 상태별 {pat['status']}",
              f"- 주요 IPC: {pat['top_ipc']}", "", "| 출원일 | 발명의 명칭 | 상태 | IPC |", "|---|---|---|---|"]
        L += [f"| {r['date']} | {r['title']} | {r['status']} | {r['ipc']} |" for r in pat["recent"]]
        L.append("")
    elif pat.get("skipped"):
        L += ["## 5. 특허", f"- {pat['skipped']}", ""]
    comp = d.get("competitor_patents") or []
    if comp:
        L += ["## 6. 경쟁사 특허 비교", "| 회사 | 출원인 일치 | 등록 | 주요 IPC |", "|---|---|---|---|"]
        for c in comp:
            if "matched" in c:
                L.append(f"| {c['applicant']} | {c['matched']} | {c['registered']} | {c['top_ipc'][:3]} |")
        L.append("")
    peers = d.get("peers") or {}
    if peers.get("levels"):
        L += [f"## 7. 상장 Peer 후보 (업종코드 {peers['target_induty_code']} 기준)"]
        for lv in peers["levels"]:
            L.append(f"- 앞 {lv['digits']}자리({lv['prefix']}) 일치 {lv['count']}개: " +
                     ", ".join(f"{c['name']}({c['market']})" for c in lv["companies"][:15]))
        L.append("")
    elif peers.get("note"):
        L += ["## 7. 상장 Peer 후보", f"- {peers['note']}", ""]
    if d.get("errors"):
        L += ["## 수집 중 오류", *[f"- {e}" for e in d["errors"]], ""]
    return "\n".join(L)


def run_all(query: str, out_root: Path, competitors: list[str], skip_patents: bool = False) -> Path:
    d = {"query": query, "collected_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "errors": []}
    corp = resolve_corp(query, load_corp_codes())
    d["corp"] = corp
    steps = [("overview", lambda: company_overview(corp["corp_code"])),
             ("financials", lambda: financials(corp["corp_code"])),
             ("shareholders", lambda: major_shareholders(corp["corp_code"])),
             ("filings", lambda: filings(corp["corp_code"]))]
    for name, fn in steps:
        try:
            d[name] = fn()
        except ScreeningError as e:
            d["errors"].append(f"{name}: {e}")
    universe = load_universe()
    if universe:
        d["peers"] = find_peers((d.get("overview") or {}).get("induty_code", ""), universe, exclude=corp["corp_code"])
    else:
        d["peers"] = {"note": "상장사 업종 캐시가 없습니다. `python screen.py build-universe`를 한 번 실행하세요."}
    if not skip_patents:
        name_for_patent = (d.get("overview") or {}).get("corp_name") or corp["corp_name"]
        try:
            d["patents"] = patents_for(name_for_patent)
            d["competitor_patents"] = [patents_for(c) for c in competitors]
        except ScreeningError as e:
            d["errors"].append(f"patents: {e}")
    out_dir = out_root / f"{normalize_name(corp['corp_name']) or 'company'}_{dt.date.today():%Y%m%d}"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "data.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "snapshot.md").write_text(snapshot_markdown(d), encoding="utf-8")
    return out_dir


# --------------------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="회사 스크리닝 데이터 수집 (OpenDART + KIPRIS)")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="회사명으로 DART 고유번호 찾기")
    s.add_argument("name")
    s = sub.add_parser("profile", help="개요·재무·주주·공시")
    s.add_argument("query"); s.add_argument("--out", default="screening")
    s = sub.add_parser("industry", help="업종코드 앞자리별 상장사 목록 (밸류체인 단계별 상장사 찾기)")
    s.add_argument("prefixes", help="쉼표로 구분, 예: 2611,2612,2929"); s.add_argument("--max", type=int, default=40)
    s = sub.add_parser("peers", help="같은 업종코드의 상장사 후보")
    s.add_argument("query"); s.add_argument("--max", type=int, default=30)
    s = sub.add_parser("patents", help="특허 요약 (+경쟁사 비교)")
    s.add_argument("name"); s.add_argument("--competitors", default="")
    s = sub.add_parser("all", help="전체 수집 후 snapshot.md 작성")
    s.add_argument("query"); s.add_argument("--out", default="screening")
    s.add_argument("--competitors", default=""); s.add_argument("--skip-patents", action="store_true")
    s = sub.add_parser("build-universe", help="상장사 업종코드 캐시 만들기 (최초 1회)")
    s.add_argument("--limit", type=int)
    s = sub.add_parser("audit-text", help="공시 원문(감사보고서 등)을 텍스트로 저장")
    s.add_argument("rcept_no"); s.add_argument("--out", default="screening")
    a = p.parse_args(argv)
    comps = [c.strip() for c in getattr(a, "competitors", "").split(",") if c.strip()]
    try:
        if a.cmd == "search":
            for h in search_corp(a.name, load_corp_codes()):
                print(f"{h['corp_code']}\t{h['corp_name']}\t{h['stock_code'] or '비상장'}\t갱신 {h['modify_date']}")
        elif a.cmd == "profile":
            corp = resolve_corp(a.query, load_corp_codes())
            out = {"overview": company_overview(corp["corp_code"]), "financials": financials(corp["corp_code"]),
                   "shareholders": major_shareholders(corp["corp_code"]), "filings": filings(corp["corp_code"])[:30]}
            print(json.dumps(out, ensure_ascii=False, indent=1))
        elif a.cmd == "industry":
            uni = load_universe()
            if not uni:
                raise ScreeningError("상장사 업종 캐시가 없습니다. 먼저 `python screen.py build-universe`를 실행하세요.")
            print(json.dumps(industry_listing(a.prefixes.split(","), uni, a.max), ensure_ascii=False, indent=1))
        elif a.cmd == "peers":
            corp = resolve_corp(a.query, load_corp_codes())
            ov = company_overview(corp["corp_code"])
            uni = load_universe()
            if not uni:
                raise ScreeningError("상장사 업종 캐시가 없습니다. 먼저 `python screen.py build-universe`를 실행하세요.")
            print(json.dumps(find_peers(ov["induty_code"], uni, exclude=corp["corp_code"], max_n=a.max), ensure_ascii=False, indent=1))
        elif a.cmd == "patents":
            res = {"target": patents_for(a.name), "competitors": [patents_for(c) for c in comps]}
            print(json.dumps(res, ensure_ascii=False, indent=1))
        elif a.cmd == "all":
            out_dir = run_all(a.query, Path(a.out), comps, a.skip_patents)
            print(f"저장 완료: {out_dir / 'snapshot.md'}\n데이터: {out_dir / 'data.json'}")
        elif a.cmd == "build-universe":
            n = build_universe(limit=a.limit)
            print(f"상장사 업종 캐시: {n}개 ({universe_path()})")
        elif a.cmd == "audit-text":
            print(f"원문 텍스트 저장: {audit_report_text(a.rcept_no, Path(a.out))}")
    except ScreeningError as e:
        print(f"[오류] {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
