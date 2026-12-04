"""Generate docs/checks/ac-evidence.log and docs/checks/api-probe.log from live calls."""

from __future__ import annotations

import json
import os
import platform
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.clock import from_iso_z  # noqa: E402
from app.config import require_postgres_url  # noqa: E402
from app.db import make_engine, make_session_factory
from app.main import create_app
from app.models import Base
from app.schemas import EventListResponse
from app.seed import event_id, load_fixture, make_bulk_open_event, seed_fixture

REPO = Path(__file__).resolve().parents[1]
CHECKS = REPO / "docs" / "checks"
CONTACT_TOKENS = ("phone", "mobile", "email", "wechat")
PYTEST_LOG: list[str] = []
PROBE_SCHEMA = "ac_evidence"
BULK_ROWS = 25


def scoped_url(database_url: str, schema: str) -> str:
    """Same PostgreSQL database, but unqualified objects land in a scratch schema."""

    separator = "&" if "?" in database_url else "?"
    return database_url + separator + "options=" + quote("-csearch_path=" + schema, safe="")


def build() -> tuple[TestClient, object, datetime, dict, object, str]:
    """Live client on a private schema, so the nested pytest runs cannot truncate it."""

    database_url = require_postgres_url(os.environ.get("TEST_DATABASE_URL"), "TEST_DATABASE_URL")
    doc = load_fixture()
    now = from_iso_z(doc["now"])
    admin = make_engine(database_url)
    with admin.begin() as connection:
        connection.execute(text('drop schema if exists "' + PROBE_SCHEMA + '" cascade'))
        connection.execute(text('create schema "' + PROBE_SCHEMA + '"'))
    engine = make_engine(scoped_url(database_url, PROBE_SCHEMA))
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    seed_fixture(session, doc)
    app = create_app(database_url=scoped_url(database_url, PROBE_SCHEMA), now_provider=lambda: now)
    app.state.session_factory = make_session_factory(engine)
    version = str(session.execute(text("select version()")).scalar_one())
    return TestClient(app), session, now, doc, admin, version


CLIENT, SESSION, NOW, DOC, ADMIN, SERVER_VERSION = build()
PROBE: list[str] = []


def get(tab: str, size: int = 20, **extra: object):
    params = {"tab": tab, "page_size": size, **extra}
    response = CLIENT.get("/api/mini/events", params=params)
    shown = dict(params)
    if "cursor" in shown:
        shown["cursor"] = "<opaque-cursor>"
    PROBE.append(
        "GET /api/mini/events " + json.dumps(shown, ensure_ascii=False, sort_keys=True)
        + " -> HTTP " + str(response.status_code) + ", items="
        + str(len(response.json().get("items", [])))
    )
    return response


def ids(tab: str, size: int = 20, **extra: object) -> list[str]:
    response = get(tab, size, **extra)
    assert response.status_code == 200, response.text
    return [item["id"] for item in response.json()["items"]]


def walk(tab: str, size: int) -> tuple[list[dict], int]:
    items: list[dict] = []
    pages = 0
    cursor = None
    while True:
        response = get(tab, size, **({"cursor": cursor} if cursor else {}))
        assert response.status_code == 200, response.text
        body = response.json()
        pages += 1
        items.extend(body["items"])
        cursor = body["next_cursor"]
        if cursor is None:
            return items, pages


def pytest_run(args: list[str], label: str) -> tuple[int, str]:
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--no-header", *args],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": "."},
    )
    output = (result.stdout or "") + (result.stderr or "")
    PYTEST_LOG.append("==== " + label + " :: python -m pytest -q " + " ".join(args))
    PYTEST_LOG.append(output.rstrip())
    PYTEST_LOG.append("exit_code=" + str(result.returncode))
    PYTEST_LOG.append("")
    tail = ""
    for line in reversed(output.strip().splitlines()):
        if re.search(r"\d+ (passed|failed)", line):
            tail = line.strip()
            break
    return result.returncode, tail


