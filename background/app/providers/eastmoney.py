from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from functools import lru_cache
from html import unescape
from typing import Any
from zoneinfo import ZoneInfo

import httpx


class MarketDataError(RuntimeError):
    pass


@dataclass
class FundCatalogItem:
    fund_code: str
    fund_name: str
    fund_type: str
    pinyin: str


@dataclass
class FundNavItem:
    nav_date: date
    unit_nav: float
    accumulated_nav: float
    daily_return: float


@dataclass
class FundSnapshot:
    fund_code: str
    fund_name: str
    fund_type: str
    manager_name: str
    navs: list[FundNavItem]
    source: str = "eastmoney"


@dataclass
class FundProfileSnapshot:
    fund_code: str
    fund_name: str
    fund_type: str
    fund_company: str
    manager_name: str
    establish_date: date | None
    management_fee: float
    custodian_fee: float
    total_asset: float | None
    scale_date: date | None
    benchmark: str
    index_code: str
    index_name: str


@dataclass
class FundAnnouncementItem:
    fund_code: str
    title: str
    category: str
    publish_date: date | None
    detail_url: str
    pdf_url: str
    announcement_id: str
    source: str = "eastmoney_fund_announcement"


@dataclass
class FundAnnouncementContent:
    fund_code: str
    announcement_id: str
    title: str
    content: str
    publish_date: date | None
    pdf_url: str
    source_url: str
    category: str = ""
    source: str = "eastmoney_fund_notice_content"


@dataclass
class FundStockHoldingItem:
    fund_code: str
    stock_code: str
    stock_name: str
    secid: str
    weight_pct: float
    report_date: date | None
    source: str = "eastmoney_fund_stock_holding"


@dataclass
class SecurityQuote:
    secid: str
    code: str
    name: str
    price: float
    previous_close: float
    change_rate: float
    change_pct: float
    quote_time: str | None
    quote_date: date | None
    source: str = "eastmoney_quote"


