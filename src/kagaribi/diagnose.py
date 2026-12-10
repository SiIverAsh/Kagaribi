"""Fault attribution for degraded/dead Kazumi rules and upstream PR diff generator."""

from __future__ import annotations

import difflib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Literal
from urllib.parse import urlsplit

from kagaribi.probe import SourceProbeReport, sort_reports
from kagaribi.schema import KazumiRule

DiagnosisCategory = Literal[
    "healthy",
    "domain_redirect",
    "anti_crawler",
    "selector_broken",
    "active_dead",
    "deprecated_dead",
]

CATEGORY_LABELS: dict[DiagnosisCategory, str] = {
    "healthy": "正常可用",
    "domain_redirect": "域名跳转换皮",
    "anti_crawler": "反爬验证码拦截",
    "selector_broken": "选择器/接口失效",
    "active_dead": "现役源失联",
    "deprecated_dead": "历史弃用失联",
}

HARD_DEAD_L1_REASONS: frozenset[str] = frozenset(
    {
        "parked_domain",
        "dns_error",
        "http_404",
        "http_410",
        "tls_error",
        "connect_error",
        "timeout",
    }
)


@dataclass(slots=True)
class RuleDiagnosis:
    """Structured fault attribution and upstream patch recommendation for a single rule."""

    name: str
    badge: str
    deprecated: bool
    listed_in_index: bool
    category: DiagnosisCategory
    sub_reason: str
    summary: str
    recommendation: str = ""
    superseded_by: str = ""
    old_origin: str = ""
    new_origin: str = ""
    patch_kind: Literal["none", "domain_redirect", "deprecate_dead", "revive_healthy"] = "none"
    patch_diff: str = ""

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "name": self.name,
            "badge": self.badge,
            "deprecated": self.deprecated,
            "listed_in_index": self.listed_in_index,
            "category": self.category,
            "category_label": CATEGORY_LABELS[self.category],
            "sub_reason": self.sub_reason,
            "summary": self.summary,
            "recommendation": self.recommendation,
        }
        if self.superseded_by:
            data["superseded_by"] = self.superseded_by
        if self.old_origin:
            data["old_origin"] = self.old_origin
        if self.new_origin:
            data["new_origin"] = self.new_origin
        if self.patch_kind != "none":
            data["patch_kind"] = self.patch_kind
        if self.patch_diff:
            data["patch_diff"] = self.patch_diff
        return data


@dataclass(slots=True)
class DiagnosticsBundle:
    """Full diagnostics output across all probed sources plus git-applyable patch files."""

    generated_at: str
    counts: dict[str, int]
    diagnoses: list[RuleDiagnosis] = field(default_factory=list)
    patch_files: dict[str, Path] = field(default_factory=dict)
    json_path: Path | None = None
    md_path: Path | None = None


def _strip_www(host: str) -> str:
    lowered = host.lower().strip(".")
    return lowered[4:] if lowered.startswith("www.") else lowered


def _extract_origin_and_host(raw_url: str) -> tuple[str, str]:
    if not raw_url or not raw_url.strip():
        return "", ""
    parts = urlsplit(raw_url.strip())
    host = (parts.hostname or "").lower()
    if not host:
        return "", ""
    scheme = (parts.scheme or "https").lower()
    port = parts.port
    if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        netloc = f"{host}:{port}"
    else:
        netloc = host
    return f"{scheme}://{netloc}", host


def detect_domain_redirect(configured_base_url: str, final_url: str) -> tuple[bool, str, str]:
    """Check whether final_url redirected to a distinct domain/subdomain host."""
    old_origin, old_host = _extract_origin_and_host(configured_base_url)
    new_origin, new_host = _extract_origin_and_host(final_url)
    if not old_host or not new_host:
        return False, "", ""
    if old_host == new_host or _strip_www(old_host) == _strip_www(new_host):
        return False, old_origin, new_origin
    return True, old_origin, new_origin


def _detect_indent(raw_json_text: str) -> int:
    for line in raw_json_text.splitlines():
        match = re.match(r'^(\s+)"', line)
        if match:
            spaces = len(match.group(1).expandtabs(4))
            if spaces in (2, 4):
                return spaces
    return 4