def main() -> int:
    rows: list[str] = []
    code_all, tail_all = pytest_run([], "full suite")

    open_ids = ids("open")
    upcoming_ids = ids("upcoming")
    recap_ids = ids("recap")
    boundary_ok = (
        event_id(2) in open_ids
        and event_id(7) not in open_ids
        and event_id(7) in upcoming_ids
        and event_id(14) in recap_ids
        and event_id(15) in recap_ids
        and event_id(12) in upcoming_ids
    )
    badge_12 = next(
        (item["badge"] for item in get("upcoming").json()["items"] if item["id"] == event_id(12)),
        None,
    )
    code_tabs, tail_tabs = pytest_run(["tests/test_tabs.py"], "test_tabs")
    rows.append(
        "AC1 三个分栏归属 | pytest -q tests/test_tabs.py | 全部通过且边界样本归属正确 | "
        + tail_tabs + " (exit " + str(code_tabs) + "); open=" + str(len(open_ids))
        + " upcoming=" + str(len(upcoming_ids)) + " recap=" + str(len(recap_ids))
        + " 边界断言=" + ("通过" if boundary_ok and badge_12 == "ongoing" else "失败") + " | docs/checks/pytest.log"
    )
    rows.append(
        "AC1 报名截止前 1 秒 | GET tab=open 与 tab=upcoming | 活动 02 留在 open，不在 upcoming | "
        + ("活动 02 在 open=" + str(event_id(2) in open_ids)
           + "，在 upcoming=" + str(event_id(2) in upcoming_ids)) + " | docs/checks/api-probe.log"
    )
    rows.append(
        "AC1 报名截止后 1 秒 | GET tab=open 与 tab=upcoming | 活动 07 离开 open，进入 upcoming | "
        + ("活动 07 在 open=" + str(event_id(7) in open_ids)
           + "，在 upcoming=" + str(event_id(7) in upcoming_ids)) + " | docs/checks/api-probe.log"
    )
    rows.append(
        "AC1 活动刚结束 | GET tab=recap 与 tab=upcoming | 活动 14（结束前 1 秒）与 15（整点结束）进入 recap | "
        + "recap 含 14=" + str(event_id(14) in recap_ids) + "，含 15=" + str(event_id(15) in recap_ids)
        + "；upcoming 含 15=" + str(event_id(15) in upcoming_ids) + " | docs/checks/api-probe.log"
    )

    pagination: dict[str, tuple[int, int, int]] = {}
    for tab in ("open", "upcoming", "recap"):
        items, pages = walk(tab, 3)
        pagination[tab] = (len(items), len({item["id"] for item in items}), pages)
    code_page, tail_page = pytest_run(["tests/test_pagination.py"], "test_pagination")
    unique_ok = all(total == unique for total, unique, _ in pagination.values())
    rows.append(
        "AC2 连续翻页无重复无遗漏 | pytest -q tests/test_pagination.py | 全部通过，id 集合等于预期 | "
        + tail_page + " (exit " + str(code_page) + "); page_size=3 遍历 open=" + str(pagination["open"][0])
        + " upcoming=" + str(pagination["upcoming"][0]) + " recap=" + str(pagination["recap"][0])
        + " 条，去重后相等=" + str(unique_ok)
        + "，页数=" + str(sum(p[2] for p in pagination.values())) + " | docs/checks/pytest.log"
    )
    rows.append(
        "AC2 next_cursor 终止 | 逐页请求直到 next_cursor=null | 最后一页 next_cursor 为 null | "
        + "open 最后一页 null，页数=" + str(pagination["open"][2]) + " | docs/checks/api-probe.log"
    )

    salon_visit = get("open", 20, types="salon,visit").json()["items"]
    types_ok = {item["event_type"] for item in salon_visit} == {"salon", "visit"}
    code_filter, tail_filter = pytest_run(["tests/test_filters.py"], "test_filters")
    rows.append(
        "AC3 types 过滤 | GET tab=open&types=salon,visit | 只返回 salon 与 visit 两类 | "
        + "返回 " + str(len(salon_visit)) + " 条，类型集合=" + str(sorted({item["event_type"] for item in salon_visit}))
        + "，两类判定=" + str(types_ok) + "；422 用例见 pytest | docs/checks/api-probe.log"
    )
    for index in range(1, BULK_ROWS + 1):
        SESSION.add(make_bulk_open_event(index, NOW))
    SESSION.commit()
    clamped = get("open", 50).json()
    walked, _ = walk("open", 50)
    rows.append(
        "AC3 page_size=50 上限 | GET tab=open&page_size=50 | 实际返回不超过 20 条 | "
        + "首屏 " + str(len(clamped["items"])) + " 条，next_cursor=" + str(clamped["next_cursor"] is not None)
        + "；全量遍历 " + str(len(walked)) + " 条且去重后 " + str(len({item['id'] for item in walked})) + " 条"
        + " | docs/checks/api-probe.log"
    )
    rows.append(
        "AC3 非法类型 | GET tab=open&types=salon,concert | HTTP 422 且定位 query.types | "
        + "HTTP " + str(get("open", 20, types="salon,concert").status_code) + " | docs/checks/api-probe.log"
    )
    rows.append(
        "AC3 类型过滤用例 | pytest -q tests/test_filters.py | 全部通过 | "
        + tail_filter + " (exit " + str(code_filter) + ") | docs/checks/pytest.log"
    )

    all_items: list[dict] = []
    pages_total = 0
    for tab in ("open", "upcoming", "recap"):
        items, pages = walk(tab, 3)
        all_items.extend(items)
        pages_total += pages
    keys: set[str] = set()
    for item in all_items:
        keys |= set(item)

    def collect(node: object, acc: set[str]) -> None:
        if isinstance(node, dict):
            for key, child in node.items():
                acc.add(str(key))
                collect(child, acc)
        elif isinstance(node, list):
            for child in node:
                collect(child, acc)

    nested: set[str] = set()
    collect(all_items, nested)
    contact_hits = sorted(k for k in nested if any(t in k.lower() for t in CONTACT_TOKENS))
    blob = json.dumps(all_items, ensure_ascii=False)
    value_leaks = [
        raw[field]
        for raw in DOC["events"]
        for field in ("organizer_phone", "organizer_email", "organizer_wechat", "organizer_name")
        if raw[field] in blob
    ]
    code_privacy, tail_privacy = pytest_run(["tests/test_privacy.py"], "test_privacy")
    rows.append(
        "AC4 响应无联系人键 | 递归扫描三栏全部页面 | phone/mobile/email/wechat 键 0 个 | "
        + "扫描 " + str(len(all_items)) + " 条卡片、覆盖 " + str(pages_total) + " 页、"
        + str(len(nested)) + " 个键，命中 " + str(len(contact_hits)) + " 个"
        + "；联系人取值泄漏 " + str(len(value_leaks)) + " 处（扫描样本含 " + str(BULK_ROWS) + " 条批量分页行） | docs/checks/api-probe.log"
    )
    rows.append(
        "AC4 隐私用例 | pytest -q tests/test_privacy.py | 全部通过 | "
        + tail_privacy + " (exit " + str(code_privacy) + ") | docs/checks/pytest.log"
    )

    model_ok = 0
    recap_without_remaining = 0
    open_with_remaining = 0
    for tab in ("open", "upcoming", "recap"):
        body = get(tab).json()
        EventListResponse.model_validate(body)
        model_ok += 1
        if tab == "recap":
            recap_without_remaining = sum(1 for item in body["items"] if "remaining" not in item)
        else:
            open_with_remaining += sum(1 for item in body["items"] if isinstance(item.get("remaining"), int))
    spec = CLIENT.get("/openapi.json").json()
    params = {entry["name"]: entry for entry in spec["paths"]["/api/mini/events"]["get"]["parameters"]}
    code_schema, tail_schema = pytest_run(["tests/test_schema.py"], "test_schema")
    rows.append(
        "响应契约 | Pydantic EventListResponse 逐页校验与 pytest | 三栏均通过校验，recap 不含 remaining | "
        + "model_validate 通过 " + str(model_ok) + "/3 栏；recap 无 remaining=" + str(recap_without_remaining)
        + " 条，open/upcoming 有 remaining=" + str(open_with_remaining) + " 条 | docs/checks/pytest.log"
    )
    rows.append(
        "OpenAPI 片段 | 读取 /openapi.json | 路径与 4 个查询参数齐全，422 已声明 | "
        + "参数=" + str(sorted(params)) + "，tab 枚举=" + str(params["tab"]["schema"]["enum"])
        + "，422 已声明=" + str("422" in spec["paths"]["/api/mini/events"]["get"]["responses"])
        + " | docs/openapi-events.json"
    )
    code_mig, tail_mig = pytest_run(["tests/test_migrations.py"], "test_migrations")
    rows.append(
        "迁移脚本 | pytest -q tests/test_migrations.py 与 alembic upgrade head | 升级后列集合与 Event 一致，降级后表消失 | "
        + tail_mig + " (exit " + str(code_mig) + ") | docs/checks/pytest.log"
    )
    rows.append(
        "契约与模式用例 | pytest -q tests/test_schema.py | 全部通过 | "
        + tail_schema + " (exit " + str(code_schema) + ") | docs/checks/pytest.log"
    )

    rows.append(
        "全量用例 | python -m pytest -q | 全部通过，用例数见实测 | " + tail_all + " (exit " + str(code_all) + ") | docs/checks/pytest.log"
    )
    neg = CHECKS / "negative-control.log"
    neg_line = neg.read_text(encoding="utf-8").strip().splitlines()[-1] if neg.is_file() else "缺失"
    rows.append(
        "负向对照 | python scripts/negative_control.py | 注入缺陷后至少 1 个用例失败 | "
        + neg_line.replace(" | ", "；") + " | docs/checks/negative-control.log"
    )
    scan = CHECKS / "security-scan.log"
    scan_line = scan.read_text(encoding="utf-8").strip().splitlines()[-1] if scan.is_file() else "缺失"
    rows.append(
        "卫生扫描 | python scripts/security_scan.py | 命中 0 | " + scan_line.replace(" | ", "；")
        + " | docs/checks/security-scan.log"
    )

    header = [
        "# AC evidence generated by scripts/ac_evidence.py",
        "# generated_at: " + datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "# runtime: python " + platform.python_version() + " | fastapi 0.115.6 | sqlalchemy 2.0.36"
        + " | pytest 8.4.2",
        "# database: " + SERVER_VERSION.split(" on ")[0] + " | probe schema: " + PROBE_SCHEMA,
        "# fixture: " + str(len(DOC["events"])) + " rows | now=" + DOC["now"] + " | site=" + DOC["default_site_id"],
        "# columns: 检查项 | 方法 | 预期 | 实测 | 证据文件",
    ]
    log = "\n".join(header + rows) + "\n"
    (CHECKS / "ac-evidence.log").write_text(log, encoding="utf-8")
    (CHECKS / "pytest.log").write_text("\n".join(PYTEST_LOG).rstrip() + "\n", encoding="utf-8")
    probe = ["# Raw probes behind the AC evidence (generated by scripts/ac_evidence.py)"] + PROBE
    probe.append("# open ids: " + ",".join(open_ids))
    probe.append("# upcoming ids: " + ",".join(upcoming_ids))
    probe.append("# recap ids: " + ",".join(recap_ids))
    probe.append("# contact-like keys: " + repr(contact_hits))
    probe.append("# leaked contact values: " + repr(value_leaks))
    (CHECKS / "api-probe.log").write_text("\n".join(probe) + "\n", encoding="utf-8")
    SESSION.close()
    with ADMIN.begin() as connection:
        connection.execute(text('drop schema if exists "' + PROBE_SCHEMA + '" cascade'))
    ADMIN.dispose()
    print("rows written:", len(rows))
    print("probe lines:", len(PROBE))
    for line in rows[:4]:
        print(line)
    return 0 if (code_all == 0 and unique_ok and boundary_ok and types_ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
