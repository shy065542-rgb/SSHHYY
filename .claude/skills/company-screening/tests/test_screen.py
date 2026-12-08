"""네트워크 없이 파싱·계산 로직을 확인하는 테스트. 실행: python -m unittest discover -s tests"""
import io
import sys
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import screen  # noqa: E402

CORP_XML = """<?xml version="1.0" encoding="UTF-8"?><result>
<list><corp_code>00000001</corp_code><corp_name>컬리</corp_name><stock_code> </stock_code><modify_date>20260101</modify_date></list>
<list><corp_code>00000002</corp_code><corp_name>컬리넥스트마일</corp_name><stock_code> </stock_code><modify_date>20250101</modify_date></list>
<list><corp_code>00000003</corp_code><corp_name>한국컬리</corp_name><stock_code>123456</stock_code><modify_date>20240101</modify_date></list>
</result>"""

KIPRIS_XML = """<?xml version="1.0" encoding="UTF-8"?><response>
<header><resultCode>00</resultCode><resultMsg>NORMAL SERVICE.</resultMsg></header>
<body><items>
<item><applicationNumber>1020230000001</applicationNumber><inventionTitle>배송 경로 최적화</inventionTitle>
<applicantName>주식회사 컬리</applicantName><applicationDate>20230105</applicationDate><registerStatus>등록</registerStatus>
<ipcNumber>G06Q 10/08|G06Q 50/28</ipcNumber></item>
<item><applicationNumber>1020240000002</applicationNumber><inventionTitle>신선식품 포장</inventionTitle>
<applicantName>(주)컬리</applicantName><applicationDate>20240210</applicationDate><registerStatus>공개</registerStatus>
<ipcNumber>B65D 81/38</ipcNumber></item>
<item><applicationNumber>1020240000003</applicationNumber><inventionTitle>컬리 관련 타사 특허</inventionTitle>
<applicantName>다른회사</applicantName><applicationDate>20240301</applicationDate><registerStatus>등록</registerStatus>
<ipcNumber>A01B 1/00</ipcNumber></item>
</items><totalCount>3</totalCount></body></response>"""


def corp_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("CORPCODE.xml", CORP_XML)
    return buf.getvalue()


class TestNames(unittest.TestCase):
    def test_normalize(self):
        for raw in ["(주)컬리", "주식회사 컬리", "㈜컬리", "컬리 Inc.", "컬리 Co., Ltd."]:
            self.assertEqual(screen.normalize_name(raw), "컬리", raw)

    def test_corp_zip_and_search(self):
        corps = screen.parse_corp_code_zip(corp_zip())
        self.assertEqual(len(corps), 3)
        self.assertEqual(corps[0]["stock_code"], "")
        hits = screen.search_corp("컬리", corps)
        self.assertEqual(hits[0]["corp_code"], "00000001")     # 정확히 일치가 먼저
        self.assertEqual(screen.resolve_corp("(주)컬리", corps)["corp_code"], "00000001")

    def test_ambiguous(self):
        corps = screen.parse_corp_code_zip(corp_zip())
        with self.assertRaises(screen.ScreeningError) as cm:
            screen.resolve_corp("컬리넥", corps + [dict(corps[1], corp_code="00000009", corp_name="컬리넥스")])
        self.assertIn("후보가 여러 개", str(cm.exception))

    def test_corp_zip_error(self):
        with self.assertRaises(screen.ScreeningError) as cm:
            screen.parse_corp_code_zip(b'<result><status>010</status></result>')
        self.assertIn("등록되지 않은 인증키", str(cm.exception))


class TestFinancials(unittest.TestCase):
    ROWS = [
        {"account_id": "ifrs-full_Revenue", "account_nm": "매출액", "thstrm_amount": "200,000,000,000",
         "frmtrm_amount": "150,000,000,000", "bfefrmtrm_amount": "100,000,000,000"},
        {"account_id": "dart_OperatingIncomeLoss", "account_nm": "영업손실", "thstrm_amount": "-12,000,000,000",
         "frmtrm_amount": "-20,000,000,000", "bfefrmtrm_amount": "-25,000,000,000"},
        {"account_id": "-표준계정코드 미사용-", "account_nm": "부채총계", "thstrm_amount": "80,000,000,000"},
        {"account_id": "ifrs-full_Equity", "account_nm": "자본총계", "thstrm_amount": "40,000,000,000"},
        {"account_id": "ifrs-full_IssuedCapital", "account_nm": "자본금", "thstrm_amount": "50,000,000,000"},
        {"account_id": "ifrs-full_CashAndCashEquivalents", "account_nm": "현금및현금성자산", "thstrm_amount": "18,000,000,000"},
    ]

    def test_financials_and_ratios(self):
        def fake(endpoint, **p):
            return {"status": "000", "list": self.ROWS} if p.get("fs_div") == "CFS" else {"status": "013"}
        with mock.patch.object(screen, "dart_json", side_effect=fake):
            fin = screen.financials("00000001")
        y = str(fin["latest_year"])
        self.assertEqual(fin["basis"], "연결")
        self.assertEqual(fin["accounts"]["부채총계"][y], 80_000_000_000)   # 계정명으로 찾기
        r = fin["ratios"][y]
        self.assertEqual(r["매출성장률(%)"], 33.3)
        self.assertEqual(r["영업이익률(%)"], -6.0)
        self.assertEqual(r["부채비율(%)"], 200.0)
        self.assertEqual(r["자본잠식"], "부분잠식")
        self.assertEqual(fin["ratios"]["런웨이(개월, 영업손실 기준 단순추정)"], 18.0)

    def test_no_report(self):
        with mock.patch.object(screen, "dart_json", return_value={"status": "013"}):
            self.assertIsNone(screen.financials("00000001")["source"])


