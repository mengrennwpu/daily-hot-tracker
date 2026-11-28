"""
飞书推送模块
"""
import base64
import hmac
import json
import time
import requests
from datetime import datetime
from typing import List
from fetchers.base import ContentItem
from pipeline import BEIJING_TZ, beijing_time
import config


class FeishuBot:
    """飞书机器人推送"""
    
    def __init__(self, webhook_url: str = None):
        self.webhook_url = webhook_url or config.FEISHU_WEBHOOK_URL
        self.webhook_secret = config.FEISHU_WEBHOOK_SECRET
        
    def send_text(self, text: str) -> bool:
        """发送纯文本消息"""
        if not self.webhook_url:
            print("[Feishu] Webhook URL not configured")
            return False
            
        payload = {
            "msg_type": "text",
            "content": {
                "text": text
            }
        }
        
        return self._send(payload)
    
    def send_card(self, title: str, items: List[ContentItem]) -> bool:
        """
        发送卡片消息
        
        Args:
            title: 卡片标题
            items: 内容列表
        """
        if not self.webhook_url:
            print("[Feishu] Webhook URL not configured")
            return False
        
        # 构建卡片内容
        elements = []
        
        # 添加标题描述
        today = datetime.now().strftime("%Y-%m-%d")
        elements.append({
            "tag": "markdown",
            "content": f"**{today}** | 共 {len(items)} 条精选内容"
        })
        
        elements.append({"tag": "hr"})
        
        # 添加每条内容
        for idx, item in enumerate(items, 1):
            # 评分显示
            score_emoji = self._get_score_emoji(item.ai_score)
            
            # 内容块
            content = f"**{idx}. [{item.title}]({item.url})**\n"
            content += f"{score_emoji} AI评分: {item.ai_score:.1f}/10 | 来源: {item.source}\n"
            
            if item.ai_reason:
                content += f"💡 {item.ai_reason}\n"
            
            if item.description:
                desc = item.description[:100] + "..." if len(item.description) > 100 else item.description
                content += f"📝 {desc}\n"
            
            elements.append({
                "tag": "markdown",
                "content": content
            })
            
            # 添加分隔线（除了最后一条）
            if idx < len(items):
                elements.append({"tag": "hr"})
        
        # 构建卡片
        card = {
            "config": {
                "wide_screen_mode": True
            },
            "header": {
                "title": {
                    "tag": "plain_text",
                    "content": f"🔥 {title}"
                },
                "template": "blue"
            },
            "elements": elements
        }
        
        payload = {
            "msg_type": "interactive",
            "card": card
        }
        
        return self._send(payload)
    
    SECTION_ICONS = {
        "模型发布": "🧠",
        "产品发布": "🚀",
        "行业动态": "📊",
        "论文研究": "📝",
        "技巧与观点": "💡",
    }

    SECTION_ORDER = ["模型发布", "产品发布", "行业动态", "论文研究", "技巧与观点"]

    def send_daily_digest(self, items: List[ContentItem], *, day: str = "") -> bool:
        if not items:
            return False

        sent_at = datetime.now(BEIJING_TZ)
        day = day or sent_at.strftime("%Y-%m-%d")
        sections = {"今日必读": items[:3]}
        for item in items[3:]:
            sections.setdefault(item.ai_category or "行业动态", []).append(item)
        section_names = ["今日必读", *self.SECTION_ORDER]
        section_names.extend(name for name in sections if name not in section_names)

        # 飞书自定义机器人请求体上限为 20 KB，预留空间给时间戳和签名。
        # 信息较多时先缩短摘要，再改为标题列表，整期仍只发送一张卡片。
        for summary_limit, title_limit, include_links in (
            (140, 160, True), (60, 120, True), (0, 90, True), (0, 48, False)
        ):
            elements = [{
                "tag": "markdown",
                "content": f"**共 {len(items)} 条** · 发送于 {sent_at:%Y-%m-%d %H:%M}（北京时间）",
            }]
            number = 0
            for name in section_names:
                entries = sections.get(name)
                if not entries:
                    continue
                icon = self.SECTION_ICONS.get(name, "📌")
                rows = [f"**{icon} {name} · {len(entries)} 条**"]
                for item in entries:
                    number += 1
                    title = " ".join((item.ai_title or item.title).split())
                    if len(title) > title_limit:
                        title = title[:title_limit - 1] + "…"
                    if (item.extra or {}).get("followup"):
                        title = f"🔄 后续 · {title}"
                    if include_links and item.url:
                        title = f"[{title}]({item.url})"
                    source = self._format_source(item)[:40]
                    timestamp = f"{beijing_time(item.published_at):%H:%M}" if item.published_at else ""
                    metadata = f"{timestamp} · {source}" if timestamp else source
                    if summary_limit and include_links:
                        metadata += self._discussion_link(item)
                    summary = " ".join((item.ai_summary or item.description or "").split())
                    if summary_limit and summary:
                        if len(summary) > summary_limit:
                            summary = summary[:summary_limit - 1] + "…"
                        rows.append(f"**{number}. {title}**\n{summary}\n{metadata}")
                    else:
                        rows.append(f"**{number}. {title}** · {metadata}")
                elements.extend([
                    {"tag": "hr"},
                    {"tag": "markdown", "content": "\n\n".join(rows)},
                ])
            payload = {
                "msg_type": "interactive",
                "card": {
                    "config": {"wide_screen_mode": True},
                    "header": {
                        "title": {"tag": "plain_text", "content": f"📰 {day} · AI 每日精选"},
                        "template": "blue",
                    },
                    "elements": elements,
                },
            }
            if len(json.dumps(payload, ensure_ascii=True).encode("utf-8")) <= 19500:
                return self._send(payload)
        print("[Feishu] Digest exceeds webhook request size limit")
        return False

    def _format_source(self, item: ContentItem) -> str:
        """格式化来源显示：AIHOT 显示原始信源，其他显示平台名；多源报道时注明来源数"""
        if item.source == "AIHOT" and item.author:
            # AIHOT 的 author 字段是原始信源（如 "OpenAI：官网动态"、"X：宝玉"）
            text = f"AIHOT · {item.author}"
        else:
            text = item.source or "未知"
        count = int((item.extra or {}).get("source_count", 1) or 1)
        if count > 1:
            text += f"（{count} 个来源报道）"
        return text

    @staticmethod
    def _discussion_link(item: ContentItem) -> str:
        """原文不是 HN 帖子但 HN 上有讨论时，附上讨论链接"""
        hn_url = (item.extra or {}).get("hn_url")
        if hn_url and hn_url != item.url:
            return f" | [HN 讨论]({hn_url})"
        return ""

    def _get_score_emoji(self, score: float) -> str:
        """根据分数返回 emoji"""
        if score >= 9:
            return "🔥"
        elif score >= 8:
            return "⭐"
        elif score >= 7:
            return "✨"
        elif score >= 6:
            return "👍"
        else:
            return "📌"
    
    def _get_source_emoji(self, source: str) -> str:
        """根据来源返回 emoji"""
        source_lower = source.lower()
        if "hacker" in source_lower:
            return "🟠"
        elif "product" in source_lower:
            return "🟣"
        elif "github" in source_lower:
            return "⚫"
        elif "reddit" in source_lower:
            return "🔴"
        elif "techcrunch" in source_lower:
            return "🟢"
        else:
            return "🔵"
    
    def _send(self, payload: dict) -> bool:
        """发送请求"""
        try:
            if self.webhook_secret:
                timestamp = str(int(time.time()))
                # 飞书用「时间戳 + 换行 + 密钥」作为 HMAC 密钥，对空消息签名。
                key = f"{timestamp}\n{self.webhook_secret}".encode("utf-8")
                signature = base64.b64encode(hmac.digest(key, b"", "sha256"))
                payload = {**payload, "timestamp": timestamp, "sign": signature.decode("ascii")}

            resp = requests.post(
                self.webhook_url,
                headers={"Content-Type": "application/json"},
                json=payload,
                timeout=10
            )
            resp.raise_for_status()
            
            result = resp.json()
            code = result.get("code", result.get("StatusCode"))
            if code == 0:
                print("[Feishu] Message sent successfully")
                return True
            else:
                safe_code = code if type(code) is int else "unknown"
                print(f"[Feishu] Send failed (code: {safe_code})")
                return False

        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "unknown"
            print(f"[Feishu] HTTP request failed (status: {status})")
            return False
        except Exception as e:
            print(f"[Feishu] Error sending message: {type(e).__name__}")
            return False
