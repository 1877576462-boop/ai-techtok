#!/usr/bin/env python3
"""
AI TechTok Daily Generator
1. Fetches fresh AI/LLM/Agent news from free, high-signal sources (zero extra API keys).
2. Calls your OpenAI-compatible relay to curate & rewrite into vivid Douyin-style cards.
3. Saves docs/data/latest.json, dated snapshot, and archive index for the swipeable web app.
4. Pushes a WeChat notification (PushPlus or ServerChan) with a direct link to the Douyin feed.
"""

from __future__ import annotations

import html
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "docs" / "data"
BJT = timezone(timedelta(hours=8))

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

AI_KEYWORDS = (
    "ai", "llm", "gpt", "claude", "gemini", "openai", "anthropic", "deepmind",
    "deepseek", "qwen", "llama", "mistral", "xai", "grok", "agent", "mcp",
    "model", "diffusion", "transformer", "inference", "reasoning", "rag",
    "multimodal", "vlm", "robotics", "nvidia", "cuda", "cursor", "copilot",
    "hugging face", "huggingface", "open-source", "benchmark", "eval",
    "neural", "fine-tun", "quantiz", "token", "context window", "voice",
    "video generation", "sora", "veo", "kling", "coding agent", "vibe coding",
    "大模型", "人工智能", "智能体",
)