class TestPeers(unittest.TestCase):
    def test_ksic_levels(self):
        uni = [
            {"corp_code": "1", "corp_name": "가", "stock_code": "1", "corp_cls": "K", "induty_code": "47912"},
            {"corp_code": "2", "corp_name": "나", "stock_code": "2", "corp_cls": "Y", "induty_code": "47911"},
            {"corp_code": "3", "corp_name": "다", "stock_code": "3", "corp_cls": "Y", "induty_code": "4711"},
            {"corp_code": "9", "corp_name": "자기", "stock_code": "9", "corp_cls": "Y", "induty_code": "47912"},
        ]
        res = screen.find_peers("47912", uni, exclude="9")
        self.assertEqual([lv["digits"] for lv in res["levels"]], [5, 4, 2])   # 4711은 앞 2자리(47)에서 잡힘
        self.assertEqual(res["levels"][0]["companies"][0]["name"], "가")
        self.assertEqual(res["levels"][2]["companies"][0]["name"], "다")


class TestIndustry(unittest.TestCase):
    def test_division_and_listing(self):
        self.assertEqual(screen.ksic_division("47912"), "소매업(자동차 제외)")
        uni = [{"corp_code": "1", "corp_name": "가", "stock_code": "1", "corp_cls": "K", "induty_code": "26110"},
               {"corp_code": "2", "corp_name": "나", "stock_code": "2", "corp_cls": "Y", "induty_code": "26120"},
               {"corp_code": "3", "corp_name": "다", "stock_code": "3", "corp_cls": "Y", "induty_code": "29292"}]
        res = screen.industry_listing(["261", "2929"], uni)
        self.assertEqual(res[0]["count"], 2)
        self.assertEqual(res[0]["companies"][0]["name"], "가")      # 유가증권·코스닥 안에서 이름순
        self.assertEqual(res[1]["division"], "기타 기계·장비 제조업")


class TestPatents(unittest.TestCase):
    def test_parse_and_filter(self):
        total, items = screen.parse_kipris_xml(KIPRIS_XML.encode())
        self.assertEqual((total, len(items)), (3, 3))
        with mock.patch.dict("os.environ", {"KIPRIS_API_KEY": "abc%2Bdef"}), \
             mock.patch.object(screen, "_http_get", return_value=KIPRIS_XML.encode()) as m:
            res = screen.patents_for("컬리")
        self.assertEqual(m.call_args[0][1]["ServiceKey"], "abc+def")
        self.assertEqual(res["matched"], 2)
        self.assertEqual(res["registered"], 1)
        self.assertEqual(res["recent"][0]["date"], "20240210")
        self.assertIn(("G06Q", 2), res["top_ipc"])

    def test_kipris_error(self):
        bad = b"<response><header><resultCode>30</resultCode><resultMsg>SERVICE KEY IS NOT REGISTERED</resultMsg></header></response>"
        with self.assertRaises(screen.ScreeningError):
            screen.parse_kipris_xml(bad)

    def test_no_key_skips(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertIn("skipped", screen.patents_for("컬리"))


class TestSnapshot(unittest.TestCase):
    def test_markdown(self):
        d = {"query": "컬리", "collected_at": "2026-12-08 10:00", "errors": [],
             "overview": {"corp_name": "컬리", "induty_code": "47912"},
             "financials": {"source": "DART", "basis": "연결", "latest_year": 2025,
                            "accounts": {"매출액": {"2025": 2e11, "2024": 1.5e11, "2023": None}}, "ratios": {}},
             "peers": {"target_induty_code": "47912", "levels": [{"prefix": "47912", "digits": 5, "count": 1,
                       "companies": [{"name": "가", "market": "코스닥"}]}]}}
        md = screen.snapshot_markdown(d)
        self.assertIn("| 매출액 | - | 1,500.0 | 2,000.0 |", md)
        self.assertIn("가(코스닥)", md)


if __name__ == "__main__":
    unittest.main()
