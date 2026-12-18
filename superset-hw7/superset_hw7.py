#!/usr/bin/env python3
"""Create or check only team15 HW7 assets. Python 3.9+, standard library."""
import argparse
import copy
import datetime as dt
import getpass
from html.parser import HTMLParser
import http.cookiejar
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parent
PREFIX = "team15_hw7_"


class ApiError(RuntimeError):
    pass


def dumps(value):
    return json.dumps(value, ensure_ascii=False)


class Client:
    def __init__(self, base, timeout=30):
        parsed = urllib.parse.urlsplit(base)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
            raise ApiError("Нужен HTTP(S) URL без логина и пароля")
        self.base = base.rstrip("/")
        self.timeout = timeout
        self.token = None
        self.csrf = None
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def request(self, method, path, payload=None):
        headers = {"Accept": "application/json", "Referer": self.base + "/"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        if self.csrf:
            headers["X-CSRFToken"] = self.csrf
        body = None if payload is None else dumps(payload).encode()
        if body is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=body, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=self.timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            # Never echo request bodies, credentials, JWTs or HTML login pages.
            raise ApiError(f"{method} {path.split('?')[0]}: HTTP {exc.code}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ApiError(f"{method} {path.split('?')[0]}: {type(exc).__name__}; проверьте стенд/туннель") from None
        try:
            return json.loads(raw)
        except ValueError:
            raise ApiError(f"{method} {path.split('?')[0]}: ожидался JSON, возможно открылась форма входа") from None

    def login(self, username, password):
        result = self.request("POST", "/api/v1/security/login", {
            "username": username, "password": password, "provider": "db", "refresh": True})
        self.token = result["access_token"]
        try:
            self.csrf = self.request("GET", "/api/v1/security/csrf_token/")["result"]
        except ApiError:
            # Some teaching roles cannot access the CSRF REST endpoint. Establish
            # the ordinary web session and use its own form token instead.
            self.token = None
            class Form(HTMLParser):
                token = None
                def handle_starttag(self, tag, attributes):
                    values = dict(attributes)
                    if tag == "input" and values.get("name") == "csrf_token":
                        self.token = values.get("value")
            with self.opener.open(self.base + "/login/", timeout=self.timeout) as response:
                form = Form()
                form.feed(response.read().decode())
            if not form.token:
                raise ApiError("В форме входа нет CSRF-токена")
            data = urllib.parse.urlencode({"username": username, "password": password,
                                           "csrf_token": form.token}).encode()
            request = urllib.request.Request(self.base + "/login/", data=data,
                headers={"Referer": self.base + "/login/"})
            with self.opener.open(request, timeout=self.timeout) as response:
                if "/login" in urllib.parse.urlsplit(response.url).path:
                    raise ApiError("Вход через веб-форму не выполнен")
                response.read()
            self.csrf = form.token

    def listing(self, resource):
        rows, page = [], 0
        while True:
            query = urllib.parse.quote(f"(page:{page},page_size:100)")
            response = self.request("GET", f"/api/v1/{resource}/?q={query}")
            chunk = response.get("result", [])
            rows.extend(chunk)
            if not chunk or len(rows) >= response.get("count", len(rows)):
                return rows
            page += 1

    def find(self, resource, field, value, predicate=lambda row: True):
        rows = [r for r in self.listing(resource) if r.get(field) == value and predicate(r)]
        if len(rows) > 1:
            raise ApiError(f"Несколько объектов {resource} с именем {value}; разберите дубликаты вручную")
        return rows[0] if rows else None


def metric(spec):
    return {"expressionType": "SQL", "sqlExpression": spec["sql"],
            "label": spec["label"], "hasCustomLabel": True,
            "optionName": "metric_" + spec["label"]}


def chart_payload(spec, dataset_id):
    metrics = [metric(m) for m in spec.get("metrics", [])]
    axis = spec.get("axis")
    columns = spec.get("columns", [axis] if axis else spec.get("groupby", []))
    limit = spec.get("limit", 1000)
    orderby = [[axis, True]] if axis and spec.get("sort_axis") else ([[metrics[0], False]] if metrics else [])
    form = {"datasource": f"{dataset_id}__table", "viz_type": spec["viz"],
            "time_range": "No filter", "adhoc_filters": [], "metrics": metrics,
            "groupby": spec.get("groupby", []), "row_limit": limit,
            "color_scheme": "supersetColors", "show_legend": True,
            "legendType": "scroll", "y_axis_format": spec.get("format", ",.0f"),
            "show_value": spec.get("show_value", True), "rich_tooltip": True,
            "tooltipTimeFormat": "%Y-%m-%d", "x_axis_time_format": "%d.%m.%Y",
            "truncateXAxis": False, "x_axis_label_rotation": 0,
            "x_axis_title": "", "y_axis_title": ""}
    query = {"columns": columns, "metrics": metrics, "filters": [],
             "time_range": "No filter", "row_limit": limit, "orderby": orderby,
             "extras": {"having": "", "where": spec.get("where", "")},
             "is_timeseries": False}
    if spec.get("where"):
        form["adhoc_filters"].append({"expressionType": "SQL", "clause": "WHERE",
                                      "sqlExpression": spec["where"]})
    if spec["viz"] == "big_number_total":
        # The tile header already contains the label. An unset subheader font
        # ratio causes clipping in the teaching server's BigNumber plugin.
        form.update(metric=metrics[0], subheader="", subheader_font_size=0.15,
                    y_axis_format=spec.get("format", ",.0f"), header_font_size=0.5)
    elif spec["viz"].startswith("echarts_timeseries_"):
        form.update(x_axis=axis, x_axis_sort_asc=spec.get("sort_axis", False),
                    x_axis_sort=axis if spec.get("sort_axis") else metrics[0]["label"],
                    orientation=spec.get("orientation", "vertical"),
                    order_desc=not spec.get("sort_axis", False),
                    zoomable=False, stack=False, show_legend=False)
    elif spec["viz"] == "pie":
        form.update(metric=metrics[0], donut=True, labels_outside=True,
                    label_type="key_percent", show_labels=True, number_format=",.0f")
    elif spec["viz"] == "table":
        form.update(query_mode="raw", all_columns=columns, percent_metrics=[],
                    page_length=10, include_search=True, table_timestamp_format="%Y-%m-%d",
                    order_by_cols=[dumps(["pickup_day", True])])
        query["orderby"] = [["pickup_day", True]]
    context = {"datasource": {"id": dataset_id, "type": "table"},
               "queries": [query], "result_format": "json", "result_type": "full", "force": False,
               "form_data": form}
    return {"slice_name": PREFIX + spec["key"], "description": spec["title"],
            "viz_type": spec["viz"], "datasource_id": dataset_id, "datasource_type": "table",
            "params": dumps(form), "query_context": dumps(context)}, context


def layout(config, chart_ids):
    pos = {"DASHBOARD_VERSION_KEY": "v2",
           "ROOT_ID": {"id": "ROOT_ID", "type": "ROOT", "children": ["GRID_ID"]},
           "GRID_ID": {"id": "GRID_ID", "type": "GRID", "children": [], "parents": ["ROOT_ID"]}}
    row_num, used = 0, 12
    for spec in config["charts"]:
        if used + spec["width"] > 12:
            row_num += 1
            row = f"ROW-team15-{row_num}"
            pos["GRID_ID"]["children"].append(row)
            pos[row] = {"id": row, "type": "ROW", "children": [],
                        "parents": ["ROOT_ID", "GRID_ID"], "meta": {"background": "BACKGROUND_TRANSPARENT"}}
            used = 0
        node = "CHART-team15-" + spec["key"]
        pos[row]["children"].append(node)
        pos[node] = {"id": node, "type": "CHART", "children": [],
                     "parents": ["ROOT_ID", "GRID_ID", row],
                     "meta": {"chartId": chart_ids[spec["key"]], "sliceName": PREFIX + spec["key"],
                              "sliceNameOverride": spec["title"], "width": spec["width"], "height": spec["height"]}}
        used += spec["width"]
    # Visible source/period note, not a hidden README-only caveat.
    row = "ROW-team15-note"
    pos["GRID_ID"]["children"].insert(0, row)
    pos[row] = {"id": row, "type": "ROW", "children": ["MARKDOWN-team15-note"],
                "parents": ["ROOT_ID", "GRID_ID"], "meta": {"background": "BACKGROUND_TRANSPARENT"}}
    pos["MARKDOWN-team15-note"] = {"id": "MARKDOWN-team15-note", "type": "MARKDOWN", "children": [],
        "parents": ["ROOT_ID", "GRID_ID", row], "meta": {"width": 12, "height": 16, "code": config["description"]}}
    return pos


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def choose_database(client, explicit):
    rows = client.listing("database")
    if not rows:
        # The student role may list datasets but not connections themselves.
        visible = {r["database"]["id"]: r["database"] for r in client.listing("dataset")
                   if isinstance(r.get("database"), dict) and r["database"].get("id")}
        rows = list(visible.values())
    if explicit is not None:
        if explicit not in [row["id"] for row in rows]:
            raise ApiError("Указанная БД не видна пользователю")
        return explicit
    candidates = [r for r in rows if any(t in r.get("database_name", "").lower()
                                       for t in ["idp", "cloudberry", "greenplum"])]
    if len(candidates) == 1:
        return candidates[0]["id"]
    if len(rows) == 1:
        return rows[0]["id"]
    choices = "; ".join(f'{r["id"]}: {r.get("database_name")}' for r in rows)
    raise ApiError("Укажите --database-id для idp. Доступные подключения: " + choices)


def execute(client, context):
    response = client.request("POST", "/api/v1/chart/data", context)
    results = response.get("result", [])
    if not results or any(r.get("error") or r.get("status") in {"failed", "error"} for r in results):
        raise ApiError("Запрос графика завершился ошибкой; проверьте SQL и доступ к данным")
    return results[0].get("data", [])


def validate_config(config):
    if not config["title"].startswith("team15_") or not config["slug"].startswith("team15-"):
        raise ApiError("Название и slug дашборда должны принадлежать team15")
    for ds in config["datasets"].values():
        if not ds["name"].startswith(PREFIX):
            raise ApiError("Недопустимый префикс датасета")
        path = (ROOT / ds["sql"]).resolve()
        if not path.is_relative_to(ROOT) or not path.is_file():
            raise ApiError("SQL-файл должен находиться в каталоге проекта")
    if len({c["key"] for c in config["charts"]}) != len(config["charts"]):
        raise ApiError("Ключи графиков должны быть уникальны")
    for chart in config["charts"]:
        if chart["dataset"] not in config["datasets"] or not 1 <= chart["width"] <= 12:
            raise ApiError("Неверная ссылка на датасет или ширина графика")


def backup(client, kind, found, report_dir):
    # Save only editable public configuration, never database connection records.
    fields = {"dashboard": ["dashboard_title", "slug", "position_json", "json_metadata", "published"],
              "chart": ["slice_name", "description", "viz_type", "datasource_id", "datasource_type", "params", "query_context", "dashboards"],
              "dataset": ["table_name", "schema", "sql", "main_dttm_col"]}[kind]
    detail = client.request("GET", f'/api/v1/{kind}/{found["id"]}')["result"]
    data = {k: detail[k] for k in fields if k in detail}
    if kind == "chart" and "dashboards" in data:
        data["dashboards"] = [d["id"] if isinstance(d, dict) else d for d in data["dashboards"]]
    path = report_dir / "backups" / f'{kind}-{found["id"]}.json'
    if not path.exists():
        save_json(path, {"kind": kind, "id": found["id"], "payload": data})
    return detail


def run(args, report):
    config = json.loads((ROOT / "dashboard.json").read_text())
    validate_config(config)
    if args.plan:
        report.update(status="plan", dashboard=config,
                      sql={k: (ROOT / v["sql"]).read_text() for k, v in config["datasets"].items()})
        return
    client = Client(args.url)
    password = os.environ.get("SUPERSET_PASSWORD") or getpass.getpass("Пароль Superset (не сохраняется): ")
    client.login(args.username, password)
    database_id = choose_database(client, args.database_id)
    report["database_id"] = database_id
    datasets = {}
    for key, spec in config["datasets"].items():
        found = client.find("dataset", "table_name", spec["name"],
                            lambda r: r.get("database", {}).get("id") == database_id and r.get("schema") == "team15")
        sql = (ROOT / spec["sql"]).read_text().strip().rstrip(";")
        if args.check:
            if not found:
                raise ApiError("Отсутствует датасет " + spec["name"])
        elif found:
            backup(client, "dataset", found, args.output)
            client.request("PUT", f'/api/v1/dataset/{found["id"]}', {"sql": sql})
        else:
            found = client.request("POST", "/api/v1/dataset/", {
                "database": database_id, "schema": "team15", "table_name": spec["name"], "sql": sql})
        datasets[key] = int(found["id"])
        report.setdefault("datasets", {})[key] = {"id": datasets[key], "name": spec["name"]}
    # Query the database before saving a dashboard. Errors never yield a success report.
    validations, contexts = {}, {}
    payloads = {}
    for spec in config["charts"]:
        payload, context = chart_payload(spec, datasets[spec["dataset"]])
        rows = execute(client, context)
        if not rows:
            raise ApiError("Пустой результат графика " + spec["key"])
        validations[spec["key"]] = rows
        contexts[spec["key"]] = context
        payloads[spec["key"]] = payload
    report["chart_results"] = validations
    count = next(iter(validations["trips"][0].values()))
    if int(count) != 100000:
        raise ApiError(f"Ожидались 100000 поездок, получено {count}; проверьте актуальный источник")
    report["source_trip_count"] = int(count)
    dashboard = client.find("dashboard", "slug", config["slug"])
    if args.check:
        if not dashboard:
            raise ApiError("Дашборд не найден")
    elif dashboard:
        backup(client, "dashboard", dashboard, args.output)
    else:
        dashboard = client.request("POST", "/api/v1/dashboard/", {
            "dashboard_title": config["title"], "slug": config["slug"], "published": False})
    dash_id = int(dashboard["id"])
    report["dashboard"] = {"id": dash_id, "title": config["title"],
                           "url": client.base + f"/superset/dashboard/{config['slug']}/"}
    chart_ids = {}
    for spec in config["charts"]:
        payload = payloads[spec["key"]]
        found = client.find("chart", "slice_name", payload["slice_name"])
        if args.check:
            if not found:
                raise ApiError("Отсутствует график " + payload["slice_name"])
            detail = client.request("GET", f'/api/v1/chart/{found["id"]}')["result"]
            saved = json.loads(detail["query_context"])
            execute(client, saved)
        elif found:
            detail = backup(client, "chart", found, args.output)
            previous_dashboards = [d["id"] if isinstance(d, dict) else d for d in detail.get("dashboards", [])]
            payload["dashboards"] = sorted(set(previous_dashboards + [dash_id]))
            client.request("PUT", f'/api/v1/chart/{found["id"]}', payload)
        else:
            payload["dashboards"] = [dash_id]
            found = client.request("POST", "/api/v1/chart/", payload)
        chart_ids[spec["key"]] = int(found["id"])
    report["charts"] = {key: {"id": value, "url": client.base + f"/explore/?slice_id={value}"}
                        for key, value in chart_ids.items()}
    if not args.check:
        client.request("PUT", f"/api/v1/dashboard/{dash_id}", {
            "dashboard_title": config["title"], "slug": config["slug"], "published": True,
            "position_json": dumps(layout(config, chart_ids)),
            "json_metadata": dumps({"color_scheme": "supersetColors", "refresh_frequency": 0,
                                     "timed_refresh_immune_slices": [], "cross_filters_enabled": False})})
    detail = client.request("GET", f"/api/v1/dashboard/{dash_id}")["result"]
    position = json.loads(detail.get("position_json") or "{}")
    saved_ids = {v["meta"]["chartId"] for v in position.values()
                 if isinstance(v, dict) and v.get("type") == "CHART"}
    if saved_ids != set(chart_ids.values()) or not detail.get("published"):
        raise ApiError("Состав сохранённого дашборда не совпал с конфигурацией или он не опубликован")
    report["status"] = "checked" if args.check else "created_and_api_checked"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--plan", action="store_true", help="Только сформировать план, без сети и изменений")
    modes.add_argument("--check", action="store_true", help="Только проверить существующие объекты и запросы")
    parser.add_argument("--url", default=os.environ.get("SUPERSET_URL", "http://127.0.0.1:18088"))
    parser.add_argument("--username", default=os.environ.get("SUPERSET_USERNAME", "student"))
    parser.add_argument("--database-id", type=int, default=None)
    parser.add_argument("--output", type=Path, default=ROOT / "output")
    args = parser.parse_args()
    report = {"timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "status": "started"}
    code = 0
    try:
        run(args, report)
    except (ApiError, KeyError, ValueError, OSError) as exc:
        report.update(status="failed", error=str(exc))
        print("Ошибка:", exc, file=sys.stderr)
        code = 1
    save_json(args.output / ("plan.json" if args.plan else "check.json" if args.check else "run.json"), report)
    print("Статус:", report["status"])
    if isinstance(report.get("dashboard"), dict) and report["dashboard"].get("url"):
        print("Dashboard:", report["dashboard"]["url"])
    return code


if __name__ == "__main__":
    sys.exit(main())