def _bump_version_str(version: str) -> str:
    stripped = version.strip()
    match = re.match(r"^(\d+)\.(\d+)(.*)$", stripped)
    if match:
        major, minor, rest = match.groups()
        return f"{major}.{int(minor) + 1}{rest}"
    if stripped.isdigit():
        return f"{stripped}.1"
    return f"{stripped}.1" if stripped else "1.1"


def _replace_origin_in_obj(obj: Any, old_host: str, new_origin: str) -> Any:
    if isinstance(obj, str):
        pattern = re.compile(
            rf"https?://{re.escape(old_host)}(?::\d+)?(?=/|$|\?|#)",
            re.IGNORECASE,
        )
        return pattern.sub(new_origin, obj)
    if isinstance(obj, dict):
        return {k: _replace_origin_in_obj(v, old_host, new_origin) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_replace_origin_in_obj(v, old_host, new_origin) for v in obj]
    return obj


def _make_git_unified_diff(filename: str, before_text: str, after_text: str) -> str:
    before_norm = before_text.replace("\r\n", "\n").replace("\r", "\n")
    after_norm = after_text.replace("\r\n", "\n").replace("\r", "\n")
    if not before_norm.endswith("\n"):
        before_norm += "\n"
    if not after_norm.endswith("\n"):
        after_norm += "\n"
    if before_norm == after_norm:
        return ""

    diff_lines = list(
        difflib.unified_diff(
            before_norm.splitlines(),
            after_norm.splitlines(),
            fromfile=f"a/{filename}",
            tofile=f"b/{filename}",
            lineterm="",
        )
    )
    if not diff_lines:
        return ""
    return "\n".join([f"diff --git a/{filename} b/{filename}", *diff_lines]) + "\n"


def build_deprecate_patch(rule: KazumiRule) -> str:
    """Generate a KazumiRules-compatible unified diff adding `\"deprecated\": true`."""
    if rule.source_path is None or not rule.source_path.is_file():
        return ""
    raw_text = rule.source_path.read_text(encoding="utf-8")
    parsed = json.loads(raw_text)
    if not isinstance(parsed, dict) or parsed.get("deprecated") is True:
        return ""

    indent = _detect_indent(raw_text)
    updated: dict[str, Any] = {"deprecated": True}
    for k, v in parsed.items():
        if k != "deprecated":
            updated[k] = v
    after_text = json.dumps(updated, ensure_ascii=False, indent=indent) + "\n"
    return _make_git_unified_diff(rule.source_path.name, raw_text, after_text)


def build_revive_patch(rule: KazumiRule) -> str:
    """Generate a KazumiRules-compatible unified diff removing `\"deprecated\": true`."""
    if rule.source_path is None or not rule.source_path.is_file():
        return ""
    raw_text = rule.source_path.read_text(encoding="utf-8")
    parsed = json.loads(raw_text)
    if not isinstance(parsed, dict) or parsed.get("deprecated") is not True:
        return ""

    indent = _detect_indent(raw_text)
    updated = {k: v for k, v in parsed.items() if k != "deprecated"}
    after_text = json.dumps(updated, ensure_ascii=False, indent=indent) + "\n"
    return _make_git_unified_diff(rule.source_path.name, raw_text, after_text)


def build_domain_redirect_patch(rule: KazumiRule, old_origin: str, new_origin: str) -> str:
    """Generate a candidate unified diff migrating rule URLs from old_origin to new_origin."""
    if rule.source_path is None or not rule.source_path.is_file():
        return ""
    _, old_host = _extract_origin_and_host(old_origin)
    if not old_host or not new_origin:
        return ""

    raw_text = rule.source_path.read_text(encoding="utf-8")
    parsed = json.loads(raw_text)
    if not isinstance(parsed, dict):
        return ""

    indent = _detect_indent(raw_text)
    replaced = _replace_origin_in_obj(parsed, old_host, new_origin)
    if replaced == parsed:
        return ""

    if isinstance(replaced.get("version"), str):
        replaced["version"] = _bump_version_str(replaced["version"])
    after_text = json.dumps(replaced, ensure_ascii=False, indent=indent) + "\n"
    return _make_git_unified_diff(rule.source_path.name, raw_text, after_text)


