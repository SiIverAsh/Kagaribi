"""Unit tests for api 8-10 template probing, pure subscription feed, fault attribution, and git patches."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import httpx
import respx

from kagaribi.cli import main
from kagaribi.diagnose import write_diagnostics
from kagaribi.feed import build_subscription_feed
from kagaribi.probe import ProbeResult, RequestLimiter, SourceProbeReport, probe_source
from kagaribi.schema import load_rules_from_dir, KazumiRule


async def test_api8_10_empty_episode_url_path_with_template_and_variables() -> None:
    """Rules like huazidm/tvtfun leave episodeUrlPath empty and render @roadIndex/@episodeNumber/@var."""
    rule = KazumiRule.model_validate(
        {
            "api": "10",
            "name": "HuaziStyle",
            "version": "1.0",
            "baseURL": "https://huazi-tpl.test",
            "searchMode": "api",
            "chapterMode": "api",
            "searchApiConfig": {
                "request": {
                    "method": "GET",
                    "url": "https://huazi-tpl.test/api/videos",
                    "query": {"q": "@keyword"},
                },
                "listPath": "$.list[*]",
                "namePath": "$.vodName",
                "sourcePath": "$.vodId",
            },
            "chapterApiConfig": {
                "request": {
                    "method": "GET",
                    "url": "https://huazi-tpl.test/api/videos/@source",
                },
                "format": "nested",
                "variables": {"slug": "$.data.slug"},
                "roadsPath": "$.data.playSources[*]",
                "roadNamePath": "$.sourceName",
                "episodesPath": "$.episodes[*]",
                "episodeNamePath": "$.name",
                "episodeUrlPath": "",
                "episodePage": {
                    "url": "https://huazi-tpl.test/watch/@slug/@source",
                    "query": {"from": "@roadIndex", "ep": "@episodeNumber"},
                },
            },
        }
    )

    with respx.mock(assert_all_mocked=True) as router:
        router.get("https://huazi-tpl.test/").mock(
            return_value=httpx.Response(200, text="<html>OK</html>")
        )
        router.get("https://huazi-tpl.test/api/videos").mock(
            return_value=httpx.Response(
                200,
                json={"list": [{"vodId": 3831, "vodName": "航海王"}]},
            )
        )
        router.get("https://huazi-tpl.test/api/videos/3831").mock(
            return_value=httpx.Response(
                200,
                json={
                    "data": {
                        "slug": "one-piece",
                        "playSources": [
                            {
                                "sourceName": "线路A",
                                "episodes": [{"name": "第01集"}, {"name": "第02集"}],
                            }
                        ],
                    }
                },
            )
        )

        async with httpx.AsyncClient() as client:
            report = await probe_source(
                rule,
                client,
                limiter=RequestLimiter(per_host_limit=2, jitter_range=(0.0, 0.0)),
            )

    assert report.badge == "🟢"
    assert report.l3.status == "passed"
    assert report.l3.evidence["road_count"] == 1
    assert report.l3.evidence["episode_count"] == 2
    assert (
        report.l3.evidence["first_episode_url"]
        == "https://huazi-tpl.test/watch/one-piece/3831?from=0&ep=1"
    )


def _write_rule_json(path: Path, payload: dict, *, indent: int = 4) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=indent) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _make_report(
    rule: KazumiRule,
    *,
    l1: ProbeResult,
    l2: ProbeResult,
    l3: ProbeResult,
    listed_in_index: bool = False,
) -> SourceProbeReport:
    return SourceProbeReport(
        name=rule.name,
        api=rule.api,
        version=rule.version,
        base_url=rule.baseURL,
        search_mode=rule.effective_search_mode,
        chapter_mode=rule.effective_chapter_mode,
        deprecated=rule.deprecated,
        listed_in_index=listed_in_index,
        anti_crawler=rule.anti_crawler_enabled,
        l1=l1,
        l2=l2,
        l3=l3,
        l4=ProbeResult(status="skipped", latency_ms=0.0, reason="deep_disabled"),
    )


def test_pure_feed_keeps_all_healthy_strips_deprecated_and_cleans_stale(tmp_path: Path) -> None:
    rules_dir = tmp_path / "kazumi-rules"
    rules_dir.mkdir()

    # Two healthy rules sharing the same domain (active MoonA + deprecated MoonAlias) must BOTH be kept
    _write_rule_json(
        rules_dir / "MoonA.json",
        {
            "api": "9",
            "name": "MoonA",
            "version": "1.1",
            "useNativePlayer": True,
            "author": "alice",
            "baseURL": "https://www.moon-same.test/",
            "searchURL": "https://www.moon-same.test/s?q=@keyword",
            "searchList": "//li",
            "searchName": "//a",
            "searchResult": "//a",
            "chapterRoads": "//ul",
            "chapterResult": "//a",
        },
    )
    _write_rule_json(
        rules_dir / "MoonAlias.json",
        {
            "deprecated": True,
            "api": "4",
            "name": "MoonAlias",
            "version": "1.2",
            "useNativePlayer": True,
            "baseURL": "https://www.moon-same.test/",
            "searchURL": "https://www.moon-same.test/search?wd=@keyword",
            "searchList": "//li",
            "searchName": "//a",
            "searchResult": "//a",
            "chapterRoads": "//ul",
            "chapterResult": "//a",
        },
        indent=2,
    )
    _write_rule_json(
        rules_dir / "CaptchaActive.json",
        {
            "api": "7",
            "name": "CaptchaActive",
            "version": "2.0",
            "useNativePlayer": True,
            "baseURL": "https://captcha-anime.test/",
            "searchURL": "https://captcha-anime.test/s?q=@keyword",
            "searchList": "//li",
            "searchName": "//a",
            "searchResult": "//a",
            "chapterRoads": "//ul",
            "chapterResult": "//a",
            "antiCrawlerConfig": {"enabled": True},
        },
    )
    _write_rule_json(
        rules_dir / "DeadActive.json",
        {
            "api": "5",
            "name": "DeadActive",
            "version": "1.0",
            "useNativePlayer": True,
            "baseURL": "https://dead-anime.test/",
            "searchURL": "https://dead-anime.test/s?q=@keyword",
            "searchList": "//li",
            "searchName": "//a",
            "searchResult": "//a",
            "chapterRoads": "//ul",
            "chapterResult": "//a",
        },
    )
    _write_rule_json(
        rules_dir / "index.json",
        [
            {
                "name": "MoonA",
                "version": "1.1",
                "useNativePlayer": True,
                "antiCrawlerEnabled": False,
                "author": "alice",
                "lastUpdate": 1780000000000,
            },
            {
                "name": "CaptchaActive",
                "version": "2.0",
                "useNativePlayer": True,
                "antiCrawlerEnabled": True,
                "author": "",
                "lastUpdate": 1785000000000,
            },
            {
                "name": "DeadActive",
                "version": "1.0",
                "useNativePlayer": True,
                "antiCrawlerEnabled": False,
                "author": "",
                "lastUpdate": 1770000000000,
            },
        ],
    )

    rules, index_map = load_rules_from_dir(rules_dir)
    by_name = {r.name: r for r in rules}

    ok_l1 = ProbeResult(status="passed", latency_ms=20.0, reason="ok")
    ok_l2 = ProbeResult(status="passed", latency_ms=30.0, reason="ok", evidence={"keyword": "EVA"})
    ok_l3 = ProbeResult(
        status="passed",
        latency_ms=40.0,
        reason="ok",
        evidence={"road_count": 1, "episode_count": 12},
    )

    reports = [
        _make_report(by_name["MoonA"], l1=ok_l1, l2=ok_l2, l3=ok_l3, listed_in_index=True),
        _make_report(by_name["MoonAlias"], l1=ok_l1, l2=ok_l2, l3=ok_l3, listed_in_index=False),
        _make_report(
            by_name["CaptchaActive"],
            l1=ok_l1,
            l2=ProbeResult(status="skipped", reason="anti_crawler"),
            l3=ProbeResult(status="skipped", reason="upstream_failed"),
            listed_in_index=True,
        ),
        _make_report(
            by_name["DeadActive"],
            l1=ProbeResult(status="failed", latency_ms=50.0, reason="http_404"),
            l2=ProbeResult(status="skipped", reason="upstream_failed"),
            l3=ProbeResult(status="skipped", reason="upstream_failed"),
            listed_in_index=True,
        ),
    ]

    pub_dir = tmp_path / "dist_pages"
    pub_dir.mkdir()
    # Pre-seed a stale rule file and a reserved report.json
    (pub_dir / "OldDeadRule.json").write_text("{}", encoding="utf-8")
    (pub_dir / "report.json").write_text('{"ok": true}\n', encoding="utf-8")

    feed_res = build_subscription_feed(
        rules,
        reports,
        out_dir=pub_dir,
        index_map=index_map,
        scope="all_healthy",
        include_variants=True,
    )

    assert feed_res.total_rules == 2
    assert feed_res.active_healthy_count == 1
    assert feed_res.revived_deprecated_count == 1
    assert set(feed_res.rule_names) == {"MoonA", "MoonAlias"}
    assert feed_res.removed_stale_files == ["OldDeadRule.json"]
    assert not (pub_dir / "OldDeadRule.json").exists()
    assert (pub_dir / "report.json").is_file()

    # Verify Kazumi PluginHTTPItem schema & deprecated stripping
    idx_items = json.loads((pub_dir / "index.json").read_text(encoding="utf-8"))
    assert [item["name"] for item in idx_items] == ["MoonA", "MoonAlias"]
    assert idx_items[0]["author"] == "alice"
    assert idx_items[0]["lastUpdate"] == 1780000000000
    assert isinstance(idx_items[1]["useNativePlayer"], bool)
    assert isinstance(idx_items[1]["antiCrawlerEnabled"], bool)

    revived_json = json.loads((pub_dir / "MoonAlias.json").read_text(encoding="utf-8"))
    assert "deprecated" not in revived_json
    assert not (pub_dir / "DeadActive.json").exists()
    assert not (pub_dir / "CaptchaActive.json").exists()

    # Verify active/ and with-captcha/ sub-feeds
    active_idx = json.loads((pub_dir / "active" / "index.json").read_text(encoding="utf-8"))
    assert [x["name"] for x in active_idx] == ["MoonA"]
    assert not (pub_dir / "active" / "MoonAlias.json").exists()

    captcha_idx = json.loads((pub_dir / "with-captcha" / "index.json").read_text(encoding="utf-8"))
    assert [x["name"] for x in captcha_idx] == ["MoonA", "MoonAlias", "CaptchaActive"]
    assert (pub_dir / "with-captcha" / "CaptchaActive.json").is_file()


def test_diagnostics_attribution_and_git_apply_patches(tmp_path: Path) -> None:
    repo_dir = tmp_path / "kazumi-rules-git"
    repo_dir.mkdir()

    # 1. Healthy active rule covering next.xifan.test
    _write_rule_json(
        repo_dir / "XfdmNext.json",
        {
            "api": "8",
            "name": "XfdmNext",
            "version": "1.0",
            "useNativePlayer": True,
            "baseURL": "https://next.xifan.test/",
            "searchURL": "https://next.xifan.test/s?q=@keyword",
            "searchList": "//li",
            "searchName": "//a",
            "searchResult": "//a",
            "chapterRoads": "//ul",
            "chapterResult": "//a",
        },
    )
    # 2. Healthy deprecated rule -> should produce revive-healthy-deprecated.patch (2-space indent)
    _write_rule_json(
        repo_dir / "ReviveMe.json",
        {
            "deprecated": True,
            "api": "7",
            "name": "ReviveMe",
            "version": "2.0",
            "useNativePlayer": True,
            "baseURL": "https://revive.test/",
            "searchURL": "https://revive.test/s?q=@keyword",
            "searchList": "//li",
            "searchName": "//a",
            "searchResult": "//a",
            "chapterRoads": "//ul",
            "chapterResult": "//a",
        },
        indent=2,
    )
    # 3. Domain redirect (uncovered new domain) -> should produce domain-redirects.patch
    _write_rule_json(
        repo_dir / "BaimaoRedirect.json",
        {
            "api": "5",
            "name": "BaimaoRedirect",
            "version": "1.0",
            "useNativePlayer": True,
            "baseURL": "https://www.baimaodm.test/",
            "searchURL": "https://www.baimaodm.test/s_all?kw=@keyword",
            "searchList": "//li",
            "searchName": "//a",
            "searchResult": "//a",
            "chapterRoads": "//ul",
            "chapterResult": "//a",
        },
        indent=4,
    )
    # 4. Domain redirect to already-covered XfdmNext -> superseded, no redundant patch
    _write_rule_json(
        repo_dir / "XfdmOld.json",
        {
            "deprecated": True,
            "api": "6",
            "name": "XfdmOld",
            "version": "2.1",
            "useNativePlayer": True,
            "baseURL": "https://anime.xifan.test/",
            "searchURL": "https://anime.xifan.test/s?q=@keyword",
            "searchList": "//li",
            "searchName": "//a",
            "searchResult": "//a",
            "chapterRoads": "//ul",
            "chapterResult": "//a",
        },
    )
    # 5. Undeclared WAF/Captcha block on L2 -> anti_crawler
    _write_rule_json(
        repo_dir / "WafBlocked.json",
        {
            "api": "5",
            "name": "WafBlocked",
            "version": "1.0",
            "useNativePlayer": True,
            "baseURL": "https://waf-site.test/",
            "searchURL": "https://waf-site.test/s?q=@keyword",
            "searchList": "//li",
            "searchName": "//a",
            "searchResult": "//a",
            "chapterRoads": "//ul",
            "chapterResult": "//a",
        },
    )
    # 6. XPath episode selector broken (matched_roads=2, no_episodes) -> selector_broken
    _write_rule_json(
        repo_dir / "BrokenChapter.json",
        {
            "api": "5",
            "name": "BrokenChapter",
            "version": "1.3",
            "useNativePlayer": True,
            "baseURL": "https://broken-chapter.test/",
            "searchURL": "https://broken-chapter.test/s?q=@keyword",
            "searchList": "//li",
            "searchName": "//a",
            "searchResult": "//a",
            "chapterRoads": "//div[@class='road']",
            "chapterResult": "//li/a",
        },
    )
    # 7. Active hard-dead rule (404) -> deprecate-dead-active.patch
    _write_rule_json(
        repo_dir / "HardDeadActive.json",
        {
            "api": "9",
            "name": "HardDeadActive",
            "version": "1.2",
            "useNativePlayer": True,
            "baseURL": "https://mgn-dead.test/media/",
            "searchURL": "https://mgn-dead.test/s?q=@keyword",
            "searchList": "//li",
            "searchName": "//a",
            "searchResult": "//a",
            "chapterRoads": "//ul",
            "chapterResult": "//a",
        },
    )
    # 8. Active L1 403 WAF/Geo blocked -> active_dead with l1_waf_or_geo_http_403, NOT blindly deprecated
    _write_rule_json(
        repo_dir / "GeoBlockedActive.json",
        {
            "api": "5",
            "name": "GeoBlockedActive",
            "version": "1.6",
            "useNativePlayer": True,
            "baseURL": "https://age-geo.test/",
            "searchURL": "https://age-geo.test/s?q=@keyword",
            "searchList": "//li",
            "searchName": "//a",
            "searchResult": "//a",
            "chapterRoads": "//ul",
            "chapterResult": "//a",
        },
    )

    # Initialize temporary git repo to verify real `git apply`
    subprocess.run(["git", "-C", str(repo_dir), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(repo_dir), "config", "user.name", "Test"], check=True)
    subprocess.run(["git", "-C", str(repo_dir), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(repo_dir), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo_dir), "commit", "-q", "-m", "init"], check=True)

    rules, _ = load_rules_from_dir(repo_dir)
    by_name = {r.name: r for r in rules}

    ok_l1 = ProbeResult(status="passed", latency_ms=10.0, reason="ok")
    ok_l2 = ProbeResult(status="passed", latency_ms=15.0, reason="ok", evidence={"keyword": "海贼王"})
    ok_l3 = ProbeResult(
        status="passed",
        latency_ms=20.0,
        reason="ok",
        evidence={"road_count": 1, "episode_count": 10},
    )

    reports = [
        _make_report(by_name["XfdmNext"], l1=ok_l1, l2=ok_l2, l3=ok_l3, listed_in_index=True),
        _make_report(by_name["ReviveMe"], l1=ok_l1, l2=ok_l2, l3=ok_l3, listed_in_index=False),
        _make_report(
            by_name["BaimaoRedirect"],
            l1=ProbeResult(
                status="passed",
                latency_ms=30.0,
                reason="ok",
                evidence={"status_code": 200, "url": "https://www.bmddm.test/"},
            ),
            l2=ok_l2,
            l3=ProbeResult(status="failed", latency_ms=25.0, reason="no_episodes"),
            listed_in_index=True,
        ),
        _make_report(
            by_name["XfdmOld"],
            l1=ProbeResult(
                status="passed",
                latency_ms=30.0,
                reason="ok",
                evidence={"status_code": 200, "url": "https://next.xifan.test/"},
            ),
            l2=ProbeResult(status="failed", latency_ms=20.0, reason="empty_search_results"),
            l3=ProbeResult(status="skipped", reason="upstream_failed"),
        ),
        _make_report(
            by_name["WafBlocked"],
            l1=ProbeResult(
                status="passed",
                latency_ms=15.0,
                reason="ok",
                evidence={"status_code": 200, "url": "https://waf-site.test/"},
            ),
            l2=ProbeResult(
                status="failed",
                latency_ms=20.0,
                reason="http_403",
                evidence={"waf_hint": "cloudflare_block"},
            ),
            l3=ProbeResult(status="skipped", reason="upstream_failed"),
            listed_in_index=True,
        ),
        _make_report(
            by_name["BrokenChapter"],
            l1=ProbeResult(
                status="passed",
                latency_ms=12.0,
                reason="ok",
                evidence={"status_code": 200, "url": "https://broken-chapter.test/"},
            ),
            l2=ok_l2,
            l3=ProbeResult(
                status="failed",
                latency_ms=18.0,
                reason="no_episodes",
                evidence={
                    "mode": "xpath",
                    "detail_url": "https://broken-chapter.test/d/1",
                    "matched_roads": 2,
                },
            ),
            listed_in_index=True,
        ),
        _make_report(
            by_name["HardDeadActive"],
            l1=ProbeResult(status="failed", latency_ms=40.0, reason="http_404"),
            l2=ProbeResult(status="skipped", reason="upstream_failed"),
            l3=ProbeResult(status="skipped", reason="upstream_failed"),
            listed_in_index=True,
        ),
        _make_report(
            by_name["GeoBlockedActive"],
            l1=ProbeResult(
                status="failed",
                latency_ms=40.0,
                reason="http_403",
                evidence={"status_code": 403, "waf_hint": "cloudflare_block"},
            ),
            l2=ProbeResult(status="skipped", reason="upstream_failed"),
            l3=ProbeResult(status="skipped", reason="upstream_failed"),
            listed_in_index=True,
        ),
    ]

    diag_dir = tmp_path / "diag_out"
    bundle = write_diagnostics(reports, out_dir=diag_dir, rules=rules)

    assert bundle.counts["domain_redirect"] == 2
    assert bundle.counts["anti_crawler"] == 1
    assert bundle.counts["selector_broken"] == 1
    assert bundle.counts["active_dead"] == 2
    assert bundle.counts["healthy_revivable"] == 1

    diag_by_name = {d.name: d for d in bundle.diagnoses}
    assert diag_by_name["BaimaoRedirect"].category == "domain_redirect"
    assert diag_by_name["BaimaoRedirect"].patch_kind == "domain_redirect"
    assert diag_by_name["XfdmOld"].category == "domain_redirect"
    assert diag_by_name["XfdmOld"].superseded_by == "XfdmNext"
    assert diag_by_name["XfdmOld"].patch_kind == "none"

    assert diag_by_name["WafBlocked"].category == "anti_crawler"
    assert diag_by_name["BrokenChapter"].category == "selector_broken"
    assert diag_by_name["BrokenChapter"].sub_reason == "xpath_episode_selector_broken"

    assert diag_by_name["HardDeadActive"].patch_kind == "deprecate_dead"
    assert diag_by_name["GeoBlockedActive"].patch_kind == "none"
    assert diag_by_name["GeoBlockedActive"].sub_reason == "l1_waf_or_geo_http_403"

    # Verify generated .patch files apply cleanly with real `git apply`!
    upstream_patch = diag_dir / "patches" / "upstream-fixes.patch"
    revive_patch = diag_dir / "patches" / "revive-healthy-deprecated.patch"
    assert upstream_patch.is_file()
    assert revive_patch.is_file()

    subprocess.run(
        ["git", "-C", str(repo_dir), "apply", "--check", str(upstream_patch)],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(repo_dir), "apply", str(upstream_patch)],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(repo_dir), "apply", str(revive_patch)],
        check=True,
    )

    baimao_after = json.loads((repo_dir / "BaimaoRedirect.json").read_text(encoding="utf-8"))
    assert baimao_after["baseURL"] == "https://www.bmddm.test/"
    assert baimao_after["searchURL"] == "https://www.bmddm.test/s_all?kw=@keyword"
    assert baimao_after["version"] == "1.1"

    hard_dead_after = json.loads((repo_dir / "HardDeadActive.json").read_text(encoding="utf-8"))
    assert hard_dead_after["deprecated"] is True
    assert list(hard_dead_after.keys())[0] == "deprecated"

    revived_after = json.loads((repo_dir / "ReviveMe.json").read_text(encoding="utf-8"))
    assert "deprecated" not in revived_after


def test_cli_probe_and_offline_build_pipeline(tmp_path: Path) -> None:
    rules_dir = tmp_path / "rules"
    rules_dir.mkdir()
    _write_rule_json(
        rules_dir / "GoodOne.json",
        {
            "deprecated": True,
            "api": "5",
            "name": "GoodOne",
            "version": "1.0",
            "useNativePlayer": True,
            "baseURL": "https://good-cli.test/",
            "searchURL": "https://good-cli.test/s?q=@keyword",
            "searchList": "//li",
            "searchName": "//a",
            "searchResult": "//a",
            "chapterRoads": "//div[@class='road']",
            "chapterResult": "//a",
        },
    )
    _write_rule_json(
        rules_dir / "DeadOne.json",
        {
            "api": "5",
            "name": "DeadOne",
            "version": "1.0",
            "useNativePlayer": True,
            "baseURL": "https://dead-cli.test/",
            "searchURL": "https://dead-cli.test/s?q=@keyword",
            "searchList": "//li",
            "searchName": "//a",
            "searchResult": "//a",
            "chapterRoads": "//div[@class='road']",
            "chapterResult": "//a",
        },
    )

    dist_dir = tmp_path / "dist_pages"
    report_json = dist_dir / "report.json"

    with respx.mock(assert_all_mocked=True) as router:
        router.get("https://good-cli.test/").mock(
            return_value=httpx.Response(200, text="<html>Home</html>")
        )
        router.get("https://good-cli.test/s").mock(
            return_value=httpx.Response(
                200,
                text="<ul><li><a href='/d/1'>EVA</a></li></ul>",
            )
        )
        router.get("https://good-cli.test/d/1").mock(
            return_value=httpx.Response(
                200,
                text="<div class='road'><a href='/p/1'>EP1</a></div>",
            )
        )
        router.get("https://dead-cli.test/").mock(
            return_value=httpx.Response(404, text="Not Found")
        )

        rc = main(
            [
                "probe",
                "--rules",
                str(rules_dir),
                "--out",
                str(report_json),
                "--publish-dir",
                str(dist_dir),
                "--publish-variants",
                "--diagnostics-dir",
                str(dist_dir),
            ]
        )

    assert rc == 0
    assert (dist_dir / "index.json").is_file()
    assert (dist_dir / "GoodOne.json").is_file()
    assert not (dist_dir / "DeadOne.json").exists()
    assert (dist_dir / "diagnostics.json").is_file()
    assert (dist_dir / "diagnostics.md").is_file()
    assert (dist_dir / "patches" / "deprecate-dead-active.patch").is_file()

    # Verify offline `kagaribi build` produces identical pure feed & diagnostics in a fresh dir
    rebuild_dir = tmp_path / "rebuilt"
    rc_build = main(
        [
            "build",
            "--rules",
            str(rules_dir),
            "--report",
            str(report_json),
            "--publish-dir",
            str(rebuild_dir),
            "--publish-variants",
            "--diagnostics-dir",
            str(rebuild_dir),
        ]
    )
    assert rc_build == 0
    rebuilt_idx = json.loads((rebuild_dir / "index.json").read_text(encoding="utf-8"))
    assert [x["name"] for x in rebuilt_idx] == ["GoodOne"]
    assert (rebuild_dir / "patches" / "revive-healthy-deprecated.patch").is_file()
