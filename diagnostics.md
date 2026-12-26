# 🩺 Kagaribi 失效规则故障归因与上游补丁建议

- **生成时间**：`2026-12-26T21:24:09Z` | **生成补丁数**：`16`（遵循 `Predidit/KazumiRules` 仅改 `<name>.json`、不手改 `index.json` 规范）

## 一、归因统计总览

| 分类 | 标识 | 数量 | 处理策略 |
| :--- | :--- | ---: | :--- |
| 域名跳转换皮 | `domain_redirect` | 4 | 自动产出新域名替换候选 diff（新域名已被其他健康规则覆盖的除外） |
| 反爬验证码拦截 | `anti_crawler` | 4 | 已标 `antiCrawler` 的保留至 `/with-captcha/`；未标的建议补齐验证码配置 |
| 选择器/接口失效 | `selector_broken` | 16 | 按 L2 搜索路由 / SPA 空壳 / XPath / JSONPath 定向修复或退役 |
| 现役源失联 | `active_dead` | 3 | 确认硬失联（404/DNS/停放）自动产出 `deprecated: true` 清理补丁 |
| 存活旧源可复活 | `healthy_revivable` | 13 | 实测 L1-L3 全通，已自动收入纯净订阅源并产出移除 `deprecated` 补丁 |

## 二、分源诊断明细

