"""
AIHOT (aihot.news) 数据源
从 AIHOT 平台获取 AI 领域精选热点。
公开 API，无需 API key，匿名免费使用。
"""
import requests
from typing import List
from .base import BaseFetcher, ContentItem, stable_id
from .list_sources import parse_date


class AIHotFetcher(BaseFetcher):

    name = "AIHOT"
    BASE_URL = "https://aihot.news/api/v1"
    USER_AGENT = "daily-hot-tracker/1.0"

    CATEGORY_MAP = {
        "model": "模型发布",
        "product": "产品发布",
        "industry": "行业动态",
        "paper": "论文研究",
        "tip": "技巧与观点",
        "insight": "技巧与观点",
        "opinion": "技巧与观点",
        # 2026-09-24 实测线上返回的分类名
        "ai-models": "模型发布",
        "ai-products": "产品发布",
    }

    def __init__(self, api_key: str = ""):
        # api_key 参数保留向后兼容，实际不再需要
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": self.USER_AGENT})

    def fetch(self, limit: int = 20) -> List[ContentItem]:
        return self._fetch_items(mode="selected", limit=limit)

    def fetch_daily_report(self) -> List[ContentItem]:
        return self._request("/dailies/latest", {}, limit=50)

    def fetch_all(self, limit: int = 50) -> List[ContentItem]:
        return self._fetch_items(mode="all", limit=limit)

    def search(self, keyword: str, limit: int = 20) -> List[ContentItem]:
        return self._request("/items", {"mode": "all", "q": keyword, "limit": limit}, limit=limit)

    def _fetch_items(self, mode: str, limit: int) -> List[ContentItem]:
        return self._request("/items", {"mode": mode, "window": "24h" if mode == "selected" else "7d", "limit": limit}, limit=limit)

    def _request(self, endpoint: str, params: dict, limit: int = 20) -> List[ContentItem]:
        if limit <= 0:
            return []
        if "limit" in params:
            params = {**params, "limit": min(limit, 100)}
        try:
            resp = self.session.get(
                f"{self.BASE_URL}{endpoint}",
                params=params,
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()

            if isinstance(data, dict) and isinstance(data.get("report"), dict):
                report = data["report"]
                raw_items = [row for section in report.get("sections", []) for row in section.get("items", [])]
                raw_items.extend(report.get("flashes", []))
            else:
                raw_items = data.get("items", []) if isinstance(data, dict) else data
            items = []
            seen = set()
            unknown_categories = set()
            for raw in raw_items:
                if not isinstance(raw, dict):
                    continue
                links = raw.get("links") or {}
                url = links.get("original") or raw.get("url") or links.get("aihot")
                title = raw.get("title")
                if not title or not url or url in seen:
                    continue
                seen.add(url)
                source = raw.get("source") or ""
                if isinstance(source, dict):
                    source = source.get("name") or ""

                cat_key = raw.get("category", "")
                category = self.CATEGORY_MAP.get(cat_key, "行业动态")
                if cat_key and cat_key not in self.CATEGORY_MAP:
                    unknown_categories.add(cat_key)

                items.append(ContentItem(
                    id=(
                        f"aihot_{raw['id']}" if raw.get("id")
                        else stable_id("aihot", url)
                    ),
                    title=title,
                    url=url,
                    source="AIHOT",
                    category=category,
                    description=raw.get("summary", ""),
                    author=source,
                    published_at=parse_date(raw.get("publishedAt") or raw.get("published_at")),
                    extra={
                        "aihot_category": cat_key,
                        "title_en": raw.get("originalTitle") or raw.get("title_en", ""),
                        "original_source": source,
                    },
                ))
                if len(items) == limit:
                    break

            if unknown_categories:
                print(f"[AIHOT] unknown categories mapped to 行业动态: {sorted(unknown_categories)}")
            return items

        except requests.exceptions.ConnectionError:
            print("[AIHOT] 无法连接到 AIHOT 服务")
            return []
        except Exception as e:
            print(f"[AIHOT] 获取失败: {e}")
            return []
