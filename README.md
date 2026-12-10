# 🔥 Kagaribi



**Kagaribi** 是独立于播放器的番剧采集源健康度验证探针与纯净订阅源自动构建器，每 6 小时自动检测 [Predidit/KazumiRules](https://github.com/Predidit/KazumiRules) 规则存活性（兼容旧式 `api 1-8` XPath 规则与新式 `api 8-10` JSON API 规则），并在 `gh-pages` 自动发布：

1. **一键纯净可用订阅源**（`index.json` + 存活 `<name>.json`，直接填入 Kazumi 自定义规则仓库地址免手动删死源）
2. **健康度榜单**（`report.json` / `report.md`）
3. **失效规则三级故障归因与上游 PR 补丁包**（`diagnostics.md` + `patches/*.patch`）

---

## 一键订阅地址（Kazumi 自定义规则仓库）

在 Kazumi **设置 -> 规则管理 -> 自定义规则仓库地址** 填入以下任一地址即可自动拉取经探测验证的纯净源：

| 订阅通道 | 收录策略 | GitHub Pages 地址 | GitHub Raw 镜像地址 |
| :--- | :--- | :--- | :--- |
| **默认纯净全量**（推荐） | 全部实测 `🟢 healthy` 源（含复活旧源，零验证码死源） | `https://siiverash.github.io/Kagaribi/` | `https://raw.githubusercontent.com/SiIverAsh/Kagaribi/gh-pages/` |
| **严格现役子集** | 仅限上游 `index.json` 未弃用且 `🟢 healthy` 的源 | `https://siiverash.github.io/Kagaribi/active/` | `https://raw.githubusercontent.com/SiIverAsh/Kagaribi/gh-pages/active/` |
| **含验证码扩展集** | `🟢 healthy` + 启用 `antiCrawler` 验证码保护的现役源 | `https://siiverash.github.io/Kagaribi/with-captcha/` | `https://raw.githubusercontent.com/SiIverAsh/Kagaribi/gh-pages/with-captcha/` |

---

## 四级探针架构

前级失败或跳过时，后级自动标记为 `skipped`：

| 级别 | 名称 | 验证内容 | 技术栈 | 默认开关 |
| :--- | :--- | :--- | :--- | :---: |
| **L1** | `reachable` | `baseURL` DNS + TLS + `HTTP < 400`，且非 `<2KB` 域名停放页（`parked_domain`） | `httpx[http2]` | 开启 |
| **L2** | `search` | 多长青番剧关键词（海贼王 / EVA / 火影忍者）并集检索，至少命中 1 条非空标题与合法详情地址 | `httpx` + `lxml` / `jsonpath-ng` | 开启 |
| **L3** | `chapter` | 访问首条详情页或章节 API，解析出 `≥1` 条播放线路且线路内 `≥1` 集 | `httpx` + `lxml` / `jsonpath-ng` | 开启 |
| **L4** | `playable` | Headless 浏览器打开首集页面，仅拦截嗅探 `.m3u8` / `.mp4` 请求并立即中止下载 | `playwright`（可选） | `--deep` 开启 |

## 榜单状态说明

| 标识 | 状态 | 判定口径 |
| :---: | :--- | :--- |
| 🟢 | `healthy` | L1 + L2 + L3 全部通过（开启 `--deep` 时需 L4 同步通过） |
| 🟡 | `degraded` | 站点 L1 可达但 L2/L3 规则失效待修，或启用验证码保护（`antiCrawlerConfig.enabled=true` 自动标 `skipped`） |
| 🔴 | `dead` | L1 不可达（DNS 失效、TLS 握手失败、`HTTP ≥ 400`、超时或命中域名停放页） |

---

## 快速使用

### 1. 安装依赖

```powershell
uv sync
```

如需启用 `--deep`（L4 播放页嗅探）：

```powershell
uv sync --extra deep
uv run playwright install chromium
```

### 2. 运行探测与发布构建

```powershell
# 直接探测本地 KazumiRules 目录（默认产出 report.json 与 report.md）
uv run kagaribi probe --rules /tmp/kazumi-rules

# 一站式探测 + 产出纯净订阅源 + 失效规则归因与上游 .patch 补丁包
uv run kagaribi probe `
  --rules /tmp/kazumi-rules `
  --out dist_pages/report.json `
  --md dist_pages/report.md `
  --publish-dir dist_pages `
  --publish-variants `
  --diagnostics-dir dist_pages

# 基于已有 report.json 离线秒级重构建纯净订阅源与补丁包（无需重新联网探测）
uv run kagaribi build `
  --rules /tmp/kazumi-rules `
  --report dist_pages/report.json `
  --publish-dir dist_pages `
  --publish-variants `
  --diagnostics-dir dist_pages

# 直接传入 Git 仓库 URL 自动浅克隆并探测
uv run kagaribi probe --rules https://github.com/Predidit/KazumiRules --out report.json

# 仅探测单个采集源 / 开启 L4 深度直链嗅探
uv run kagaribi probe --rules /tmp/kazumi-rules --only LMM --deep
```

Windows PowerShell 下亦可直接通过项目虚拟环境调用：

```powershell
.\.venv\Scripts\python.exe -m kagaribi.cli probe --rules C:\tmp\kazumi-rules --out dist_pages\report.json --publish-dir dist_pages --diagnostics-dir dist_pages
```

### 3. 失效规则三级故障归因与上游补丁

`--diagnostics-dir` 自动将 `🟡 degraded` 与现役 `🔴 dead` 规则归因并生成遵循 `Predidit/KazumiRules` 贡献规范（仅修改 `<name>.json`、不手改 `index.json`）的 Git 补丁：

| 归因分类 | 判定特征 | 自动产物 |
| :--- | :--- | :--- |
| `domain_redirect`（域名跳转换皮） | L1/L2 跳转至新域名且未被其他健康规则覆盖 | `patches/domain-redirects.patch`（自动替换 `baseURL`/`searchURL` 等域名并递增版本号） |
| `anti_crawler`（反爬验证码拦截） | 已声明 `antiCrawlerConfig` 或命中 Cloudflare/验证码挑战（401/403/429） | 保留至 `/with-captcha/` 通道或提示补充 `antiCrawlerConfig` |
| `selector_broken`（选择器/接口失效） | 同域名可达但搜索路由 404、前端 SPA 空壳或 XPath/JSONPath 失效 | 精确定位失效层级（`searchList` / `chapterRoads` / `chapterResult` / API Path）与同站替代源 |
| `active_dead`（现役硬失联） | 上游未弃用源发生 `404`/`410`/DNS 失效/域名停放 | `patches/deprecate-dead-active.patch`（置顶插入 `"deprecated": true`） |
| `healthy_revivable`（存活旧源） | 上游标为 `deprecated: true` 但实测 L1-L3 全通 | 自动收入纯净订阅源，并生成 `patches/revive-healthy-deprecated.patch` |

### 4. 运行单元测试

全部测试基于 `pytest` + `respx` 本地 Mock，零外网依赖：

```powershell
uv run pytest -v
```

---

## 探测边界与礼貌策略

- **只读验证**：仅校验规则解析链路是否畅通；**不下载视频流、不绕过验证码、不存储任何受版权保护的媒体内容**。
- **站点友好**：默认全局并发 `8`、单域名并发上限 `2`，请求间附带随机 Jitter，单源超时 `20s` 且仅对瞬态网络错误重试 1 次。
- **UA 策略**：优先使用规则内声明的 `userAgent` 与 `referer`，缺省回退至桌面端 Chrome UA。