| 状态 | 源名称 | 现役 | 归因分类 | 子类 | 诊断结论 | 修复/清理建议 |
| :---: | :--- | :---: | :--- | :--- | :--- | :--- |
| 🟢 | `omofun` | 弃用 | `healthy` | `healthy_revivable` | 命中「海贼王」(1线路/5集)，虽标 deprecated 但实测可用 | 已自动收入纯净订阅源；可向上游提交移除 deprecated: true 的复活 PR |
| 🟢 | `yishijie` | 弃用 | `healthy` | `healthy_revivable` | 命中「海贼王」(1线路/1018集)，虽标 deprecated 但实测可用 | 已自动收入纯净订阅源；可向上游提交移除 deprecated: true 的复活 PR |
| 🟢 | `blbl` | 弃用 | `healthy` | `healthy_revivable` | 命中「海贼王」(3线路/6集)，虽标 deprecated 但实测可用 | 已自动收入纯净订阅源；可向上游提交移除 deprecated: true 的复活 PR |
| 🟢 | `FQDM` | 弃用 | `healthy` | `healthy_revivable` | 命中「海贼王」(4线路/8集)，虽标 deprecated 但实测可用 | 已自动收入纯净订阅源；可向上游提交移除 deprecated: true 的复活 PR |
| 🟢 | `MXdm` | 弃用 | `healthy` | `healthy_revivable` | 命中「海贼王」(4线路/4721集)，虽标 deprecated 但实测可用 | 已自动收入纯净订阅源；可向上游提交移除 deprecated: true 的复活 PR |
| 🟢 | `WYDM` | 弃用 | `healthy` | `healthy_revivable` | 命中「海贼王」(1线路/2集)，虽标 deprecated 但实测可用 | 已自动收入纯净订阅源；可向上游提交移除 deprecated: true 的复活 PR |
| 🟢 | `akianime` | 弃用 | `healthy` | `healthy_revivable` | 命中「海贼王」(2线路/2360集)，虽标 deprecated 但实测可用 | 已自动收入纯净订阅源；可向上游提交移除 deprecated: true 的复活 PR |
| 🟢 | `aafun` | 弃用 | `healthy` | `healthy_revivable` | 命中「海贼王」(1线路/12集)，虽标 deprecated 但实测可用 | 已自动收入纯净订阅源；可向上游提交移除 deprecated: true 的复活 PR |
| 🟢 | `mgnacg` | 弃用 | `healthy` | `healthy_revivable` | 命中「海贼王」(1线路/1集)，虽标 deprecated 但实测可用 | 已自动收入纯净订阅源；可向上游提交移除 deprecated: true 的复活 PR |
| 🟢 | `sorani` | 弃用 | `healthy` | `healthy_revivable` | 命中「海贼王」(1线路/5集)，虽标 deprecated 但实测可用 | 已自动收入纯净订阅源；可向上游提交移除 deprecated: true 的复活 PR |
| 🟢 | `milimili` | 弃用 | `healthy` | `healthy_revivable` | 命中「海贼王」(1线路/1集)，虽标 deprecated 但实测可用 | 已自动收入纯净订阅源；可向上游提交移除 deprecated: true 的复活 PR |
| 🟢 | `fcdm` | 弃用 | `healthy` | `healthy_revivable` | 命中「海贼王」(4线路/3768集)，虽标 deprecated 但实测可用 | 已自动收入纯净订阅源；可向上游提交移除 deprecated: true 的复活 PR |
| 🟢 | `xfdmnext` | 弃用 | `healthy` | `healthy_revivable` | 命中「海贼王」(1线路/1113集)，虽标 deprecated 但实测可用 | 已自动收入纯净订阅源；可向上游提交移除 deprecated: true 的复活 PR |
| 🟡 | `mifun` | 是 | `selector_broken` | `xpath_chapter_broken` | [选择器失效] L2 正常，L3 章节线路解析失败 (no_chapter_roads) | 检查详情页 https://ios.mifun.org/voddetail/19853/ 的 chapterRoads 与 chapterResult XPath |
| 🟡 | `baimao` | 弃用 | `domain_redirect` | `domain_migrated` | [域名跳转] https://www.baimaodm.com -> https://www.bmddm.com | 替换 baseURL / searchURL 中旧域名为 `https://www.bmddm.com` 后重测选择器 |
| 🟡 | `xigua` | 弃用 | `selector_broken` | `xpath_chapter_broken` | [选择器失效] L2 正常，L3 章节线路解析失败 (no_chapter_roads) | 检查详情页 https://cn.xgcartoon.com/detail/hanghaiwang-weitianrongyilang__L6xell 的 chapterRoads 与 chapterResult XPath |
| 🟡 | `LMM` | 是 | `anti_crawler` | `declared_anti_crawler` | [反爬拦截] 已声明 antiCrawler 验证码保护，探针礼貌跳过 | Kazumi 客户端可通过内置 WebView 过验证；如需使用可订阅 /with-captcha/ 通道 |
| 🟡 | `mutefun` | 是 | `anti_crawler` | `declared_anti_crawler` | [反爬拦截] 已声明 antiCrawler 验证码保护，探针礼貌跳过 | Kazumi 客户端可通过内置 WebView 过验证；如需使用可订阅 /with-captcha/ 通道 |
| 🟡 | `xfdm` | 弃用 | `domain_redirect` | `redirected_to_covered_domain` | [域名跳转] https://anime.xifanacg.com -> https://next.xifanacg.com（同时开启验证码保护）（新域名已由 `xfdmnext` 🟢 覆盖） | 新域名已由健康规则 `xfdmnext` 覆盖，保持弃用即可 |
| 🟡 | `bobodm` | 弃用 | `selector_broken` | `xpath_search_broken` | [选择器失效] L2 XPath 搜索解析失败 (empty_search_results) | 核对搜索结果页 DOM，更新 searchList / searchName / searchResult XPath |
| 🟡 | `moefan` | 弃用 | `selector_broken` | `spa_or_stub_page` | [选择器失效] 首页仅 475B 疑似前端 SPA/中转壳，XPath 检索为空 | 静态 HTML 无结果节点，建议改用 searchMode='api' (api 8+) 或标记弃用 |
| 🟡 | `kimani` | 弃用 | `selector_broken` | `spa_or_stub_page` | [选择器失效] 首页仅 114B 疑似前端 SPA/中转壳，XPath 检索为空 | 静态 HTML 无结果节点，建议改用 searchMode='api' (api 8+) 或标记弃用 |
| 🟡 | `mitang` | 弃用 | `selector_broken` | `spa_or_stub_page` | [选择器失效] 首页仅 475B 疑似前端 SPA/中转壳，XPath 检索为空 | 静态 HTML 无结果节点，建议改用 searchMode='api' (api 8+) 或标记弃用 |
| 🟡 | `pekolove` | 弃用 | `selector_broken` | `spa_or_stub_page` | [选择器失效] 首页仅 1126B 疑似前端 SPA/中转壳，XPath 检索为空 | 静态 HTML 无结果节点，建议改用 searchMode='api' (api 8+) 或标记弃用 |
| 🟡 | `mengfan` | 弃用 | `selector_broken` | `spa_or_stub_page` | [选择器失效] 首页仅 473B 疑似前端 SPA/中转壳，XPath 检索为空 | 静态 HTML 无结果节点，建议改用 searchMode='api' (api 8+) 或标记弃用 |
| 🟡 | `IF` | 弃用 | `selector_broken` | `spa_or_stub_page` | [选择器失效] 首页仅 475B 疑似前端 SPA/中转壳，XPath 检索为空 | 静态 HTML 无结果节点，建议改用 searchMode='api' (api 8+) 或标记弃用 |
| 🟡 | `HZDM` | 弃用 | `selector_broken` | `search_endpoint_broken` | [选择器失效] L2 搜索接口返回 http_404 | 抓包核对最新搜索 URL / 请求方式（当前返回 http_404） |
| 🟡 | `xiaobao` | 弃用 | `selector_broken` | `search_endpoint_broken` | [选择器失效] L2 搜索接口返回 http_404 | 抓包核对最新搜索 URL / 请求方式（当前返回 http_404） |
| 🟡 | `yinghua` | 弃用 | `selector_broken` | `search_endpoint_broken` | [选择器失效] L2 搜索接口返回 http_404 | 抓包核对最新搜索 URL / 请求方式（当前返回 http_404） |
| 🟡 | `huazidm` | 弃用 | `selector_broken` | `api_search_broken` | [选择器失效] L2 JSON 搜索解析失败 (empty_search_results) | 核对 searchApiConfig 的 listPath / namePath / sourcePath 与最新接口返回 JSON |
| 🟡 | `gugu3` | 弃用 | `domain_redirect` | `domain_migrated` | [域名跳转] https://www.gugu3.com -> https://animex.wang | 替换 baseURL / searchURL 中旧域名为 `https://animex.wang` 后重测选择器 |
| 🟡 | `libvio` | 弃用 | `selector_broken` | `search_endpoint_broken` | [选择器失效] L2 搜索接口返回 http_404 | 抓包核对最新搜索 URL / 请求方式（当前返回 http_404） |
| 🟡 | `bnl` | 弃用 | `selector_broken` | `search_endpoint_broken` | [选择器失效] L2 搜索接口返回 http_error | 抓包核对最新搜索 URL / 请求方式（当前返回 http_error） |
| 🟡 | `skr` | 弃用 | `anti_crawler` | `l2_waf_challenge:人机验证` | [反爬拦截] 触发站点风控或验证码挑战 (l2_waf_challenge:人机验证) | 建议在规则中配置 antiCrawlerConfig.enabled=true 或补充合规 Referer / User-Agent |
| 🟡 | `BF` | 弃用 | `selector_broken` | `search_endpoint_broken` | [选择器失效] L2 搜索接口返回 http_404 | 抓包核对最新搜索 URL / 请求方式（当前返回 http_404） |
| 🟡 | `MT` | 弃用 | `domain_redirect` | `domain_migrated` | [域名跳转] https://www.mutean.com -> https://www.mutefun.tv | 替换 baseURL / searchURL 中旧域名为 `https://www.mutefun.tv` 后重测选择器 |
| 🟡 | `ciyuancheng` | 弃用 | `anti_crawler` | `declared_anti_crawler` | [反爬拦截] 已声明 antiCrawler 验证码保护，探针礼貌跳过 | Kazumi 客户端可通过内置 WebView 过验证；如需使用可订阅 /with-captcha/ 通道 |
| 🔴 | `zakoway` | 是 | `active_dead` | `l1_waf_or_geo_http_403` | [现役受阻] L1 返回 http_403, cf-mitigated:challenge（疑似机房 IP 封禁或反爬墙） | 海外 Action 节点访问返回 403/503，建议人工在住宅网络复核后再决定补 antiCrawler 或标记弃用 |
| 🔴 | `dalvdm` | 是 | `active_dead` | `l1_waf_or_geo_http_403` | [现役受阻] L1 返回 http_403, Attention Required! \| Cloudflare（疑似机房 IP 封禁或反爬墙） | 海外 Action 节点访问返回 403/503，建议人工在住宅网络复核后再决定补 antiCrawler 或标记弃用 |
| 🔴 | `AGE` | 是 | `active_dead` | `l1_waf_or_geo_http_403` | [现役受阻] L1 返回 http_403, Attention Required! \| Cloudflare（疑似机房 IP 封禁或反爬墙） | 海外 Action 节点访问返回 403/503，建议人工在住宅网络复核后再决定补 antiCrawler 或标记弃用 |

