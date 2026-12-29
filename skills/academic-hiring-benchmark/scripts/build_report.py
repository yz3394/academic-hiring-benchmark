#!/usr/bin/env python3
"""Build local, self-contained hiring reports from a verified JSON ledger (Python 3.9+)."""
import argparse
import calendar
from datetime import date
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

ROLES = {"首位": 0, "共一首位": 0, "后位共一": 1, "通讯": 2, "共同通讯": 2,
         "其他": 3, "待核": 3}
TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "report.html"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fields(row, names):
    for key in names.split():
        require(isinstance(row.get(key), str) and row[key].strip(), f"请补全 {key}")


def interval(stamp):
    """Earliest and latest possible date, without inventing a month or day."""
    require(isinstance(stamp, str) and re.fullmatch(r"\d{4}(-\d\d(-\d\d)?)?", stamp),
            f"日期须为 YYYY、YYYY-MM 或 YYYY-MM-DD，收到 {stamp!r}")
    parts = list(map(int, stamp.split("-")))
    if len(parts) == 3:
        return date(*parts), date(*parts)
    if len(parts) == 2:
        return date(*parts, 1), date(*parts, calendar.monthrange(*parts)[1])
    return date(parts[0], 1, 1), date(parts[0], 12, 31)


def day(stamp):
    lo, hi = interval(stamp)
    require(lo == hi, f"需要完整日期 {stamp}")
    return lo


def check_url(url):
    parsed = urlsplit(url)
    require(parsed.scheme in ("http", "https") and parsed.hostname and
            parsed.username is None and not re.search(r"[\s\\]", url),
            "只支持无凭据的公开 HTTP(S) 链接")


def check_refs(row):
    for label, url in row.get("refs", []):
        require(label.strip(), "来源缺少标签")
        check_url(url)


def paper_ledger(rows):
    unique = {}
    for raw in rows:
        p = dict(raw)
        fields(p, "title journal type")
        roles = p["roles"]
        require(isinstance(roles, list) and roles and all(r in ROLES for r in roles),
                f"无效署名 {roles}")
        z = p.setdefault("zone", None)
        require(z is None or type(z) is int and 1 <= z <= 4, "分区须为整数 1 到 4 或 null")
        if p.setdefault("date", ""):
            interval(p["date"])
        check_refs(p)
        p.setdefault("note", "")
        p.setdefault("url", "")
        doi = p.get("doi", "").strip()
        if not doi and re.match(r"(?i)^https?://(?:dx\.)?doi\.org/", p["url"]):
            doi = urlsplit(p["url"]).path.lstrip("/")
        if doi:
            doi = re.sub(r"(?i)^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", "", doi).strip().lower()
            require(re.fullmatch(r"10\.\d{4,9}/\S+", doi), f"请核 DOI {doi}")
            p["doi"] = doi
            p["url"] = p["url"] or "https://doi.org/" + doi
            key = "doi:" + doi
        else:
            fields(p, "key")
            key = "key:" + p["key"].strip().casefold()
        if p["url"]:
            check_url(p["url"])
        if key in unique:
            require(p == unique[key], f"同篇资料不一致，先核对并合并 {key}")
        else:
            unique[key] = p
    return list(unique.values())


def classify(p, start, end, as_of):
    if p.get("exclude"):
        return "另列 · " + p["exclude"]
    if p["type"] != "英文原研":
        return "文类另列"
    tier = min(ROLES[r] for r in p["roles"])
    if tier == 3:
        return "署名不符或待核"
    if not p["date"]:
        return "日期待核"
    lo, hi = interval(p["date"])
    if hi < start:
        return "早于五年窗口"
    if lo > end:
        return "晚于比较日"
    if lo > as_of:
        return "调查时未发表"
    if lo < start or hi > min(end, as_of):
        return "日期跨界待核"
    if not p["url"]:
        return "论文来源待核"
    return str(tier)


