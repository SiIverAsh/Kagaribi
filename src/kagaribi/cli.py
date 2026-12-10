"""Command-line interface for Kagaribi (`probe` & offline `build`)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from kagaribi import __version__
from kagaribi.diagnose import write_diagnostics
from kagaribi.feed import FeedScope, build_subscription_feed
from kagaribi.probe import SourceProbeReport
from kagaribi.report import build_summary, sort_reports, write_reports
from kagaribi.runner import run_probes
from kagaribi.schema import load_rules_from_dir, resolve_rules_path


def _is_git_url(target: str) -> bool:
    stripped = target.strip()
    if stripped.startswith(("http://", "https://", "git://", "ssh://", "git@")):
        local_candidate = Path(stripped)
        return not local_candidate.exists()
    return False


def _force_remove_readonly(func: object, path: str, _exc: object) -> None:
    os.chmod(path, stat.S_IWRITE)
    if callable(func):
        func(path)


@contextmanager
def _prepare_rules_dir(rules_arg: str) -> Iterator[Path]:
    if not _is_git_url(rules_arg):
        yield resolve_rules_path(rules_arg)
        return

    tmp_root = Path(tempfile.mkdtemp(prefix="kagaribi-rules-"))
    clone_dir = tmp_root / "repo"
    try:
        proc = subprocess.run(
            ["git", "clone", "--depth", "1", "--quiet", rules_arg.strip(), str(clone_dir)],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            raise RuntimeError(f"Failed to git clone rules from '{rules_arg}': {err}")
        yield clone_dir
    finally:
        shutil.rmtree(tmp_root, onexc=_force_remove_readonly)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kagaribi",
        description="🔥 Kagaribi（篝火）—— 番剧采集源健康度探针",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    subparsers = parser.add_subparsers(dest="command", required=True)

    probe_parser = subparsers.add_parser(
        "probe",
        help="探测规则目录或 Git 仓库中的采集源存活性，输出 JSON 与 Markdown 榜单",
    )
    probe_parser.add_argument(
        "--rules",
        required=True,
        help="本地规则目录路径或 Git 仓库 URL（如 /tmp/kazumi-rules 或 https://github.com/Predidit/KazumiRules）",
    )
    probe_parser.add_argument(
        "--only",
        default=None,
        help="仅探测指定名称的单个源（不区分大小写，如 AGE 或 LMM）",
    )
    probe_parser.add_argument(
        "--deep",
        action="store_true",
        help="启用 L4 Playwright 播放页直链（m3u8/mp4）嗅探（需安装 playwright）",
    )
    probe_parser.add_argument(
        "--out",
        default="report.json",
        help="JSON 报告输出路径（默认 report.json，同目录自动生成同名 .md 榜单）",
    )
    probe_parser.add_argument(
        "--md",
        default=None,
        help="Markdown 榜单输出路径（默认与 --out 同名 .md）",
    )
    probe_parser.add_argument(
        "--concurrency",
        type=int,
        default=8,
        help="全局最大并发探测源数（默认 8）",
    )
    probe_parser.add_argument(
        "--timeout",
        type=float,
        default=20.0,
        help="单源单次探测超时秒数（默认 20.0）",
    )
    probe_parser.add_argument(
        "--publish-dir",
        default=None,
        help="纯净订阅源发布目录（产出 Kazumi 兼容 index.json 与 <name>.json）",
    )
    probe_parser.add_argument(
        "--feed-scope",
        choices=["all_healthy", "active_only", "with_captcha"],
        default="all_healthy",
        help="根订阅源收录范围（默认 all_healthy：收录全部 🟢 健康源且不去重）",
    )
    probe_parser.add_argument(
        "--publish-variants",
        action="store_true",
        help="在 --publish-dir 下同步生成 active/ 与 with-captcha/ 子通道订阅源",
    )
    probe_parser.add_argument(
        "--diagnostics-dir",
        default=None,
        help="失效规则故障归因报告与 KazumiRules 上游 .patch 补丁包输出目录",
    )

    build_sub = subparsers.add_parser(
        "build",
        help="基于已有 report.json 与本地规则目录离线生成纯净订阅源与上游修复补丁",
    )
    build_sub.add_argument(
        "--rules",
        required=True,
        help="本地规则目录路径或 Git 仓库 URL",
    )
    build_sub.add_argument(
        "--report",
        required=True,
        help="已生成的 report.json 文件路径",
    )
    build_sub.add_argument(
        "--publish-dir",
        default=None,
        help="纯净订阅源发布目录（产出 Kazumi 兼容 index.json 与 <name>.json）",
    )
    build_sub.add_argument(
        "--feed-scope",
        choices=["all_healthy", "active_only", "with_captcha"],
        default="all_healthy",
        help="根订阅源收录范围（默认 all_healthy）",
    )
    build_sub.add_argument(
        "--publish-variants",
        action="store_true",
        help="在 --publish-dir 下同步生成 active/ 与 with-captcha/ 子通道订阅源",
    )
    build_sub.add_argument(
        "--diagnostics-dir",
        default=None,
        help="失效规则故障归因报告与 KazumiRules 上游 .patch 补丁包输出目录",
    )
    return parser


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _emit_feed_and_diagnostics(
    rules: list,
    index_map: dict,
    sorted_reports: list[SourceProbeReport],
    *,
    publish_dir: str | None,
    feed_scope: FeedScope,
    publish_variants: bool,
    diagnostics_dir: str | None,
) -> None:
    if publish_dir:
        feed_res = build_subscription_feed(
            rules,
            sorted_reports,
            out_dir=publish_dir,
            index_map=index_map,
            scope=feed_scope,
            include_variants=publish_variants,
        )
        print(
            f"纯净订阅源: {feed_res.index_path} "
            f"(共 {feed_res.total_rules} 源 | 现役 {feed_res.active_healthy_count} + 复活 {feed_res.revived_deprecated_count})"
        )
        for v_name, v_res in feed_res.variants.items():
            print(f"  ├─ 子通道 {v_name}: {v_res.index_path} ({v_res.total_rules} 源)")

    if diagnostics_dir:
        bundle = write_diagnostics(
            sorted_reports,
            out_dir=diagnostics_dir,
            rules=rules,
        )
        print(
            f"故障归因  : {bundle.md_path} "
            f"(域名跳转 {bundle.counts['domain_redirect']} | "
            f"反爬 {bundle.counts['anti_crawler']} | "
            f"选择器失效 {bundle.counts['selector_broken']} | "
            f"补丁 {bundle.counts['patches_generated']})"
        )


def _run_probe_command(args: argparse.Namespace) -> int:
    try:
        with _prepare_rules_dir(args.rules) as rules_dir:
            rules, index_map = load_rules_from_dir(rules_dir, only=args.only)
            if not rules:
                target_msg = f" matching --only '{args.only}'" if args.only else ""
                print(f"Error: no rule files found in '{args.rules}'{target_msg}", file=sys.stderr)
                return 2

            reports, elapsed_s = asyncio.run(
                run_probes(
                    rules,
                    index_map=index_map,
                    concurrency=args.concurrency,
                    timeout_s=args.timeout,
                    deep=args.deep,
                )
            )

            sorted_reports = sort_reports(reports)
            out_json, out_md = write_reports(
                sorted_reports,
                json_path=args.out,
                md_path=args.md,
                rules_source=args.rules,
                deep=args.deep,
                elapsed_s=elapsed_s,
            )

            summary = build_summary(sorted_reports)
            print(
                f"🔥 Kagaribi 探测完成 | 共 {summary['total']} 源（现役 {summary['active_total']}）| "
                f"🟢 {summary['healthy']}  🟡 {summary['degraded']}  🔴 {summary['dead']} | "
                f"耗时 {elapsed_s:.2f}s"
            )
            print(f"JSON 报告: {out_json}")
            print(f"MD 榜单  : {out_md}")

            _emit_feed_and_diagnostics(
                rules,
                index_map,
                sorted_reports,
                publish_dir=args.publish_dir,
                feed_scope=args.feed_scope,
                publish_variants=args.publish_variants,
                diagnostics_dir=args.diagnostics_dir,
            )
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    return 0


def _load_reports_from_json(report_path: str | Path) -> list[SourceProbeReport]:
    raw = json.loads(Path(report_path).read_text(encoding="utf-8"))
    sources = raw.get("sources") if isinstance(raw, dict) else raw
    if not isinstance(sources, list):
        raise ValueError(f"Invalid report JSON in '{report_path}': missing 'sources' list")
    report_fields = set(SourceProbeReport.model_fields.keys())
    parsed: list[SourceProbeReport] = []
    for item in sources:
        if isinstance(item, dict):
            filtered = {k: v for k, v in item.items() if k in report_fields}
            parsed.append(SourceProbeReport.model_validate(filtered))
    return parsed


def _run_build_command(args: argparse.Namespace) -> int:
    if not args.publish_dir and not args.diagnostics_dir:
        print(
            "Error: at least one of --publish-dir or --diagnostics-dir is required for `kagaribi build`",
            file=sys.stderr,
        )
        return 2

    try:
        reports = sort_reports(_load_reports_from_json(args.report))
        with _prepare_rules_dir(args.rules) as rules_dir:
            rules, index_map = load_rules_from_dir(rules_dir)
            _emit_feed_and_diagnostics(
                rules,
                index_map,
                reports,
                publish_dir=args.publish_dir,
                feed_scope=args.feed_scope,
                publish_variants=args.publish_variants,
                diagnostics_dir=args.diagnostics_dir,
            )
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    return 0


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "probe":
        return _run_probe_command(args)
    if args.command == "build":
        return _run_build_command(args)
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