## 三、可提交上游 `Predidit/KazumiRules` 的 Diff 补丁

> 在 `KazumiRules` 仓库根目录可直接执行：`git apply patches/<patch-file>.patch`

<details><summary><code>omofun.json</code> — revive_healthy (命中「海贼王」(1线路/5集)，虽标 deprecated 但实测可用)</summary>

```diff
diff --git a/omofun.json b/omofun.json
--- a/omofun.json
+++ b/omofun.json
@@ -1,5 +1,4 @@
 {
-  "deprecated": true,
   "api": "5",
   "type": "anime",
   "name": "omofun",
```

</details>

<details><summary><code>yishijie.json</code> — revive_healthy (命中「海贼王」(1线路/1018集)，虽标 deprecated 但实测可用)</summary>

```diff
diff --git a/yishijie.json b/yishijie.json
--- a/yishijie.json
+++ b/yishijie.json
@@ -1,5 +1,4 @@
 {
-  "deprecated": true,
   "api": "4",
   "type": "anime",
   "name": "yishijie",
@@ -9,7 +8,7 @@
   "useNativePlayer": true,
   "userAgent": "",
   "baseURL": "https://www.dmmiku.com/",
-  "searchURL":"https://www.dmmiku.com/index.php/vod/search.html?wd=@keyword&submit=",
+  "searchURL": "https://www.dmmiku.com/index.php/vod/search.html?wd=@keyword&submit=",
   "searchList": "//div[2]/div[2]/div[1]/ul//li",
   "searchName": "//div[2]/h4/a",
   "searchResult": "//div[2]/div/a",
```

