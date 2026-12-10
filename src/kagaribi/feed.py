"""Pure Kazumi-compatible rule subscription feed builder (`index.json` + `<name>.json`)."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Literal

from kagaribi.probe import SourceProbeReport, sort_reports
from kagaribi.schema import KazumiRule, RuleIndexEntry

FeedScope = Literal["all_healthy", "active_only", "with_captcha"]

RESERVED_JSON_FILENAMES: frozenset[str] = frozenset(
    {
        "index.json",
        "report.json",
        "diagnostics.json",
        "feed_manifest.json",
    }
)


@dataclass(slots=True)
class FeedBuildResult:
    """Summary metadata returned after building a Kazumi subscription directory."""

    scope: FeedScope
    out_dir: Path
    index_path: Path
    rule_names: list[str] = field(default_factory=list)
    active_healthy_count: int = 0
    revived_deprecated_count: int = 0
    captcha_included_count: int = 0
    removed_stale_files: list[str] = field(default_factory=list)
    variants: dict[str, "FeedBuildResult"] = field(default_factory=dict)

    @property
    def total_rules(self) -> int:
        return len(self.rule_names)


def _select_reports_for_scope(
    sorted_reports: list[SourceProbeReport],
    scope: FeedScope,
) -> list[SourceProbeReport]:
    if scope == "active_only":
        return [r for r in sorted_reports if r.badge == "🟢" and not r.deprecated]
    if scope == "with_captcha":
        return [
            r
            for r in sorted_reports
            if r.badge == "🟢"
            or (
                not r.deprecated
                and r.anti_crawler
                and r.l1.status in ("passed", "skipped")
            )
        ]
    return [r for r in sorted_reports if r.badge == "🟢"]


def _collect_git_timestamps_ms(rules_dir: Path | None) -> dict[str, int]:
    """Read last-commit timestamps (epoch ms) per filename from a Git rules checkout."""
    if rules_dir is None or not rules_dir.is_dir():
        return {}
    try:
        proc = subprocess.run(
            ["git", "-C", str(rules_dir), "log", "--format=__TS__:%at", "--name-only"],
            capture_output=True,
            text=True,
            timeout=5.0,
            check=False,
        )
    except Exception:
        return {}
    if proc.returncode != 0 or not proc.stdout:
        return {}

    timestamps: dict[str, int] = {}
    current_ts_ms = 0
    for raw_line in proc.stdout.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("__TS__:"):
            raw_sec = line.removeprefix("__TS__:").strip()
            if raw_sec.isdigit():
                current_ts_ms = int(raw_sec) * 1000
            continue
        if current_ts_ms > 0 and line.lower().endswith(".json"):
            key = Path(line).name.lower()
            if key not in timestamps:
                timestamps[key] = current_ts_ms
    return timestamps


def _load_clean_rule_dict(rule: KazumiRule) -> dict[str, Any]:
    """Load raw rule JSON and strip `deprecated` so published rules behave as active."""
    if rule.source_path is not None and rule.source_path.is_file():
        raw = json.loads(rule.source_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raw = rule.model_dump(exclude_none=True)
    else:
        raw = rule.model_dump(exclude_none=True)

    cleaned = dict(raw)
    cleaned.pop("deprecated", None)
    cleaned["name"] = rule.name
    cleaned["version"] = str(cleaned.get("version") or rule.version)
    if "useNativePlayer" not in cleaned or not isinstance(cleaned["useNativePlayer"], bool):
        cleaned["useNativePlayer"] = bool(rule.useNativePlayer)
    return cleaned


def _resolve_last_update_ms(
    rule: KazumiRule,
    *,
    index_map: dict[str, RuleIndexEntry],
    git_ts_map: dict[str, int],
    fallback_ms: int,
) -> int:
    idx_entry = index_map.get(rule.name.lower())
    if idx_entry is not None and idx_entry.lastUpdate > 0:
        return int(idx_entry.lastUpdate)

    if rule.source_path is not None:
        git_ms = git_ts_map.get(rule.source_path.name.lower(), 0)
        if git_ms > 0:
            return git_ms
        if rule.source_path.is_file():
            try:
                return int(rule.source_path.stat().st_mtime * 1000)
            except OSError:
                pass
    return fallback_ms


def _build_single_feed(
    rules_by_key: dict[str, KazumiRule],
    sorted_reports: list[SourceProbeReport],
    *,
    target_dir: Path,
    scope: FeedScope,
    index_map: dict[str, RuleIndexEntry],
    git_ts_map: dict[str, int],
    fallback_ms: int,
) -> FeedBuildResult:
    target_dir.mkdir(parents=True, exist_ok=True)
    selected = _select_reports_for_scope(sorted_reports, scope)

    index_entries: list[dict[str, Any]] = []
    written_filenames: set[str] = set()
    rule_names: list[str] = []
    active_healthy = 0
    revived_deprecated = 0
    captcha_included = 0

    for rep in selected:
        rule = rules_by_key.get(rep.name.lower())
        if rule is None:
            continue
        if rule.name.lower() + ".json" in RESERVED_JSON_FILENAMES:
            continue

        rule_dict = _load_clean_rule_dict(rule)
        idx_entry = index_map.get(rule.name.lower())
        author = str(
            rule_dict.get("author")
            or rule.author
            or (idx_entry.author if idx_entry else "")
            or ""
        )
        last_update_ms = _resolve_last_update_ms(
            rule,
            index_map=index_map,
            git_ts_map=git_ts_map,
            fallback_ms=fallback_ms,
        )

        entry = {
            "name": rule.name,
            "version": str(rule_dict["version"]),
            "useNativePlayer": bool(rule_dict["useNativePlayer"]),
            "antiCrawlerEnabled": bool(rule.anti_crawler_enabled),
            "author": author,
            "lastUpdate": last_update_ms,
        }
        index_entries.append(entry)

        rule_filename = f"{rule.name}.json"
        rule_out_path = target_dir / rule_filename
        rule_out_path.write_text(
            json.dumps(rule_dict, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        written_filenames.add(rule_filename)
        rule_names.append(rule.name)

        if rep.badge == "🟢":
            if rep.deprecated:
                revived_deprecated += 1
            else:
                active_healthy += 1
        elif rep.anti_crawler:
            captcha_included += 1

    removed_stale: list[str] = []
    for existing in sorted(target_dir.glob("*.json"), key=lambda p: p.name.lower()):
        if existing.name.lower() in RESERVED_JSON_FILENAMES:
            continue
        if existing.name not in written_filenames:
            existing.unlink(missing_ok=True)
            removed_stale.append(existing.name)

    index_path = target_dir / "index.json"
    index_path.write_text(
        json.dumps(index_entries, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    return FeedBuildResult(
        scope=scope,
        out_dir=target_dir,
        index_path=index_path,
        rule_names=rule_names,
        active_healthy_count=active_healthy,
        revived_deprecated_count=revived_deprecated,
        captcha_included_count=captcha_included,
        removed_stale_files=removed_stale,
    )


def build_subscription_feed(
    rules: Iterable[KazumiRule],
    reports: Iterable[SourceProbeReport],
    *,
    out_dir: str | Path,
    index_map: dict[str, RuleIndexEntry] | None = None,
    scope: FeedScope = "all_healthy",
    include_variants: bool = False,
    generated_at: datetime | None = None,
) -> FeedBuildResult:
    """Build a Kazumi-compatible subscription directory (`index.json` + `<name>.json`).

    Compatible with `Predidit/Kazumi`'s `RulesRepositoryConfig`:
      - Catalog URL: `<base>/index.json`
      - Rule URL   : `<base>/<name>.json`
    """
    rule_list = list(rules)
    sorted_reports = sort_reports(list(reports))
    rules_by_key = {r.name.lower(): r for r in rule_list}
    idx_lookup = index_map or {}

    now = generated_at or datetime.now(timezone.utc)
    fallback_ms = int(now.timestamp() * 1000)

    first_src_dir: Path | None = None
    for r in rule_list:
        if r.source_path is not None:
            first_src_dir = r.source_path.parent
            break
    git_ts_map = _collect_git_timestamps_ms(first_src_dir)

    root_dir = Path(out_dir)
    result = _build_single_feed(
        rules_by_key,
        sorted_reports,
        target_dir=root_dir,
        scope=scope,
        index_map=idx_lookup,
        git_ts_map=git_ts_map,
        fallback_ms=fallback_ms,
    )

    if include_variants:
        for variant_name, variant_scope in (
            ("active", "active_only"),
            ("with-captcha", "with_captcha"),
        ):
            variant_res = _build_single_feed(
                rules_by_key,
                sorted_reports,
                target_dir=root_dir / variant_name,
                scope=variant_scope,
                index_map=idx_lookup,
                git_ts_map=git_ts_map,
                fallback_ms=fallback_ms,
            )
            result.variants[variant_name] = variant_res

    manifest = {
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "default_scope": scope,
        "total_rules": result.total_rules,
        "active_healthy_count": result.active_healthy_count,
        "revived_deprecated_count": result.revived_deprecated_count,
        "captcha_included_count": result.captcha_included_count,
        "rules": result.rule_names,
        "variants": {
            k: {
                "scope": v.scope,
                "path": f"{k}/index.json",
                "total_rules": v.total_rules,
                "rules": v.rule_names,
            }
            for k, v in result.variants.items()
        },
    }
    (root_dir / "feed_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    return result