def _has_anti_crawler_signal(r: SourceProbeReport) -> tuple[bool, str]:
    if r.anti_crawler or r.l1.reason == "anti_crawler" or r.l2.reason == "anti_crawler":
        return True, "declared_anti_crawler"

    for lvl_name, lvl in (("l1", r.l1), ("l2", r.l2), ("l3", r.l3)):
        waf_hint = str(lvl.evidence.get("waf_hint") or "")
        if waf_hint:
            return True, f"{lvl_name}_waf_challenge:{waf_hint}"

    for lvl_name, lvl in (("l2", r.l2), ("l3", r.l3)):
        if lvl.status == "failed" and lvl.reason in ("http_401", "http_403", "http_429"):
            return True, f"{lvl_name}_{lvl.reason}"

    return False, ""


def diagnose_source_report(
    report: SourceProbeReport,
    *,
    rule: KazumiRule | None = None,
    healthy_host_owner: dict[str, str] | None = None,
) -> RuleDiagnosis:
    """Classify one SourceProbeReport into actionable fault attribution & optional patch."""
    host_owners = healthy_host_owner or {}
    _, base_host = _extract_origin_and_host(report.base_url)
    same_host_healthy = host_owners.get(_strip_www(base_host), "") if base_host else ""
    if same_host_healthy.lower() == report.name.lower():
        same_host_healthy = ""

    # 1. Healthy sources
    if report.badge == "🟢":
        kw = report.l2.evidence.get("keyword", "")
        roads = report.l3.evidence.get("road_count", 0)
        eps = report.l3.evidence.get("episode_count", 0)
        if report.deprecated:
            patch = build_revive_patch(rule) if rule is not None else ""
            return RuleDiagnosis(
                name=report.name,
                badge=report.badge,
                deprecated=report.deprecated,
                listed_in_index=report.listed_in_index,
                category="healthy",
                sub_reason="healthy_revivable",
                summary=f"命中「{kw}」({roads}线路/{eps}集)，虽标 deprecated 但实测可用",
                recommendation="已自动收入纯净订阅源；可向上游提交移除 deprecated: true 的复活 PR",
                superseded_by=same_host_healthy,
                patch_kind="revive_healthy" if patch else "none",
                patch_diff=patch,
            )
        return RuleDiagnosis(
            name=report.name,
            badge=report.badge,
            deprecated=report.deprecated,
            listed_in_index=report.listed_in_index,
            category="healthy",
            sub_reason="healthy_active",
            summary=f"命中「{kw}」({roads}线路/{eps}集)",
            recommendation="状态健康，无需处理",
        )

    # 2. Degraded sources (🟡): distinguish domain_redirect vs anti_crawler vs selector_broken
    if report.badge == "🟡":
        l1_final_url = str(report.l1.evidence.get("url") or "")
        l2_final_url = str(report.l2.evidence.get("last_url") or "")
        redirected, old_origin, new_origin = detect_domain_redirect(report.base_url, l1_final_url)
        if not redirected and l2_final_url:
            redirected, old_origin, new_origin = detect_domain_redirect(report.base_url, l2_final_url)

        if redirected:
            _, new_host = _extract_origin_and_host(new_origin)
            target_owner = host_owners.get(_strip_www(new_host), "") if new_host else ""
            if target_owner.lower() == report.name.lower():
                target_owner = ""

            extra_captcha = "（同时开启验证码保护）" if report.anti_crawler else ""
            if target_owner:
                return RuleDiagnosis(
                    name=report.name,
                    badge=report.badge,
                    deprecated=report.deprecated,
                    listed_in_index=report.listed_in_index,
                    category="domain_redirect",
                    sub_reason="redirected_to_covered_domain",
                    summary=f"[域名跳转] {old_origin} -> {new_origin}{extra_captcha}（新域名已由 `{target_owner}` 🟢 覆盖）",
                    recommendation=(
                        f"新域名已由健康规则 `{target_owner}` 覆盖，"
                        + ("建议将本规则标记 deprecated: true" if not report.deprecated else "保持弃用即可")
                    ),
                    superseded_by=target_owner,
                    old_origin=old_origin,
                    new_origin=new_origin,
                )

            patch = (
                build_domain_redirect_patch(rule, old_origin, new_origin)
                if (rule is not None and not report.anti_crawler)
                else ""
            )
            return RuleDiagnosis(
                name=report.name,
                badge=report.badge,
                deprecated=report.deprecated,
                listed_in_index=report.listed_in_index,
                category="domain_redirect",
                sub_reason="domain_migrated",
                summary=f"[域名跳转] {old_origin} -> {new_origin}{extra_captcha}",
                recommendation=(
                    f"替换 baseURL / searchURL 中旧域名为 `{new_origin}` 后重测选择器"
                ),
                old_origin=old_origin,
                new_origin=new_origin,
                patch_kind="domain_redirect" if patch else "none",
                patch_diff=patch,
            )

        is_ac, ac_reason = _has_anti_crawler_signal(report)
        if is_ac:
            if report.anti_crawler:
                return RuleDiagnosis(
                    name=report.name,
                    badge=report.badge,
                    deprecated=report.deprecated,
                    listed_in_index=report.listed_in_index,
                    category="anti_crawler",
                    sub_reason="declared_anti_crawler",
                    summary="[反爬拦截] 已声明 antiCrawler 验证码保护，探针礼貌跳过",
                    recommendation="Kazumi 客户端可通过内置 WebView 过验证；如需使用可订阅 /with-captcha/ 通道",
                )
            return RuleDiagnosis(
                name=report.name,
                badge=report.badge,
                deprecated=report.deprecated,
                listed_in_index=report.listed_in_index,
                category="anti_crawler",
                sub_reason=ac_reason,
                summary=f"[反爬拦截] 触发站点风控或验证码挑战 ({ac_reason})",
                recommendation="建议在规则中配置 antiCrawlerConfig.enabled=true 或补充合规 Referer / User-Agent",
            )

        # Otherwise: selector / endpoint / parser broken
        superseded_note = f"（同域名已由 `{same_host_healthy}` 🟢 替代）" if same_host_healthy else ""
        if report.l2.status == "failed":
            r2 = report.l2.reason
            l1_bytes = int(report.l1.evidence.get("content_bytes") or 0)
            if r2.startswith("http_"):
                sub = "search_endpoint_broken"
                summary = f"[选择器失效] L2 搜索接口返回 {r2}{superseded_note}"
                rec = (
                    f"同站已有新规则 `{same_host_healthy}` 正常工作，无需重复维护"
                    if same_host_healthy
                    else f"抓包核对最新搜索 URL / 请求方式（当前返回 {r2}）"
                )
            elif report.search_mode == "xpath" and r2 == "empty_search_results" and 0 < l1_bytes < 2048:
                sub = "spa_or_stub_page"
                summary = f"[选择器失效] 首页仅 {l1_bytes}B 疑似前端 SPA/中转壳，XPath 检索为空{superseded_note}"
                rec = "静态 HTML 无结果节点，建议改用 searchMode='api' (api 8+) 或标记弃用"
            elif report.search_mode == "api":
                sub = "api_search_broken"
                summary = f"[选择器失效] L2 JSON 搜索解析失败 ({r2}){superseded_note}"
                rec = "核对 searchApiConfig 的 listPath / namePath / sourcePath 与最新接口返回 JSON"
            else:
                sub = "xpath_search_broken"
                summary = f"[选择器失效] L2 XPath 搜索解析失败 ({r2}){superseded_note}"
                rec = "核对搜索结果页 DOM，更新 searchList / searchName / searchResult XPath"
            return RuleDiagnosis(
                name=report.name,
                badge=report.badge,
                deprecated=report.deprecated,
                listed_in_index=report.listed_in_index,
                category="selector_broken",
                sub_reason=sub,
                summary=summary,
                recommendation=rec,
                superseded_by=same_host_healthy,
            )

        if report.l3.status == "failed":
            r3 = report.l3.reason
            matched_roads = int(report.l3.evidence.get("matched_roads") or 0)
            detail_url = str(report.l3.evidence.get("detail_url") or "")
            if report.chapter_mode == "api":
                sub = "api_chapter_broken"
                summary = f"[选择器失效] L2 正常，L3 章节 API 解析失败 ({r3}){superseded_note}"
                rec = f"检查详情接口 {detail_url} 的 chapterApiConfig (roadsPath / episodesPath / episodePage)"
            elif matched_roads >= 1 and r3 == "no_episodes":
                sub = "xpath_episode_selector_broken"
                summary = f"[选择器失效] L3 命中 {matched_roads} 条线路但剧集链接为空 (chapterResult){superseded_note}"
                rec = f"线路容器 chapterRoads 仍有效，仅需修正详情页 {detail_url} 的 chapterResult XPath"
            else:
                sub = "xpath_chapter_broken"
                summary = f"[选择器失效] L2 正常，L3 章节线路解析失败 ({r3}){superseded_note}"
                rec = f"检查详情页 {detail_url} 的 chapterRoads 与 chapterResult XPath"
            return RuleDiagnosis(
                name=report.name,
                badge=report.badge,
                deprecated=report.deprecated,
                listed_in_index=report.listed_in_index,
                category="selector_broken",
                sub_reason=sub,
                summary=summary,
                recommendation=rec,
                superseded_by=same_host_healthy,
            )

        return RuleDiagnosis(
            name=report.name,
            badge=report.badge,
            deprecated=report.deprecated,
            listed_in_index=report.listed_in_index,
            category="selector_broken",
            sub_reason="playable_sniff_failed",
            summary=f"[选择器失效] L1-L3 正常，L4 播放嗅探失败 ({report.l4.reason})",
            recommendation="检查播放页播放器加密/iframe 嵌套或 WebView 解析配置",
        )

    # 3. Dead sources (🔴): distinguish active_dead vs deprecated_dead
    l1_reason = report.l1.reason or "unreachable"
    waf_hint = str(report.l1.evidence.get("waf_hint") or "")
    if not report.deprecated:
        is_hard_dead = l1_reason in HARD_DEAD_L1_REASONS
        patch = build_deprecate_patch(rule) if (rule is not None and is_hard_dead) else ""
        if l1_reason == "parked_domain":
            matched = report.l1.evidence.get("matched", "")
            summary = f"[现役失联] 域名已停放/出售 ({matched})"
            rec = "站点已弃用出售，建议立即向上游提交 deprecated: true 清理 PR"
            sub = "parked_domain"
        elif is_hard_dead:
            summary = f"[现役失联] L1 不可达 ({l1_reason})"
            rec = "现役源持续失联，建议向上游提交 deprecated: true 清理 PR"
            sub = f"l1_{l1_reason}"
        else:
            extra = f", {waf_hint}" if waf_hint else ""
            summary = f"[现役受阻] L1 返回 {l1_reason}{extra}（疑似机房 IP 封禁或反爬墙）"
            rec = "海外 Action 节点访问返回 403/503，建议人工在住宅网络复核后再决定补 antiCrawler 或标记弃用"
            sub = f"l1_waf_or_geo_{l1_reason}"

        return RuleDiagnosis(
            name=report.name,
            badge=report.badge,
            deprecated=report.deprecated,
            listed_in_index=report.listed_in_index,
            category="active_dead",
            sub_reason=sub,
            summary=summary,
            recommendation=rec,
            patch_kind="deprecate_dead" if patch else "none",
            patch_diff=patch,
        )

    if l1_reason == "parked_domain":
        matched = report.l1.evidence.get("matched", "")
        dead_summary = f"域名停放/出售 ({matched})"
    else:
        dead_summary = f"L1 不可达 ({l1_reason})"

    return RuleDiagnosis(
        name=report.name,
        badge=report.badge,
        deprecated=report.deprecated,
        listed_in_index=report.listed_in_index,
        category="deprecated_dead",
        sub_reason=f"l1_{l1_reason}",
        summary=dead_summary,
        recommendation="上游已标记 deprecated，无需额外操作",
    )