</details>

<details><summary><code>blbl.json</code> — revive_healthy (命中「海贼王」(3线路/6集)，虽标 deprecated 但实测可用)</summary>

```diff
diff --git a/blbl.json b/blbl.json
--- a/blbl.json
+++ b/blbl.json
@@ -1,5 +1,4 @@
 {
-    "deprecated": true,
     "api": "1",
     "type": "anime",
     "name": "blbl",
```

</details>

<details><summary><code>FQDM.json</code> — revive_healthy (命中「海贼王」(4线路/8集)，虽标 deprecated 但实测可用)</summary>

```diff
diff --git a/FQDM.json b/FQDM.json
--- a/FQDM.json
+++ b/FQDM.json
@@ -1,5 +1,4 @@
 {
-  "deprecated": true,
   "api": "7",
   "type": "anime",
   "name": "FQDM",
```

</details>

<details><summary><code>MXdm.json</code> — revive_healthy (命中「海贼王」(4线路/4721集)，虽标 deprecated 但实测可用)</summary>

```diff
diff --git a/MXdm.json b/MXdm.json
--- a/MXdm.json
+++ b/MXdm.json
@@ -1,5 +1,4 @@
 {
-  "deprecated": true,
   "api": "5",
   "type": "anime",
   "name": "MXdm",
```

</details>

<details><summary><code>WYDM.json</code> — revive_healthy (命中「海贼王」(1线路/2集)，虽标 deprecated 但实测可用)</summary>

```diff
diff --git a/WYDM.json b/WYDM.json
--- a/WYDM.json
+++ b/WYDM.json
@@ -1,6 +1,4 @@
-
 {
-    "deprecated": true,
     "api": "4",
     "type": "anime",
     "name": "WYDM",
@@ -10,7 +8,7 @@
     "useNativePlayer": true,
     "userAgent": "",
     "baseURL": "https://www.vdm5.com/",
-    "searchURL":"https://www.vdm5.com/search_-------------.html?wd=@keyword",
+    "searchURL": "https://www.vdm5.com/search_-------------.html?wd=@keyword",
     "searchList": "//div[1]/div/div[1]/div/div/div[2]/ul/li",
     "searchName": "//div[2]/h3/a",
     "searchResult": "//div[2]/h3/a",
```

</details>

<details><summary><code>akianime.json</code> — revive_healthy (命中「海贼王」(2线路/2360集)，虽标 deprecated 但实测可用)</summary>

```diff
diff --git a/akianime.json b/akianime.json
--- a/akianime.json
+++ b/akianime.json
@@ -1,5 +1,4 @@
 {
-    "deprecated": true,
     "api": "4",
     "type": "anime",
     "name": "akianime",
```

</details>

<details><summary><code>aafun.json</code> — revive_healthy (命中「海贼王」(1线路/12集)，虽标 deprecated 但实测可用)</summary>

```diff
diff --git a/aafun.json b/aafun.json
--- a/aafun.json
+++ b/aafun.json
@@ -1,5 +1,4 @@
 {
-    "deprecated": true,
     "api": "4",
     "type": "anime",
     "name": "aafun",
```

</details>

<details><summary><code>mgnacg.json</code> — revive_healthy (命中「海贼王」(1线路/1集)，虽标 deprecated 但实测可用)</summary>

```diff
diff --git a/mgnacg.json b/mgnacg.json
--- a/mgnacg.json
+++ b/mgnacg.json
@@ -1,5 +1,4 @@
 {
-  "deprecated": true,
   "api": "9",
   "type": "anime",
   "name": "mgnacg",
```

</details>

<details><summary><code>sorani.json</code> — revive_healthy (命中「海贼王」(1线路/5集)，虽标 deprecated 但实测可用)</summary>

```diff
diff --git a/sorani.json b/sorani.json
--- a/sorani.json
+++ b/sorani.json
@@ -1,5 +1,4 @@
 {
-  "deprecated": true,
   "api": "8",
   "type": "anime",
   "name": "sorani",
```