def compare(person, cut, as_of):
    fields(cut, "basis")
    stamp = cut.get("date", "")
    papers = person["papers"]
    out = dict(date=stamp, basis=cut["basis"], start="", counts=None)
    if stamp:
        end = day(stamp)
        year = end.year - 5
        start = date(year, end.month, min(end.day, calendar.monthrange(year, end.month)[1]))
        out["start"] = start.isoformat()
    if person["status"] == "待核" or person["group"] == "待核":
        reason = "身份或事件待核"
    elif not stamp or not person["checked"]:
        reason = "截止日或检索范围待核"
    else:
        tags = [classify(p, start, end, as_of) for p in papers]
        counts = []
        for tiers in ("0", "01", "012"):
            zones = [p["zone"] for p, tag in zip(papers, tags) if tag in tiers]
            counts.append([len(zones), zones.count(1), zones.count(None)])
        return dict(out, counts=counts, why=tags)
    return dict(out, why=[reason] * len(papers))


def prepare(data):
    fields(data, "title since as_of zone_basis")
    first, last = day(data["since"]), day(data["as_of"])
    until = day(data.get("until", data["as_of"]))
    require(first <= until <= last and data["units"], "请核对时间窗口及目标单位")
    data["period"] = f"招聘窗口 {first} 至 {until}"
    units, ids = set(), set()
    for unit in data["units"]:
        fields(unit, "id name decision coverage action")
        require(unit["id"] not in units, "重复单位 ID")
        units.add(unit["id"])
        unit.pop("report", None)
        require(unit["gates"] and all(isinstance(row, list) and len(row) == 3
                and all(isinstance(x, str) and x.strip() for x in row) for row in unit["gates"]),
                "每条准入条件需要条件、结论、依据三个字段")
        check_refs(unit)
    own = 0
    for p in data["people"]:
        fields(p, "id name status group job background assessment")
        pid, status, group = p["id"], p["status"], p["group"]
        require(pid not in ids, f"重复人员 ID {pid}，请先按人合并")
        ids.add(pid)
        require(type(p["checked"]) is bool and isinstance(p["papers"], list)
                and isinstance(p["cuts"], list) and p["cuts"], f"{pid} 请核查台账状态与比较节点")
        if status == "本人":
            own += 1
            require(own == 1 and group == "本人", "本人请只列一条，使用多个比较日")
            p["year"] = p["unit"] = ""
        else:
            require(p["unit"] in units and status in ("拟聘", "到岗", "待核")
                    and group in ("直接", "相邻", "另列", "待核"), f"{pid} 单位或分组错误")
            event = p.get("event", "")
            if event:
                lo, hi = interval(event)
                require(first <= lo and hi <= until or status == "待核" and lo <= until and hi >= first,
                        f"{pid} 事件越界或日期精度不足，应排除或待核")
            else:
                require(status == "待核", f"{pid} 缺少选聘或到岗日期")
            p["year"] = event[:4] or "待核"
            if event and event not in p["job"]:
                p["job"] = f"{event}　{p['job']}"
        check_refs(p)
        p["papers"] = paper_ledger(p["papers"])
        p["cuts"] = [compare(p, cut, last) for cut in p["cuts"]]
    return data


def build(data, target):
    template = TEMPLATE.read_text(encoding="utf-8")
    require(template.count("__DATA_JSON__") == 1, "请检查 HTML 模板")
    target.mkdir(parents=True, exist_ok=False)

    def write(name, report):
        payload = json.dumps(report, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
        (target / name).write_text(template.replace("__DATA_JSON__", payload), encoding="utf-8")
        print(target / name)

    if len(data["units"]) > 1:
        for i, unit in enumerate(data["units"], 1):
            slug = re.sub(r"[^\w-]", "", unit["name"])[:48] or "unit"
            name = f"{i:02}_{slug}.html"
            people = [p for p in data["people"] if p["unit"] in ("", unit["id"])]
            write(name, dict(data, title=unit["name"] + " · 求职竞争力", units=[unit], people=people))
            unit["report"] = name
    write("index.html", data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("output", type=Path, help="新目录，已有目录不会覆盖")
    args = parser.parse_args()
    try:
        build(prepare(json.loads(args.ledger.read_text(encoding="utf-8-sig"))), args.output)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.error(str(error))