class EastMoneyProvider:
    catalog_url = "https://fund.eastmoney.com/js/fundcode_search.js"
    history_url = "https://fund.eastmoney.com/pingzhongdata/{fund_code}.js"
    quote_url = "https://push2.eastmoney.com/api/qt/stock/get"
    quote_list_url = "https://push2.eastmoney.com/api/qt/ulist.np/get"
    sina_quote_url = "https://hq.sinajs.cn/list={symbol}"
    fund_profile_url = (
        "https://fundmobapi.eastmoney.com/FundMNewApi/FundMNDetailInformation"
    )
    fund_announcement_list_url = "https://api.fund.eastmoney.com/f10/JJGG"
    fund_announcement_content_url = "https://np-cnotice-fund.eastmoney.com/api/content/ann"
    fund_archives_url = "https://fundf10.eastmoney.com/FundArchivesDatas.aspx"
    sina_history_url = (
        "https://quotes.sina.cn/cn/api/jsonp_v2.php/"
        "var%20_fund_benchmark=/CN_MarketDataService.getKLineData"
    )

    def __init__(self, timeout_seconds: float = 15.0):
        self.timeout_seconds = timeout_seconds
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
            ),
            "Accept": "*/*",
        }

    def _get_text(self, url: str, referer: str) -> str:
        last_error = None
        for attempt in range(3):
            try:
                with httpx.Client(
                    timeout=self.timeout_seconds,
                    follow_redirects=True,
                    headers={**self.headers, "Referer": referer},
                ) as client:
                    response = client.get(url)
                    response.raise_for_status()
                    return response.text.lstrip("\ufeff")
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt < 2:
                    time.sleep(0.25 * (attempt + 1))
        raise MarketDataError(f"真实基金数据源请求失败：{last_error}") from last_error

    def _get_json(
        self,
        url: str,
        params: dict[str, Any],
        referer: str,
        extra_headers: dict[str, str] | None = None,
    ) -> dict:
        last_error = None
        for attempt in range(3):
            try:
                with httpx.Client(
                    timeout=self.timeout_seconds,
                    follow_redirects=True,
                    headers={
                        **self.headers,
                        "Referer": referer,
                        **(extra_headers or {}),
                    },
                ) as client:
                    response = client.get(url, params=params)
                    response.raise_for_status()
                    return response.json()
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
                if attempt < 2:
                    time.sleep(0.25 * (attempt + 1))
        raise MarketDataError(f"真实行情数据源请求失败：{last_error}") from last_error

    @staticmethod
    def _strip_tags(value: str) -> str:
        return re.sub(r"<[^>]+>", "", value).strip()

    @staticmethod
    def _parse_float(value: str | None) -> float | None:
        if not value:
            return None
        cleaned = (
            value.replace(",", "")
            .replace("%", "")
            .replace("％", "")
            .replace("--", "")
            .strip()
        )
        if not cleaned:
            return None
        try:
            return float(cleaned)
        except ValueError:
            return None

    @staticmethod
    def _parse_announcement_id(value: str) -> str:
        match = re.search(r"(AN\d+)", value)
        return match.group(1) if match else ""

    @staticmethod
    def _parse_date(value: str) -> date | None:
        try:
            return date.fromisoformat(value[:10])
        except (TypeError, ValueError):
            return None

    @classmethod
    def parse_fund_announcements(cls, fund_code: str, text: str) -> tuple[list[FundAnnouncementItem], int]:
        content_match = re.search(r'content:"(?P<content>.*?)",records:(?P<records>\d+)', text, re.S)
        if not content_match:
            raise MarketDataError("基金公告列表响应格式异常")
        content = unescape(content_match.group("content").replace(r"\/", "/"))
        records = int(content_match.group("records"))
        row_pattern = re.compile(
            r"<tr>\s*"
            r"<td[^>]*>\s*<a[^>]*href='(?P<detail>[^']+)'[^>]*>(?P<title_html>.*?)</td>\s*"
            r"<td>(?P<category>.*?)</td>\s*"
            r"<td>(?P<date>.*?)</td>\s*"
            r"</tr>",
            re.S,
        )
        items = []
        for match in row_pattern.finditer(content):
            title_html = match.group("title_html")
            pdf_match = re.search(r"<a[^>]*class='pdf'[^>]*href='([^']+)'", title_html, re.S)
            detail_url = unescape(match.group("detail"))
            pdf_url = unescape(pdf_match.group(1)) if pdf_match else ""
            announcement_id = cls._parse_announcement_id(detail_url or pdf_url)
            if not announcement_id:
                continue
            items.append(
                FundAnnouncementItem(
                    fund_code=fund_code,
                    title=cls._strip_tags(title_html),
                    category=cls._strip_tags(match.group("category")),
                    publish_date=cls._parse_date(cls._strip_tags(match.group("date"))),
                    detail_url=detail_url,
                    pdf_url=pdf_url,
                    announcement_id=announcement_id,
                )
            )
        return items, records

    @staticmethod
    def _announcement_category(value: str) -> str:
        return {
            "1": "发行运作",
            "2": "分红公告",
            "3": "定期报告",
            "4": "人事调整",
            "5": "基金销售",
            "6": "其他公告",
        }.get(value, value or "其他公告")

    @classmethod
    def parse_fund_announcements_json(
        cls,
        fund_code: str,
        payload: dict[str, Any],
    ) -> tuple[list[FundAnnouncementItem], int]:
        err_code = payload.get("ErrCode")
        if err_code is None or int(err_code) != 0:
            raise MarketDataError(f"基金公告列表响应异常：{payload.get('ErrMsg') or payload.get('ErrCode')}")

        rows = payload.get("Data") or []
        if not isinstance(rows, list):
            raise MarketDataError("基金公告列表响应格式异常")

        items = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            announcement_id = str(row.get("ID") or "")
            if not announcement_id:
                continue

            row_fund_code = str(row.get("FUNDCODE") or fund_code)
            category = cls._announcement_category(str(row.get("NEWCATEGORY") or ""))
            detail_url = f"http://fund.eastmoney.com/gonggao/{row_fund_code},{announcement_id}.html"
            pdf_url = ""
            if str(row.get("ATTACHTYPE") or "") == "0":
                pdf_url = f"https://pdf.dfcfw.com/pdf/H2_{announcement_id}_1.pdf"

            items.append(
                FundAnnouncementItem(
                    fund_code=row_fund_code,
                    title=str(row.get("TITLE") or "").strip(),
                    category=category,
                    publish_date=cls._parse_date(
                        str(row.get("PUBLISHDATEDesc") or row.get("PUBLISHDATE") or "")
                    ),
                    detail_url=detail_url,
                    pdf_url=pdf_url,
                    announcement_id=announcement_id,
                )
            )

        try:
            records = int(payload.get("TotalCount") or len(items))
        except (TypeError, ValueError):
            records = len(items)
        return items, records

    @classmethod
    def _stock_secid(cls, stock_code: str) -> str:
        if stock_code.startswith(("6", "5", "9")) and len(stock_code) == 6:
            return f"1.{stock_code}"
        if stock_code.startswith(("0", "3")) and len(stock_code) == 6:
            return f"0.{stock_code}"
        if len(stock_code) == 5:
            return f"116.{stock_code}"
        return stock_code

    @staticmethod
    def _extract_archives_content(text: str) -> str:
        match = re.search(r'content\s*:\s*"(?P<content>.*?)"\s*,\s*arryear', text, re.S)
        if not match:
            match = re.search(r'"content"\s*:\s*"(?P<content>.*?)"\s*,\s*"arryear"', text, re.S)
        if not match:
            raise MarketDataError("基金持仓响应格式异常")
        content = match.group("content")
        content = content.replace(r"\/", "/").replace(r"\"", '"').replace(r"\r", "").replace(r"\n", "")
        if r"\u" in content:
            try:
                content = content.encode("utf-8").decode("unicode_escape")
            except UnicodeDecodeError:
                pass
        return unescape(content)

    @classmethod
    def parse_fund_stock_holdings(cls, fund_code: str, text: str) -> list[FundStockHoldingItem]:
        content = cls._extract_archives_content(text)
        report_date = None
        date_match = re.search(r"(20\d{2}-\d{2}-\d{2})", content)
        if date_match:
            report_date = cls._parse_date(date_match.group(1))

        items: list[FundStockHoldingItem] = []
        for row in re.findall(r"<tr[^>]*>.*?</tr>", content, flags=re.S | re.I):
            cells = [
                cls._strip_tags(unescape(cell)).replace("\xa0", " ").strip()
                for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S | re.I)
            ]
            if len(cells) < 4:
                continue
            code_match = re.search(r"(?<!\d)(\d{5,6})(?!\d)", row)
            if not code_match:
                continue
            stock_code = code_match.group(1)
            weight = None
            for cell in cells:
                if "%" not in cell and "％" not in cell:
                    continue
                parsed = cls._parse_float(cell)
                if parsed is not None:
                    weight = parsed
                    break
            if weight is None or weight <= 0:
                continue
            code_index = next((index for index, cell in enumerate(cells) if stock_code in cell), 1)
            stock_name = cells[code_index + 1] if code_index + 1 < len(cells) else stock_code
            if stock_name == stock_code and code_index > 0:
                stock_name = cells[code_index - 1]
            items.append(
                FundStockHoldingItem(
                    fund_code=fund_code,
                    stock_code=stock_code,
                    stock_name=stock_name,
                    secid=cls._stock_secid(stock_code),
                    weight_pct=weight,
                    report_date=report_date,
                )
            )
        if not items:
            raise MarketDataError(f"未解析到基金 {fund_code} 的重仓股权重")
        return items

    @staticmethod
    def _extract_json_variable(text: str, variable: str) -> Any:
        match = re.search(rf"var\s+{re.escape(variable)}\s*=\s*(.*?);", text, re.S)
        if not match:
            raise MarketDataError(f"数据源响应缺少字段 {variable}")
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError as exc:
            raise MarketDataError(f"数据源字段 {variable} 解析失败") from exc

    @staticmethod
    def _extract_string_variable(text: str, variable: str) -> str:
        match = re.search(
            rf'var\s+{re.escape(variable)}\s*=\s*"([^"]*)";',
            text,
            re.S,
        )
        return match.group(1) if match else ""

    @staticmethod
    def timestamp_ms_to_market_date(timestamp_ms: int) -> date:
        return datetime.fromtimestamp(
            timestamp_ms / 1000,
            tz=ZoneInfo("Asia/Shanghai"),
        ).date()

    @staticmethod
    def parse_catalog(text: str) -> list[FundCatalogItem]:
        match = re.search(r"var\s+r\s*=\s*(\[.*\])\s*;?\s*$", text.strip(), re.S)
        if not match:
            raise MarketDataError("基金目录响应格式异常")
        try:
            rows = json.loads(match.group(1))
        except json.JSONDecodeError as exc:
            raise MarketDataError("基金目录解析失败") from exc
        return [
            FundCatalogItem(
                fund_code=str(row[0]),
                fund_name=str(row[2]),
                fund_type=str(row[3]),
                pinyin=str(row[4]),
            )
            for row in rows
            if len(row) >= 5
        ]

    @lru_cache(maxsize=1)
    def fetch_catalog(self) -> list[FundCatalogItem]:
        text = self._get_text(self.catalog_url, "https://fund.eastmoney.com/")
        return self.parse_catalog(text)

    def search_catalog(self, keyword: str, limit: int = 20) -> list[FundCatalogItem]:
        normalized = keyword.strip().lower()
        if not normalized:
            return []
        results = []
        for item in self.fetch_catalog():
            haystacks = (
                item.fund_code.lower(),
                item.fund_name.lower(),
                item.pinyin.lower(),
            )
            if any(normalized in value for value in haystacks):
                results.append(item)
                if len(results) >= limit:
                    break
        return results

    def fetch_fund_snapshot(self, fund_code: str) -> FundSnapshot:
        text = self._get_text(
            self.history_url.format(fund_code=fund_code),
            f"https://fund.eastmoney.com/{fund_code}.html",
        )
        actual_code = self._extract_string_variable(text, "fS_code")
        fund_name = self._extract_string_variable(text, "fS_name")
        if actual_code != fund_code or not fund_name:
            raise MarketDataError(f"未找到基金 {fund_code} 的真实净值数据")

        net_worth = self._extract_json_variable(text, "Data_netWorthTrend")
        accumulated = self._extract_json_variable(text, "Data_ACWorthTrend")
        accumulated_map = {
            int(item[0]): float(item[1])
            for item in accumulated
            if isinstance(item, list) and len(item) >= 2 and item[1] is not None
        }

        navs = []
        for item in net_worth:
            timestamp_ms = int(item["x"])
            unit_nav = float(item["y"])
            navs.append(
                FundNavItem(
                    nav_date=self.timestamp_ms_to_market_date(timestamp_ms),
                    unit_nav=unit_nav,
                    accumulated_nav=accumulated_map.get(timestamp_ms, unit_nav),
                    daily_return=float(item.get("equityReturn") or 0) / 100,
                )
            )

        manager_data = self._extract_json_variable(text, "Data_currentFundManager")
        manager_name = "、".join(
            item.get("name", "")
            for item in manager_data
            if item.get("name")
        )
        catalog_match = next(
            (item for item in self.fetch_catalog() if item.fund_code == fund_code),
            None,
        )
        return FundSnapshot(
            fund_code=fund_code,
            fund_name=fund_name,
            fund_type=catalog_match.fund_type if catalog_match else "未知类型",
            manager_name=manager_name,
            navs=navs,
        )

    @staticmethod
    def _parse_optional_date(value: str | None) -> date | None:
        if not value or value == "--":
            return None
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None

    @staticmethod
    def _parse_rate(value: str | None) -> float:
        if not value or value == "--":
            return 0
        try:
            return float(value.replace("%", ""))
        except ValueError:
            return 0

    def fetch_fund_profile(self, fund_code: str) -> FundProfileSnapshot:
        payload = self._get_json(
            self.fund_profile_url,
            {
                "FCODE": fund_code,
                "deviceid": "Wap",
                "plat": "Wap",
                "product": "EFund",
                "version": "2.0.0",
            },
            "https://fund.eastmoney.com/",
            {"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
        )
        data = payload.get("Datas")
        if not data or str(data.get("FCODE")) != fund_code:
            raise MarketDataError(f"未找到基金 {fund_code} 的规模和基准信息")
        total_asset = None
        try:
            total_asset = float(data.get("ENDNAV")) if data.get("ENDNAV") else None
        except (TypeError, ValueError):
            total_asset = None
        index_code = str(data.get("INDEXCODE") or "")
        index_name = str(data.get("INDEXNAME") or "")
        if index_code == "--":
            index_code = ""
        if index_name == "--":
            index_name = ""
        return FundProfileSnapshot(
            fund_code=fund_code,
            fund_name=str(data.get("SHORTNAME") or fund_code),
            fund_type=str(data.get("FTYPE") or "未知类型"),
            fund_company=str(data.get("JJGS") or ""),
            manager_name=str(data.get("JJJL") or "").replace(",", "、"),
            establish_date=self._parse_optional_date(data.get("ESTABDATE")),
            management_fee=self._parse_rate(data.get("MGREXP")),
            custodian_fee=self._parse_rate(data.get("TRUSTEXP")),
            total_asset=total_asset,
            scale_date=self._parse_optional_date(data.get("FEGMRQ")),
            benchmark=str(data.get("BENCH") or ""),
            index_code=index_code,
            index_name=index_name,
        )

    def fetch_fund_announcements(
        self,
        fund_code: str,
        *,
        page: int = 1,
        per_page: int = 20,
        announcement_type: int = 0,
    ) -> tuple[list[FundAnnouncementItem], int]:
        payload = self._get_json(
            self.fund_announcement_list_url,
            {
                "fundcode": fund_code,
                "pageIndex": page,
                "pageSize": per_page,
                "type": announcement_type,
            },
            f"https://fundf10.eastmoney.com/jjgg_{fund_code}.html",
            {"Accept": "application/json,*/*"},
        )
        return self.parse_fund_announcements_json(fund_code, payload)

    def fetch_fund_stock_holdings(
        self,
        fund_code: str,
        *,
        limit: int = 10,
    ) -> list[FundStockHoldingItem]:
        text = self._get_text(
            (
                f"{self.fund_archives_url}?type=jjcc&code={fund_code}"
                f"&topline={limit}&year=&month=&rt={int(time.time() * 1000)}"
            ),
            f"https://fundf10.eastmoney.com/ccmx_{fund_code}.html",
        )
        return self.parse_fund_stock_holdings(fund_code, text)[:limit]

    @staticmethod
    def _quote_divisor(secid: str, code: str) -> int:
        if secid.startswith("116."):
            return 1000
        if code.startswith(("15", "16", "50", "51", "52", "56", "58")) and len(code) == 6:
            return 1000
        return 100

    @staticmethod
    def _security_quote_from_ulist_row(secid: str, data: dict[str, Any]) -> SecurityQuote:
        code = str(data.get("f12") or secid.split(".")[-1])
        timestamp = int(data.get("f124") or 0)
        quote_dt = (
            datetime.fromtimestamp(timestamp, tz=ZoneInfo("Asia/Shanghai"))
            if timestamp
            else None
        )
        price = round(float(data.get("f2") or 0), 4)
        previous_close = round(float(data.get("f18") or 0), 4)
        change_pct = round(float(data.get("f3") or 0), 2)
        if price <= 0 or previous_close <= 0:
            raise MarketDataError(f"{secid} 实时行情价格无效")
        return SecurityQuote(
            secid=secid,
            code=code,
            name=str(data.get("f14") or ""),
            price=price,
            previous_close=previous_close,
            change_rate=round(change_pct / 100, 6),
            change_pct=change_pct,
            quote_time=quote_dt.isoformat() if quote_dt else None,
            quote_date=quote_dt.date() if quote_dt else None,
            source="eastmoney_quote_ulist",
        )

    def _fetch_security_quote_from_stock_get(self, secid: str) -> SecurityQuote:
        payload = self._get_json(
            self.quote_url,
            {
                "secid": secid,
                "fields": "f43,f44,f45,f46,f47,f48,f57,f58,f60,f86,f170,f171",
            },
            "https://quote.eastmoney.com/",
        )
        data = payload.get("data")
        if not data:
            raise MarketDataError(f"未找到 {secid} 的实时行情")
        code = str(data.get("f57") or "")
        divisor = self._quote_divisor(secid, code)
        timestamp = int(data.get("f86") or 0)
        quote_dt = (
            datetime.fromtimestamp(timestamp, tz=ZoneInfo("Asia/Shanghai"))
            if timestamp
            else None
        )
        price = round((data.get("f43") or 0) / divisor, 4)
        previous_close = round((data.get("f60") or 0) / divisor, 4)
        change_pct = round((data.get("f170") or 0) / 100, 2)
        if price <= 0 or previous_close <= 0:
            raise MarketDataError(f"{secid} 实时行情价格无效")
        return SecurityQuote(
            secid=secid,
            code=code,
            name=str(data.get("f58") or ""),
            price=price,
            previous_close=previous_close,
            change_rate=round(change_pct / 100, 6),
            change_pct=change_pct,
            quote_time=quote_dt.isoformat() if quote_dt else None,
            quote_date=quote_dt.date() if quote_dt else None,
            source="eastmoney_quote",
        )

    def fetch_security_quotes(self, secids: list[str]) -> dict[str, SecurityQuote]:
        requested = list(dict.fromkeys(secid for secid in secids if secid))
        if not requested:
            return {}
        try:
            payload = self._get_json(
                self.quote_list_url,
                {
                    "secids": ",".join(requested),
                    "fields": "f2,f3,f12,f13,f14,f18,f124",
                    "fltt": "2",
                    "invt": "2",
                    "ut": "bd1d9ddb04089700cf9c27f6f7426281",
                },
                "https://quote.eastmoney.com/",
            )
            rows = (payload.get("data") or {}).get("diff") or []
        except MarketDataError:
            rows = []
        by_code = {str(row.get("f12") or ""): row for row in rows if isinstance(row, dict)}
        quotes: dict[str, SecurityQuote] = {}
        for secid in requested:
            row = by_code.get(secid.split(".")[-1])
            if row:
                quotes[secid] = self._security_quote_from_ulist_row(secid, row)
                continue
            try:
                quotes[secid] = self._fetch_security_quote_from_stock_get(secid)
            except MarketDataError:
                continue
        return quotes

    def fetch_security_quote(self, secid: str) -> SecurityQuote:
        quotes = self.fetch_security_quotes([secid])
        quote = quotes.get(secid)
        if quote is None:
            raise MarketDataError(f"未找到 {secid} 的实时行情")
        return quote

    def fetch_fund_announcement_content(
        self,
        item: FundAnnouncementItem,
    ) -> FundAnnouncementContent:
        payload = self._get_json(
            self.fund_announcement_content_url,
            {
                "client_source": "web_fund",
                "show_all": "1",
                "art_code": item.announcement_id,
            },
            item.detail_url or f"https://fundf10.eastmoney.com/jjgg_{item.fund_code}.html",
        )
        data = payload.get("data") or {}
        if payload.get("success") != 1 or not data:
            raise MarketDataError(f"基金公告正文读取失败：{item.announcement_id}")
        content = str(data.get("notice_content") or "").strip()
        if not content:
            raise MarketDataError(f"基金公告正文为空：{item.announcement_id}")
        pdf_url = str(data.get("attach_url_web") or data.get("attach_url") or item.pdf_url or "")
        return FundAnnouncementContent(
            fund_code=item.fund_code,
            announcement_id=item.announcement_id,
            title=str(data.get("notice_title") or item.title),
            content=content,
            publish_date=self._parse_date(str(data.get("notice_date") or "")) or item.publish_date,
            pdf_url=pdf_url,
            source_url=item.detail_url,
            category=item.category,
        )

    @staticmethod
    def _market_id(fund_code: str) -> str:
        return "1" if fund_code.startswith(("5", "6", "9")) else "0"

    @staticmethod
    def _market_prefix(fund_code: str) -> str:
        return "sh" if fund_code.startswith(("5", "6", "9")) else "sz"

    def _fetch_sina_exchange_quote(self, fund_code: str) -> dict[str, Any] | None:
        prefix = self._market_prefix(fund_code)
        text = self._get_text(
            self.sina_quote_url.format(symbol=f"{prefix}{fund_code}"),
            "https://finance.sina.com.cn/",
        )
        match = re.search(r'="(.*)"', text)
        if not match or not match.group(1):
            return None
        fields = match.group(1).split(",")
        if len(fields) < 32:
            return None
        current = float(fields[3] or 0)
        previous_close = float(fields[2] or 0)
        if current <= 0:
            return None
        quote_time = None
        if fields[30] and fields[31]:
            quote_time = datetime.strptime(
                f"{fields[30]} {fields[31]}",
                "%Y-%m-%d %H:%M:%S",
            ).replace(tzinfo=ZoneInfo("Asia/Shanghai")).isoformat()
        return {
            "fund_code": fund_code,
            "fund_name": fields[0] or fund_code,
            "market": prefix.upper(),
            "price": current,
            "open": float(fields[1] or 0),
            "high": float(fields[4] or 0),
            "low": float(fields[5] or 0),
            "previous_close": previous_close,
            "change_rate": round(
                (current / previous_close - 1) if previous_close else 0,
                6,
            ),
            "volume": int(float(fields[8] or 0)),
            "turnover": round(float(fields[9] or 0), 2),
            "quote_time": quote_time,
            "source": "sina_exchange_quote",
            "is_estimate": False,
            "notice": "仅场内 ETF/LOF 等交易型基金提供真实成交行情。",
        }

    def fetch_index_quote(self, index_code: str) -> dict[str, Any] | None:
        if not index_code:
            return None
        prefix = "sz" if index_code.startswith("399") else "sh"
        text = self._get_text(
            self.sina_quote_url.format(symbol=f"{prefix}{index_code}"),
            "https://finance.sina.com.cn/",
        )
        match = re.search(r'="(.*)"', text)
        if not match or not match.group(1):
            return None
        fields = match.group(1).split(",")
        if len(fields) < 10:
            return None
        current = float(fields[3] or 0)
        previous_close = float(fields[2] or 0)
        if current <= 0:
            return None
        return {
            "index_code": index_code,
            "index_name": fields[0] or index_code,
            "price": current,
            "change_rate": round(
                current / previous_close - 1 if previous_close else 0,
                6,
            ),
            "quote_date": fields[30] if len(fields) > 30 else None,
            "source": "sina_index_quote",
        }

    def _fetch_eastmoney_exchange_quote(self, fund_code: str) -> dict[str, Any] | None:
        market_id = self._market_id(fund_code)
        payload = self._get_json(
            self.quote_url,
            {
                "secid": f"{market_id}.{fund_code}",
                "fields": "f43,f44,f45,f46,f47,f48,f57,f58,f60,f86,f170",
            },
            "https://quote.eastmoney.com/",
        )
        data = payload.get("data")
        if not data or str(data.get("f57")) != fund_code:
            return None
        raw_price = data.get("f43")
        if not isinstance(raw_price, (int, float)) or raw_price <= 0:
            return None

        timestamp = int(data.get("f86") or 0)
        quote_time = (
            datetime.fromtimestamp(timestamp, tz=ZoneInfo("Asia/Shanghai")).isoformat()
            if timestamp
            else None
        )
        divisor = 1000
        return {
            "fund_code": fund_code,
            "fund_name": data.get("f58") or fund_code,
            "market": "SH" if market_id == "1" else "SZ",
            "price": round(raw_price / divisor, 4),
            "open": round((data.get("f46") or 0) / divisor, 4),
            "high": round((data.get("f44") or 0) / divisor, 4),
            "low": round((data.get("f45") or 0) / divisor, 4),
            "previous_close": round((data.get("f60") or 0) / divisor, 4),
            "change_rate": round((data.get("f170") or 0) / 10000, 6),
            "volume": int(data.get("f47") or 0),
            "turnover": round(float(data.get("f48") or 0), 2),
            "quote_time": quote_time,
            "source": "eastmoney_exchange_quote",
            "is_estimate": False,
            "notice": "仅场内 ETF/LOF 等交易型基金提供实时成交行情。",
        }

    def fetch_exchange_quote(self, fund_code: str) -> dict[str, Any] | None:
        try:
            return self._fetch_sina_exchange_quote(fund_code)
        except MarketDataError as primary_error:
            try:
                return self._fetch_eastmoney_exchange_quote(fund_code)
            except MarketDataError as fallback_error:
                raise MarketDataError(
                    f"新浪行情失败：{primary_error}；东方财富行情失败：{fallback_error}"
                ) from fallback_error

    @staticmethod
    def parse_sina_history(text: str) -> list[dict[str, Any]]:
        match = re.search(r"=\((\[.*\])\)\s*;?\s*$", text.strip(), re.S)
        if not match:
            raise MarketDataError("指数历史行情响应格式异常")
        try:
            rows = json.loads(match.group(1))
        except json.JSONDecodeError as exc:
            raise MarketDataError("指数历史行情解析失败") from exc
        return [
            {
                "date": str(item["day"]),
                "close": float(item["close"]),
            }
            for item in rows
            if item.get("day") and item.get("close")
        ]

    def fetch_index_history(self, symbol: str, data_length: int) -> list[dict[str, Any]]:
        try:
            with httpx.Client(
                timeout=self.timeout_seconds,
                follow_redirects=True,
                headers={**self.headers, "Referer": "https://finance.sina.com.cn/"},
            ) as client:
                response = client.get(
                    self.sina_history_url,
                    params={
                        "symbol": symbol,
                        "scale": 240,
                        "ma": "no",
                        "datalen": data_length,
                    },
                )
                response.raise_for_status()
                return self.parse_sina_history(response.text)
        except httpx.HTTPError as exc:
            raise MarketDataError(f"指数历史行情请求失败：{exc}") from exc


eastmoney_provider = EastMoneyProvider()