def analyze_all(
    reports: Iterable[SourceProbeReport],
    *,
    rules: Iterable[KazumiRule] | None = None,
    generated_at: datetime | None = None,
) -> DiagnosticsBundle:
    """Run fault attribution across all probe reports and build upstream patches."""
    sorted_list = sort_reports(list(reports))
    rules_by_key = {r.name.lower(): r for r in (rules or [])}

    healthy_host_owner: dict[str, str] = {}
    for rep in sorted_list:
        if rep.badge == "🟢":
            _, host = _extract_origin_and_host(rep.base_url)
            norm_host = _strip_www(host)
            if norm_host and norm_host not in healthy_host_owner:
                healthy_host_owner[norm_host] = rep.name

    diagnoses: list[RuleDiagnosis] = [
        diagnose_source_report(
            rep,
            rule=rules_by_key.get(rep.name.lower()),
            healthy_host_owner=healthy_host_owner,
        )
        for rep in sorted_list
    ]

    counts = {
        "total": len(diagnoses),
        "healthy": sum(1 for d in diagnoses if d.category == "healthy"),
        "healthy_revivable": sum(1 for d in diagnoses if d.sub_reason == "healthy_revivable"),
        "domain_redirect": sum(1 for d in diagnoses if d.category == "domain_redirect"),
        "anti_crawler": sum(1 for d in diagnoses if d.category == "anti_crawler"),
        "selector_broken": sum(1 for d in diagnoses if d.category == "selector_broken"),
        "active_dead": sum(1 for d in diagnoses if d.category == "active_dead"),
        "deprecated_dead": sum(1 for d in diagnoses if d.category == "deprecated_dead"),
        "patches_generated": sum(1 for d in diagnoses if bool(d.patch_diff)),
    }

    ts = (generated_at or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return DiagnosticsBundle(
        generated_at=ts,
        counts=counts,
        diagnoses=diagnoses,
    )


def _esc(text: str) -> str:
    return text.replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def render_diagnostics_markdown(bundle: DiagnosticsBundle) -> str:
    """Render concise, high-density Markdown diagnostics report & upstream PR patch guide."""
    c = bundle.counts
    lines: list[str] = [
        "# 🩺 Kagaribi 失效规则故障归因与上游补丁建议",
        "",
        f"- **生成时间**：`{bundle.generated_at}` | **生成补丁数**：`{c['patches_generated']}`（遵循 `Predidit/KazumiRules` 仅改 `<name>.json`、不手改 `index.json` 规范）",
        "",
        "## 一、归因统计总览",
        "",
        "| 分类 | 标识 | 数量 | 处理策略 |",
        "| :--- | :--- | ---: | :--- |",
        f"| 域名跳转换皮 | `domain_redirect` | {c['domain_redirect']} | 自动产出新域名替换候选 diff（新域名已被其他健康规则覆盖的除外） |",
        f"| 反爬验证码拦截 | `anti_crawler` | {c['anti_crawler']} | 已标 `antiCrawler` 的保留至 `/with-captcha/`；未标的建议补齐验证码配置 |",
        f"| 选择器/接口失效 | `selector_broken` | {c['selector_broken']} | 按 L2 搜索路由 / SPA 空壳 / XPath / JSONPath 定向修复或退役 |",
        f"| 现役源失联 | `active_dead` | {c['active_dead']} | 确认硬失联（404/DNS/停放）自动产出 `deprecated: true` 清理补丁 |",
        f"| 存活旧源可复活 | `healthy_revivable` | {c['healthy_revivable']} | 实测 L1-L3 全通，已自动收入纯净订阅源并产出移除 `deprecated` 补丁 |",
        "",
    ]

    actionable = [
        d
        for d in bundle.diagnoses
        if d.category in ("domain_redirect", "anti_crawler", "selector_broken", "active_dead")
        or d.sub_reason == "healthy_revivable"
    ]

    if actionable:
        lines.extend(
            [
                "## 二、分源诊断明细",
                "",
                "| 状态 | 源名称 | 现役 | 归因分类 | 子类 | 诊断结论 | 修复/清理建议 |",
                "| :---: | :--- | :---: | :--- | :--- | :--- | :--- |",
            ]
        )
        for d in actionable:
            active_str = "是" if not d.deprecated else "弃用"
            lines.append(
                f"| {d.badge} | `{_esc(d.name)}` | {active_str} | `{d.category}` | "
                f"`{_esc(d.sub_reason)}` | {_esc(d.summary)} | {_esc(d.recommendation)} |"
            )
        lines.append("")

    patched = [d for d in bundle.diagnoses if d.patch_diff]
    if patched:
        lines.extend(
            [
                "## 三、可提交上游 `Predidit/KazumiRules` 的 Diff 补丁",
                "",
                "> 在 `KazumiRules` 仓库根目录可直接执行：`git apply patches/<patch-file>.patch`",
                "",
            ]
        )
        for d in patched:
            lines.extend(
                [
                    f"<details><summary><code>{_esc(d.name)}.json</code> — {_esc(d.patch_kind)} ({_esc(d.summary)})</summary>",
                    "",
                    "```diff",
                    d.patch_diff.rstrip("\n"),
                    "```",
                    "",
                    "</details>",
                    "",
                ]
            )

    return "\n".join(lines)


def write_diagnostics(
    reports: Iterable[SourceProbeReport],
    *,
    out_dir: str | Path,
    rules: Iterable[KazumiRule] | None = None,
    generated_at: datetime | None = None,
) -> DiagnosticsBundle:
    """Write `diagnostics.json`, `diagnostics.md`, and `patches/*.patch` into `out_dir`."""
    bundle = analyze_all(reports, rules=rules, generated_at=generated_at)
    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    patches_dir = target_dir / "patches"
    patches_dir.mkdir(parents=True, exist_ok=True)

    patch_buckets: dict[str, list[str]] = {
        "deprecate-dead-active.patch": [
            d.patch_diff for d in bundle.diagnoses if d.patch_kind == "deprecate_dead" and d.patch_diff
        ],
        "domain-redirects.patch": [
            d.patch_diff for d in bundle.diagnoses if d.patch_kind == "domain_redirect" and d.patch_diff
        ],
        "revive-healthy-deprecated.patch": [
            d.patch_diff for d in bundle.diagnoses if d.patch_kind == "revive_healthy" and d.patch_diff
        ],
    }

    combined_chunks: list[str] = []
    for filename, diffs in patch_buckets.items():
        patch_path = patches_dir / filename
        if diffs:
            content = "".join(diffs)
            patch_path.write_text(content, encoding="utf-8", newline="\n")
            bundle.patch_files[filename] = patch_path
            if filename != "revive-healthy-deprecated.patch":
                combined_chunks.extend(diffs)
        else:
            patch_path.unlink(missing_ok=True)

    upstream_all_path = patches_dir / "upstream-fixes.patch"
    if combined_chunks:
        upstream_all_path.write_text("".join(combined_chunks), encoding="utf-8", newline="\n")
        bundle.patch_files["upstream-fixes.patch"] = upstream_all_path
    else:
        upstream_all_path.unlink(missing_ok=True)

    json_payload = {
        "generated_at": bundle.generated_at,
        "counts": bundle.counts,
        "patch_files": [f"patches/{name}" for name in bundle.patch_files],
        "sources": [d.to_dict() for d in bundle.diagnoses],
    }
    json_path = target_dir / "diagnostics.json"
    json_path.write_text(
        json.dumps(json_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    bundle.json_path = json_path

    md_path = target_dir / "diagnostics.md"
    md_path.write_text(
        render_diagnostics_markdown(bundle),
        encoding="utf-8",
        newline="\n",
    )
    bundle.md_path = md_path

    return bundle