RSS_FEEDS = [
    ("OpenAI News", "https://openai.com/news/rss.xml"),
    ("Google AI Blog", "https://blog.google/technology/ai/rss/"),
    ("Hugging Face Blog", "https://huggingface.co/blog/feed.xml"),
    ("The Decoder", "https://the-decoder.com/feed/"),
    ("TechCrunch AI", "https://techcrunch.com/category/artificial-intelligence/feed/"),
    ("The Verge AI", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml"),
    ("Simon Willison", "https://simonwillison.net/atom/everything/"),
    ("MIT Tech Review AI", "https://www.technologyreview.com/topic/artificial-intelligence/feed"),
]

SYSTEM_PROMPT = """你是一位顶级的 AI 科技简讯主编，专门帮忙碌的读者在 2 分钟内，像刷抖音短视频一样快速看懂过去 24 小时全球 AI 圈最值得关注的技术变动。

## 写作铁律
1. **绝对说人话**：严禁使用“赋能、重塑、里程碑、颠覆性、令人瞩目、开启新纪元、划时代”等空洞 AI 腔和公关废话。
2. **15 秒一条**：每张卡片文字短小精悍、有网感、节奏快，手机一屏能轻松扫完。
3. **生动形象**：遇到硬核技术词（如架构升级、推理优化、开源模型、Agent 协议等），必须在 `analogy` 字段里用**日常生活打比方**，让外行也能瞬间听懂它到底牛在哪。
4. **严格去噪与跨天去重**：同一事件的多条报道合并为 1 条；过滤掉纯水文和无关新闻；**绝对禁止重复推送“近7天已发黑名单”中已经报道过的同一事件或同一项目**（哪怕换了不同媒体或不同链接也不行，除非今天出现实质性重大新进展）；**同一家公司的同一波风波（如近期 Claude/Anthropic 争议）每天最多只留 1 条最新进展，保证 8 条题材多样覆盖大模型/Agent/开源工具/硬件/论文**；`try_today` 也严禁推荐近几天推荐过的同一项目；按重磅程度从高到低，精选 **8 条**全新内容（原料不足时 6~8 条）。
5. **绝对真实**：只能基于我提供的原始资讯列表整理，绝不能编造不存在的新闻、数字或链接；每条的 `url` 必须原样使用原始资讯中的真实链接。
6. **必须输出合法 JSON**：只输出纯 JSON 对象，不要包含任何 Markdown 代码块以外的解释文字。

## 输出 JSON 结构（严格遵守字段名）
{
  "daily_vibe": "一句话定调今天 AI 圈最热闹的事（15~24字，生动有网感）",
  "try_today": {
    "name": "今日最值得花 3 分钟试一下的工具/开源项目/模型名",
    "tip": "一句话具体告诉读者怎么上手或用它干啥（30~50字）",
    "url": "对应原始链接"
  },
  "cards": [
    {
      "id": 1,
      "emoji": "🚀",
      "tag": "2~5字分类标签，如：开源模型 / Agent工具 / 硬核论文 / 行业大瓜 / 开发神器 / 算力芯片",
      "title": "一句话爆点标题（直接说结果和亮点，拒绝翻译腔，14~26字）",
      "what_happened": "1~2句话讲清核心更新或突破（45~75字）",
      "analogy": "用日常生活打个接地气的比方，瞬间秒懂技术亮点（35~65字）",
      "so_what": "开源了吗？免费吗？对开发者或普通打工人有啥实际用处？（35~65字）",
      "stars": 5,
      "comment": "4~6字锐评，如：开源党狂喜 / 效率神器 / 期货先观望 / 卷王登场",
      "source": "信源名，如 Hacker News / Hugging Face / GitHub / OpenAI",
      "url": "原始新闻或项目真实URL",
      "theme": "从 violet / cyan / emerald / amber / rose / indigo 中轮换选择，相邻卡片不要重复"
    }
  ]
}"""


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


def http_get(url: str, timeout: int = 12, headers: dict[str, str] | None = None) -> bytes:
    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return resp.read()


def clean_text(text: str, max_len: int = 260) -> str:
    if not text:
        return ""
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        text = text[: max_len - 1].rstrip() + "…"
    return text


def is_ai_related(text: str) -> bool:
    low = text.lower()
    return any(kw in low for kw in AI_KEYWORDS)


def parse_pub_date(raw: str) -> datetime | None:
    if not raw:
        return None
    raw = raw.strip()
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass
    try:
        norm = raw.replace("Z", "+00:00")
        dt = datetime.fromisoformat(norm)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


SENT_HISTORY_PATH = DATA_DIR / "sent_history.json"

STOP_TOKENS = {
    "the", "and", "for", "with", "from", "that", "this", "into", "over", "more",
    "your", "about", "using", "based", "model", "models", "agent", "agents",
    "open", "source", "opensource", "paper", "study", "research", "system",
    "framework", "tool", "tools", "code", "data", "large", "language", "neural",
    "learning", "training", "benchmark", "benchmarks", "evaluation", "release",
    "introducing", "announcing", "blog", "news", "index", "posts", "post",
    "github", "huggingface", "papers", "openai", "google", "anthropic", "meta",
    "deepseek", "claude", "gemini", "mistral", "llama", "qwen", "show", "ask",
    "real", "time", "fast", "faster", "better", "local", "build", "make",
}


def normalize_url(url: str) -> str:
    return (url or "").split("?")[0].split("#")[0].rstrip("/").lower()


def extract_paper_ids(text: str) -> set[str]:
    return set(re.findall(r"\b\d{4}\.\d{4,5}\b", text or ""))


def extract_github_repos(text: str) -> set[str]:
    return {m.lower() for m in re.findall(r"github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)", text or "")}


def extract_entity_tokens(text: str) -> set[str]:
    # Capture distinctive project/model names & rare English tokens (e.g. intellect-4, dflash2, anydive, llscenes)
    raw_tokens = re.findall(r"[a-zA-Z][a-zA-Z0-9_-]{3,}", (text or "").lower())
    out: set[str] = set()
    for t in raw_tokens:
        t = t.strip("-_")
        if len(t) < 4 or t in STOP_TOKENS:
            continue
        out.add(t)
    return out


def extract_url_slug_tokens(url: str) -> set[str]:
    path = urllib.parse.urlparse(url or "").path.lower()
    return extract_entity_tokens(path.replace("/", " "))


def record_sent_history(doc: dict[str, Any]) -> None:
    """Append actually-pushed items to docs/data/sent_history.json (keeps latest 14 days)."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    history: list[dict[str, str]] = []
    if SENT_HISTORY_PATH.exists():
        try:
            history = json.loads(SENT_HISTORY_PATH.read_text(encoding="utf-8"))
        except Exception:
            history = []

    seen = {normalize_url(h.get("url", "")) for h in history if h.get("url")}
    date_str = doc.get("date") or datetime.now(BJT).strftime("%Y-%m-%d")

    entries = []
    for c in doc.get("cards", []):
        entries.append({"date": date_str, "title": c.get("title", ""), "url": c.get("url", "")})
    try_item = doc.get("try_today") or {}
    if try_item.get("url") or try_item.get("name"):
        entries.append({"date": date_str, "title": try_item.get("name", ""), "url": try_item.get("url", "")})

    added = 0
    for e in entries:
        nu = normalize_url(e["url"])
        if nu and nu in seen:
            continue
        if nu:
            seen.add(nu)
        history.append(e)
        added += 1

    # Prune entries older than 14 days
    cutoff_date = (datetime.now(BJT).date() - timedelta(days=14)).strftime("%Y-%m-%d")
    history = [h for h in history if (h.get("date") or "9999-99-99") >= cutoff_date][-250:]
    SENT_HISTORY_PATH.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[info] Updated sent_history.json (+{added} new entries, total {len(history)}).")


def load_recent_history(today_str: str, url_days: int = 14, topic_days: int = 7) -> dict[str, Any]:
    """Load persistent sent ledger + dated files for 4-layer hard dedup & 7-day semantic blacklist."""
    seen_urls: set[str] = set()
    seen_paper_ids: set[str] = set()
    seen_repos: set[str] = set()
    seen_item_tokens: list[tuple[str, set[str]]] = []
    recent_titles: list[str] = []
    recent_try_names: set[str] = set()
    seen_title_keys: set[str] = set()

    today_dt = datetime.strptime(today_str, "%Y-%m-%d").date()

    def ingest(day_str: str, title: str, url: str, source: str = "", is_try: bool = False) -> None:
        try:
            delta = (today_dt - datetime.strptime(day_str, "%Y-%m-%d").date()).days
        except ValueError:
            delta = 0
        if delta > url_days:
            return
        nu = normalize_url(url)
        if nu:
            seen_urls.add(nu)
        combined = f"{title} {url}"
        seen_paper_ids.update(extract_paper_ids(combined))
        seen_repos.update(extract_github_repos(combined))
        toks = extract_entity_tokens(title) | extract_url_slug_tokens(url)
        if toks:
            seen_item_tokens.append((title or url, toks))
        if delta <= topic_days and title:
            tkey = f"{day_str}:{title[:40]}"
            if tkey not in seen_title_keys:
                seen_title_keys.add(tkey)
                src_part = f" ({source})" if source else ""
                recent_titles.append(f"[{day_str}] {title}{src_part}")
        if is_try and title:
            recent_try_names.add(title.strip())

    # 1. Persistent sent ledger (includes ALL pushes, even same-day earlier pushes!)
    if SENT_HISTORY_PATH.exists():
        try:
            for item in json.loads(SENT_HISTORY_PATH.read_text(encoding="utf-8")):
                ingest(item.get("date", today_str), item.get("title", ""), item.get("url", ""))
        except Exception:
            pass

    # 2. Dated archive JSONs (extra safety net)
    if DATA_DIR.exists():
        for fp in sorted(DATA_DIR.glob("20??-??-??.json"), reverse=True):
            day_str = fp.stem
            try:
                doc = json.loads(fp.read_text(encoding="utf-8"))
            except Exception:
                continue
            for c in doc.get("cards", []):
                ingest(day_str, c.get("title", ""), c.get("url", ""), c.get("source", ""))
            try_item = doc.get("try_today") or {}
            if try_item.get("name") or try_item.get("url"):
                ingest(day_str, try_item.get("name", ""), try_item.get("url", ""), is_try=True)

    print(
        f"[info] Loaded history guard: {len(seen_urls)} URLs, {len(seen_paper_ids)} paper IDs, "
        f"{len(seen_repos)} GitHub repos, {len(recent_titles)} recent topics (last {topic_days}d)."
    )
    return {
        "urls": seen_urls,
        "paper_ids": seen_paper_ids,
        "repos": seen_repos,
        "item_tokens": seen_item_tokens,
        "recent_titles": recent_titles,
        "recent_try_names": recent_try_names,
    }


def is_historical_duplicate(item: dict[str, Any], history: dict[str, Any]) -> str | None:
    """Return reason string if item matches previously sent content across 4 layers, else None."""
    url = item.get("url", "")
    title = item.get("title", "")
    summary = item.get("summary", "")
    nu = normalize_url(url)

    # Layer 1: Exact URL
    if nu and nu in history["urls"]:
        return "exact_url"

    # Layer 2: Same arXiv / HuggingFace paper ID across different sites
    pids = extract_paper_ids(f"{url} {title} {summary}")
    if pids & history["paper_ids"]:
        return f"paper_id:{next(iter(pids & history['paper_ids']))}"

    # Layer 3: Same GitHub owner/repo across GitHub, HN, blogs
    repos = extract_github_repos(f"{url} {title} {summary}")
    if repos & history["repos"]:
        return f"github_repo:{next(iter(repos & history['repos']))}"

    # Layer 4: Distinctive token / project-name overlap with any previously sent item
    cand_tokens = extract_entity_tokens(title) | extract_url_slug_tokens(url)
    if cand_tokens:
        for hist_label, hist_toks in history["item_tokens"]:
            overlap = cand_tokens & hist_toks
            if len(overlap) >= 2:
                return f"entity_overlap:{','.join(sorted(overlap)[:3])}"
            # Single highly distinctive token (contains digit or hyphen or length >= 7, e.g. dflash2, anydive, intellect-4, llscenes)
            for tok in overlap:
                if any(ch.isdigit() for ch in tok) or "-" in tok or len(tok) >= 8:
                    return f"distinct_entity:{tok}"

    return None


def fetch_hacker_news(hours: int = 28) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    since_ts = int((datetime.now(timezone.utc) - timedelta(hours=hours)).timestamp())
    url = (
        f"https://hn.algolia.com/api/v1/search?tags=story"
        f"&numericFilters=created_at_i>{since_ts},points>25&hitsPerPage=80"
    )
    try:
        data = json.loads(http_get(url, timeout=12).decode("utf-8"))
        for hit in data.get("hits", []):
            title = (hit.get("title") or "").strip()
            link = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID', '')}"
            points = hit.get("points") or 0
            comments = hit.get("num_comments") or 0
            if not title or not is_ai_related(title):
                continue
            items.append({
                "source": "Hacker News",
                "title": title,
                "summary": f"HN 热度 {points} 赞 / {comments} 评论",
                "url": link,
                "score": min(100, points),
            })
    except Exception as e:
        print(f"[warn] Hacker News fetch failed: {e}", file=sys.stderr)
    return items[:18]


def fetch_hf_daily_papers() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    url = "https://huggingface.co/api/daily_papers"
    try:
        data = json.loads(http_get(url, timeout=12).decode("utf-8"))
        sorted_papers = sorted(
            data,
            key=lambda x: (x.get("paper", {}).get("upvotes") or x.get("upvotes") or 0),
            reverse=True,
        )
        for entry in sorted_papers[:15]:
            paper = entry.get("paper", {})
            paper_id = paper.get("id") or ""
            title = clean_text(entry.get("title") or paper.get("title") or "", 180)
            summary = clean_text(
                entry.get("summary") or paper.get("ai_summary") or paper.get("summary") or "",
                260,
            )
            upvotes = paper.get("upvotes") or entry.get("upvotes") or 0
            if not title:
                continue
            items.append({
                "source": "Hugging Face Daily Papers",
                "title": title,
                "summary": f"[{upvotes} upvotes] {summary}",
                "url": f"https://huggingface.co/papers/{paper_id}" if paper_id else "https://huggingface.co/papers",
                "score": 50 + min(50, upvotes),
            })
    except Exception as e:
        print(f"[warn] Hugging Face papers fetch failed: {e}", file=sys.stderr)
    return items


def fetch_github_hot_ai() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    since_date = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d")
    q = urllib.parse.quote(f"(ai OR llm OR agent OR mcp) created:>{since_date}")
    url = f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc&per_page=25"
    headers = {"Accept": "application/vnd.github+json"}
    gh_token = os.environ.get("GITHUB_TOKEN")
    if gh_token:
        headers["Authorization"] = f"Bearer {gh_token}"
    try:
        data = json.loads(http_get(url, timeout=12, headers=headers).decode("utf-8"))
        for repo in data.get("items", []):
            name = repo.get("full_name", "")
            desc = clean_text(repo.get("description") or "", 220)
            stars = repo.get("stargazers_count", 0)
            lang = repo.get("language") or "Code"
            if not name or stars < 25:
                continue
            items.append({
                "source": "GitHub Trending AI",
                "title": f"{name} ({stars}★, {lang})",
                "summary": desc or "近期飙升的 AI 开源项目",
                "url": repo.get("html_url", ""),
                "score": 55 + min(45, stars // 20),
            })
    except Exception as e:
        print(f"[warn] GitHub hot repos fetch failed: {e}", file=sys.stderr)
    return items[:16]


def fetch_rss_feed(source_name: str, url: str, max_age_hours: int = 48) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
    try:
        raw = http_get(url, timeout=12)
        root = ET.fromstring(raw)
        entries = root.findall(".//item")
        is_atom = False
        if not entries:
            entries = root.findall(".//{http://www.w3.org/2005/Atom}entry")
            is_atom = True

        for entry in entries[:15]:
            if is_atom:
                ns = "{http://www.w3.org/2005/Atom}"
                title = clean_text(entry.findtext(f"{ns}title") or "", 180)
                link_el = entry.find(f"{ns}link[@rel='alternate']") or entry.find(f"{ns}link")
                link = (link_el.attrib.get("href") if link_el is not None else "") or ""
                summary = clean_text(
                    entry.findtext(f"{ns}summary") or entry.findtext(f"{ns}content") or "",
                    240,
                )
                pub_raw = entry.findtext(f"{ns}updated") or entry.findtext(f"{ns}published") or ""
            else:
                title = clean_text(entry.findtext("title") or "", 180)
                link = (entry.findtext("link") or "").strip()
                summary = clean_text(entry.findtext("description") or "", 240)
                pub_raw = entry.findtext("pubDate") or entry.findtext("{http://purl.org/dc/elements/1.1/}date") or ""

            if not title or not link:
                continue

            pub_dt = parse_pub_date(pub_raw)
            if pub_dt and pub_dt < cutoff:
                continue

            if source_name == "Simon Willison" and not is_ai_related(f"{title} {summary}"):
                continue

            items.append({
                "source": source_name,
                "title": title,
                "summary": summary,
                "url": link,
                "score": 65 if source_name in ("OpenAI News", "Google AI Blog", "Hugging Face Blog") else 52,
            })
            if len(items) >= 7:
                break
    except Exception as e:
        print(f"[warn] RSS '{source_name}' failed: {e}", file=sys.stderr)
    return items


def collect_raw_news(history: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    all_items: list[dict[str, Any]] = []
    all_items.extend(fetch_hacker_news())
    all_items.extend(fetch_hf_daily_papers())
    all_items.extend(fetch_github_hot_ai())
    for name, url in RSS_FEEDS:
        all_items.extend(fetch_rss_feed(name, url))

    # Deduplicate against 4-layer history guard AND within current batch
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    seen_pids: set[str] = set()
    seen_repos: set[str] = set()
    unique: list[dict[str, Any]] = []
    skipped_hist = 0
    for item in sorted(all_items, key=lambda x: x.get("score", 0), reverse=True):
        if history:
            reason = is_historical_duplicate(item, history)
            if reason:
                skipped_hist += 1
                continue
        norm_url = normalize_url(item["url"])
        norm_title = re.sub(r"\W+", "", item["title"].lower())[:50]
        pids = extract_paper_ids(f"{item['url']} {item['title']}")
        repos = extract_github_repos(f"{item['url']} {item['title']}")
        if (
            norm_url in seen_urls
            or norm_title in seen_titles
            or (pids and (pids & seen_pids))
            or (repos and (repos & seen_repos))
        ):
            continue
        seen_urls.add(norm_url)
        seen_titles.add(norm_title)
        seen_pids.update(pids)
        seen_repos.update(repos)
        unique.append(item)

    print(
        f"[info] Collected {len(unique)} strictly fresh AI items "
        f"(filtered out {skipped_hist} historical duplicates across URL/paper/repo/entity)."
    )
    return unique[:40]


def extract_json_object(text: str) -> dict[str, Any]:
    text = text.strip()
    # Strip markdown fences if present
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            text = text[start : end + 1]
    return json.loads(text)


def call_llm(
    raw_items: list[dict[str, Any]],
    today_str: str,
    recent_titles: list[str] | None = None,
    recent_try_names: set[str] | None = None,
) -> dict[str, Any]:
    base_url = os.environ["OPENAI_BASE_URL"].rstrip("/")
    api_key = os.environ["OPENAI_API_KEY"]
    model = os.environ.get("OPENAI_MODEL", "gpt-6.3-astra")

    lines = []
    for idx, item in enumerate(raw_items, 1):
        lines.append(
            f"{idx}. [{item['source']}] {item['title']}\n"
            f"   摘要: {item['summary']}\n"
            f"   链接: {item['url']}"
        )
    raw_block = "\n".join(lines)

    blacklist_block = ""
    if recent_titles:
        bl_lines = "\n".join(f"- {t}" for t in recent_titles[:30])
        try_note = (
            f"\n近几天已推荐过的「今日最值得试」项目（严禁再推）：{', '.join(sorted(recent_try_names))}"
            if recent_try_names
            else ""
        )
        blacklist_block = (
            f"\n\n## 🚫 近3天已发黑名单（严禁重复同一事件/同一项目，哪怕换了媒体也要跳过）\n"
            f"{bl_lines}{try_note}\n"
        )

    user_prompt = (
        f"今天是 {today_str}（北京时间）。以下是刚抓取的全球 AI 圈最新一手原始资讯列表（已剔除近7天已发链接）。\n"
        f"请严格避开下方黑名单中的已发事件，筛选全新进展，改写成生动形象、15 秒能看懂的抖音速刷卡片 JSON："
        f"{blacklist_block}\n"
        f"## 今天的全新候选原始资讯\n{raw_block}"
    )

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
    }

    payload_dict: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.65,
    }

    last_err: Exception | None = None
    for attempt in range(1, 3):
        try:
            body_bytes = json.dumps(payload_dict, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(
                f"{base_url}/chat/completions",
                data=body_bytes,
                headers=headers,
                method="POST",
            )
            ctx = ssl.create_default_context()
            print(f"[info] Calling LLM model={model} (attempt {attempt}) ...")
            with urllib.request.urlopen(req, timeout=120, context=ctx) as resp:
                resp_json = json.loads(resp.read().decode("utf-8"))
            content = resp_json["choices"][0]["message"]["content"]
            parsed = extract_json_object(content)
            if not parsed.get("cards") or not isinstance(parsed["cards"], list):
                raise ValueError("LLM response missing valid 'cards' array")
            return parsed
        except urllib.error.HTTPError as e:
            err_text = e.read().decode("utf-8", errors="replace")
            print(f"[warn] LLM HTTP {e.code}: {err_text[:400]}", file=sys.stderr)
            # If temperature not supported by reasoning model, retry without it
            if e.code == 400 and "temperature" in err_text.lower() and "temperature" in payload_dict:
                payload_dict.pop("temperature", None)
                continue
            last_err = e
            time.sleep(3)
        except Exception as e:
            print(f"[warn] LLM attempt {attempt} failed: {e}", file=sys.stderr)
            last_err = e
            time.sleep(3)

    raise RuntimeError(f"LLM generation failed after retries: {last_err}")


def save_outputs(result: dict[str, Any], now_bjt: datetime) -> dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    today_str = now_bjt.strftime("%Y-%m-%d")

    themes = ["violet", "cyan", "emerald", "amber", "rose", "indigo"]
    cards = result.get("cards", [])
    for i, card in enumerate(cards, 1):
        card["id"] = i
        if card.get("theme") not in themes:
            card["theme"] = themes[(i - 1) % len(themes)]
        stars = card.get("stars", 4)
        card["stars"] = max(3, min(5, int(stars))) if isinstance(stars, (int, float)) else 4

    final_doc = {
        "date": today_str,
        "generated_at": now_bjt.strftime("%Y-%m-%d %H:%M"),
        "daily_vibe": result.get("daily_vibe", "今天 AI 圈依旧很卷，15 秒带你刷完重点"),
        "try_today": result.get("try_today") or {},
        "cards": cards,
    }

    (DATA_DIR / "latest.json").write_text(
        json.dumps(final_doc, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (DATA_DIR / f"{today_str}.json").write_text(
        json.dumps(final_doc, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Update archive index (keep latest 30 days)
    archive_path = DATA_DIR / "archive.json"
    archive: list[dict[str, Any]] = []
    if archive_path.exists():
        try:
            archive = json.loads(archive_path.read_text(encoding="utf-8"))
        except Exception:
            archive = []

    archive = [a for a in archive if a.get("date") != today_str]
    archive.insert(0, {
        "date": today_str,
        "daily_vibe": final_doc["daily_vibe"],
        "count": len(cards),
    })
    archive = archive[:30]
    archive_path.write_text(json.dumps(archive, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[info] Saved {len(cards)} cards to docs/data/latest.json and docs/data/{today_str}.json")
    return final_doc


def build_wechat_html(doc: dict[str, Any], site_url: str) -> str:
    date_str = doc["date"]
    vibe = html.escape(doc["daily_vibe"])
    cards = doc["cards"]

    cta_html = ""
    if site_url:
        safe_url = html.escape(site_url)
        cta_html = f"""
        <div style="margin: 16px 0 20px; text-align: center;">
          <a href="{safe_url}" style="display:inline-block; background:linear-gradient(135deg,#7c3aed,#2563eb); color:#ffffff; text-decoration:none; font-weight:700; font-size:16px; padding:14px 26px; border-radius:999px; box-shadow:0 6px 18px rgba(124,58,237,0.35);">
            🎬 点这里像刷抖音一样速刷（{len(cards)}条）👉
          </a>
        </div>
        """

    items_html = []
    for c in cards:
        stars = "⭐" * int(c.get("stars", 4))
        emoji = html.escape(c.get("emoji", "⚡"))
        tag = html.escape(c.get("tag", "AI"))
        title = html.escape(c.get("title", ""))
        what_happened = html.escape(c.get("what_happened", ""))
        analogy = html.escape(c.get("analogy", ""))
        so_what = html.escape(c.get("so_what", ""))
        comment = html.escape(c.get("comment", ""))
        source = html.escape(c.get("source", ""))
        c_url = html.escape(c.get("url", ""))
        src_html = f'<a href="{c_url}" style="color:#2563eb; text-decoration:none; font-weight:600;">查看原文 ↗</a>' if c_url else ""
        items_html.append(f"""
        <div style="padding:14px 15px; margin-bottom:12px; background:#f8fafc; border-radius:14px; border-left:4px solid #7c3aed;">
          <div style="font-size:12px; color:#64748b; margin-bottom:5px;">{emoji} <b>【{tag}】</b> · {stars} {comment}</div>
          <div style="font-size:16px; font-weight:700; color:#0f172a; margin-bottom:8px; line-height:1.38;">{title}</div>
          <div style="font-size:13.5px; color:#1e293b; line-height:1.6; margin-bottom:6px;">🎬 <b>发生了啥：</b>{what_happened}</div>
          <div style="font-size:13.5px; color:#4c1d95; background:#f3e8ff; padding:8px 10px; border-radius:8px; line-height:1.58; margin-bottom:6px;">💡 <b>打个比方：</b>{analogy}</div>
          <div style="font-size:13.5px; color:#334155; line-height:1.6; margin-bottom:6px;">🎯 <b>跟我啥关系：</b>{so_what}</div>
          <div style="font-size:12px; color:#64748b; display:flex; justify-content:space-between;"><span>信源：{source}</span> {src_html}</div>
        </div>
        """)

    try_today = doc.get("try_today") or {}
    try_html = ""
    if try_today.get("name"):
        t_name = html.escape(try_today["name"])
        t_tip = html.escape(try_today.get("tip", ""))
        t_url = html.escape(try_today.get("url", ""))
        link_part = f' · <a href="{t_url}" style="color:#2563eb;">直达</a>' if t_url else ""
        try_html = f"""
        <div style="margin-top:14px; padding:12px 14px; background:#fefce8; border-radius:12px; border:1px solid #fde047;">
          <div style="font-size:13px; font-weight:700; color:#854d0e;">⚡ 今日最值得试：{t_name}{link_part}</div>
          <div style="font-size:13px; color:#713f12; margin-top:4px;">{t_tip}</div>
        </div>
        """

    return f"""
    <div style="font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Helvetica Neue',sans-serif; color:#1e293b; max-width:600px; margin:0 auto;">
      <div style="padding:16px; background:linear-gradient(135deg,#0f172a,#1e1b4b); color:#fff; border-radius:16px;">
        <div style="font-size:12px; opacity:0.8;">☀️ AI 晨间速刷 · {date_str}</div>
        <div style="font-size:17px; font-weight:700; margin-top:6px; line-height:1.45;">{vibe}</div>
      </div>
      {cta_html}
      {"".join(items_html)}
      {try_html}
    </div>
    """


def build_wechat_markdown(doc: dict[str, Any], site_url: str) -> str:
    lines = [
        f"### ☀️ AI 晨间速刷｜{doc['date']}",
        f"> {doc['daily_vibe']}",
        "",
    ]
    if site_url:
        lines.append(f"## 👉 [🎬 点击这里：像刷抖音一样上下滑着看（{len(doc['cards'])}条）]({site_url})")
        lines.append("")

    for c in doc["cards"]:
        stars = "⭐" * int(c.get("stars", 4))
        lines.append(f"**{c['id']}. {c.get('emoji', '⚡')} 【{c.get('tag', 'AI')}】{c['title']}**")
        lines.append(f"- 💡 {c['analogy']}")
        lines.append(f"- 🔥 {stars} {c.get('comment', '')}")
        lines.append("")

    try_today = doc.get("try_today") or {}
    if try_today.get("name"):
        lines.append(f"---\n⚡ **今日最值得试：{try_today['name']}** — {try_today.get('tip', '')}")
    return "\n".join(lines)


def push_wechat(doc: dict[str, Any]) -> None:
    site_url = os.environ.get("SITE_URL", "").strip()
    pushplus_token = os.environ.get("PUSHPLUS_TOKEN", "").strip()
    serverchan_key = os.environ.get("SERVERCHAN_KEY", "").strip()
    title = f"☀️ AI 速刷({doc['date']})：{doc['daily_vibe'][:28]}"

    pushed = False

    if pushplus_token:
        payload = json.dumps({
            "token": pushplus_token,
            "title": title,
            "content": build_wechat_html(doc, site_url),
            "template": "html",
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://www.pushplus.plus/send",
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
            method="POST",
        )
        try:
            ctx = ssl.create_default_context()
            with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
                res = json.loads(resp.read().decode("utf-8"))
                print(f"[info] PushPlus response: {res}")
                pushed = True
        except Exception as e:
            print(f"[error] PushPlus failed: {e}", file=sys.stderr)

    if serverchan_key:
        data = urllib.parse.urlencode({
            "title": title,
            "desp": build_wechat_markdown(doc, site_url),
        }).encode("utf-8")
        req = urllib.request.Request(
            f"https://sctapi.ftqq.com/{serverchan_key}.send",
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": USER_AGENT},
            method="POST",
        )
        try:
            ctx = ssl.create_default_context()
            with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
                res = json.loads(resp.read().decode("utf-8"))
                print(f"[info] ServerChan response: {res}")
                pushed = True
        except Exception as e:
            print(f"[error] ServerChan failed: {e}", file=sys.stderr)

    if not pushed:
        print("[info] No WeChat push token configured (PUSHPLUS_TOKEN / SERVERCHAN_KEY). Skipping push.")
    else:
        record_sent_history(doc)


def is_today_done_remotely(today_str: str) -> bool:
    site_url = os.environ.get("SITE_URL", "").strip().rstrip("/")
    if not site_url:
        return False
    try:
        raw = http_get(f"{site_url}/data/latest.json?t={int(time.time())}", timeout=10)
        data = json.loads(raw.decode("utf-8"))
        return data.get("date") == today_str
    except Exception:
        return False


def main() -> None:
    load_env(ROOT_DIR / ".env")
    args = set(sys.argv[1:])
    now_bjt = datetime.now(BJT)
    today_str = now_bjt.strftime("%Y-%m-%d")

    if "--skip-if-today-done" in args:
        if (DATA_DIR / f"{today_str}.json").exists() or is_today_done_remotely(today_str):
            print(f"[info] Briefing for {today_str} already generated. Skipping duplicate run.")
            return

    if "--push-only" in args:
        latest_path = DATA_DIR / "latest.json"
        if not latest_path.exists():
            raise RuntimeError(f"Cannot --push-only: {latest_path} does not exist.")
        doc = json.loads(latest_path.read_text(encoding="utf-8"))
        push_wechat(doc)
        return

    history = load_recent_history(today_str)
    raw_items = collect_raw_news(history)
    if not raw_items:
        raise RuntimeError("No fresh AI news items fetched from any source.")

    if "--dry-run" in args:
        print(f"[dry-run] Top 10 fresh items passing 4-layer dedup:")
        for i, it in enumerate(raw_items[:10], 1):
            print(f"  {i}. [{it['source']}] {it['title']} -> {it['url']}")
        return

    result = call_llm(raw_items, today_str, history["recent_titles"], history["recent_try_names"])
    doc = save_outputs(result, now_bjt)
    if "--no-push" not in args:
        push_wechat(doc)
    else:
        # Also record into sent_history before git commit in CI/runner workflows
        record_sent_history(doc)


if __name__ == "__main__":
    main()