</details>

<details><summary><code>milimili.json</code> — revive_healthy (命中「海贼王」(1线路/1集)，虽标 deprecated 但实测可用)</summary>

```diff
diff --git a/milimili.json b/milimili.json
--- a/milimili.json
+++ b/milimili.json
@@ -1,5 +1,4 @@
 {
-  "deprecated": true,
   "api": "8",
   "name": "milimili",
   "version": "1.0",
```

</details>

<details><summary><code>fcdm.json</code> — revive_healthy (命中「海贼王」(4线路/3768集)，虽标 deprecated 但实测可用)</summary>

```diff
diff --git a/fcdm.json b/fcdm.json
--- a/fcdm.json
+++ b/fcdm.json
@@ -1,5 +1,4 @@
 {
-  "deprecated": true,
   "api": "6",
   "type": "anime",
   "name": "fcdm",
```

</details>

<details><summary><code>xfdmnext.json</code> — revive_healthy (命中「海贼王」(1线路/1113集)，虽标 deprecated 但实测可用)</summary>

```diff
diff --git a/xfdmnext.json b/xfdmnext.json
--- a/xfdmnext.json
+++ b/xfdmnext.json
@@ -1,5 +1,4 @@
 {
-  "deprecated": true,
   "api": "8",
   "type": "anime",
   "name": "xfdmnext",
```

</details>

<details><summary><code>baimao.json</code> — domain_redirect ([域名跳转] https://www.baimaodm.com -> https://www.bmddm.com)</summary>

```diff
diff --git a/baimao.json b/baimao.json
--- a/baimao.json
+++ b/baimao.json
@@ -3,14 +3,14 @@
     "api": "5",
     "type": "anime",
     "name": "baimao",
-    "version": "1.0",
+    "version": "1.1",
     "muliSources": true,
     "useWebview": true,
     "useNativePlayer": true,
     "userAgent": "",
     "adBlocker": true,
-    "baseURL": "https://www.baimaodm.com/",
-    "searchURL":"https://www.baimaodm.com/s_all?ex=1&kw=@keyword",
+    "baseURL": "https://www.bmddm.com/",
+    "searchURL": "https://www.bmddm.com/s_all?ex=1&kw=@keyword",
     "searchList": "//div[4]/div[2]/div[1]/ul/li",
     "searchName": "//h2/a",
     "searchResult": "//h2/a",
```

</details>

<details><summary><code>gugu3.json</code> — domain_redirect ([域名跳转] https://www.gugu3.com -> https://animex.wang)</summary>

```diff
diff --git a/gugu3.json b/gugu3.json
--- a/gugu3.json
+++ b/gugu3.json
@@ -3,15 +3,15 @@
     "api": "5",
     "type": "anime",
     "name": "gugu3",
-    "version": "1.3",
+    "version": "1.4",
     "muliSources": true,
     "useWebview": true,
     "useNativePlayer": true,
     "useLegacyParser": false,
     "userAgent": "",
     "adBlocker": true,
-    "baseURL": "https://www.gugu3.com/",
-    "searchURL": "https://www.gugu3.com/index.php/vod/search.html?wd=@keyword",
+    "baseURL": "https://animex.wang/",
+    "searchURL": "https://animex.wang/index.php/vod/search.html?wd=@keyword",
     "searchList": "//div[@class='public-list-box search-box flex rel']",
     "searchName": "//div[3]/div[1]/div[1]",
     "searchResult": "//div[3]/div[2]/a[1]",
```

</details>

<details><summary><code>MT.json</code> — domain_redirect ([域名跳转] https://www.mutean.com -> https://www.mutefun.tv)</summary>

```diff
diff --git a/MT.json b/MT.json
--- a/MT.json
+++ b/MT.json
@@ -3,13 +3,13 @@
     "api": "1",
     "type": "anime",
     "name": "MT",
-    "version": "1.0",
+    "version": "1.1",
     "muliSources": true,
     "useWebview": true,
     "useNativePlayer": true,
     "userAgent": "",
-    "baseURL": "https://www.mutean.com/",
-    "searchURL": "https://www.mutean.com/vodsearch/-------------.html?wd=@keyword",
+    "baseURL": "https://www.mutefun.tv/",
+    "searchURL": "https://www.mutefun.tv/vodsearch/-------------.html?wd=@keyword",
     "searchList": "//div[1]/div[3]/div/div/div[3]/div//div",
     "searchName": "//div[2]/div[1]/a/strong",
     "searchResult": "//div[3]/a[2]",
```

</details>
