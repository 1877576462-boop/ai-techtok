# AI 晨间速刷（AI TechTok）

每天北京时间 **10:00** 自动抓取全球一手 AI 技术动态，由大模型改写成「15 秒看懂、带生活类比」的抖音式竖屏卡片，并自动推送微信通知 + 直达刷卡链接。

## 核心特性
- **0 额外抓取费用**：自动聚合 Hacker News、Hugging Face Daily Papers、GitHub AI 热榜、OpenAI / Hugging Face / TechCrunch / The Verge / Simon Willison 等一手信源。
- **像刷抖音一样看技术**：竖屏全屏上下滑动切换、语音朗读 + 自动连播、一键收藏、往期回顾。
- **微信 10:00 准时推送**：支持 PushPlus 或 Server酱，点开微信消息里的按钮直接进入刷卡页。
- **全云端自动运行**：托管在 GitHub Actions + GitHub Pages，电脑关机也准时推送。

## 本地运行
1. 复制 `.env.example` 为 `.env` 并填好配置。
2. 运行生成脚本：
   ```bash
   python3 scripts/generate.py
   ```
3. 本地预览刷卡网页：
   ```bash
   python3 -m http.server 8000 --directory docs
   ```
   浏览器打开 `http://localhost:8000` 即可体验。

## GitHub Secrets 配置（云端自动运行）
在仓库 **Settings → Secrets and variables → Actions** 中添加以下 Secrets：
- `OPENAI_BASE_URL`: 你的中转站地址（如 `https://api.aixluv.com/v1`）
- `OPENAI_API_KEY`: 你的中转站 API Key
- `OPENAI_MODEL`: 模型名（如 `gpt-6.3-astra`）
- `SITE_URL`: GitHub Pages 网址（如 `https://你的用户名.github.io/ai-techtok/`）
- `PUSHPLUS_TOKEN` 或 `SERVERCHAN_KEY`: 微信推送 Token（二选一即可）

并在 **Settings → Pages** 中将 Source 设为 **Deploy from a branch** → 分支选 `main`，目录选 `/docs`。
