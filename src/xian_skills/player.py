"""Local, player-supplied daily totals. No device or game data required."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import date, timedelta
from fractions import Fraction
from math import ceil
from pathlib import Path

from xian_skills.errors import XianError


def _amount(value: int) -> int:
    if not 0 <= value <= 10**15:
        raise XianError("资源数量须为 0 到 10^15 之间的整数。")
    return value


def _day(raw: str) -> date:
    try:
        day = date.fromisoformat(raw)
    except ValueError:
        raise XianError("日期请用 YYYY-MM-DD。") from None
    if day.isoformat() != raw or day > date.today():
        raise XianError("请填写今天或更早的日期（YYYY-MM-DD）。")
    return day


def _schema(db: sqlite3.Connection) -> None:
    db.execute("""CREATE TABLE IF NOT EXISTS resources (
        profile TEXT, item TEXT, start TEXT NOT NULL, opening INTEGER NOT NULL, target INTEGER,
        PRIMARY KEY (profile, item))""")
    db.execute("""CREATE TABLE IF NOT EXISTS entries (
        profile TEXT, item TEXT, day TEXT, income INTEGER NOT NULL, expense INTEGER NOT NULL,
        PRIMARY KEY (profile, item, day))""")


def _forecast(balance: int, target: int, rate: Fraction | None, spend: int) -> dict:
    after = balance - _amount(spend)
    affordable = after >= 0
    gap = max(0, target - after) if affordable else None
    days = None
    if affordable:
        if not gap:
            days = 0
        elif rate is not None and rate > 0:
            days = ceil(gap / rate)
    return {
        "spend": spend,
        "affordable": affordable,
        "remaining": after if affordable else None,
        "gap": gap,
        "days": days,
    }


def _report(db, key, *, days=7, daily=None, spends=()) -> dict:
    if not 1 <= days <= 366:
        raise XianError("统计天数须为 1 到 366。")
    resource = db.execute(
        "SELECT start, opening, target FROM resources WHERE profile=? AND item=?", key
    ).fetchone()
    if not resource:
        raise XianError("该角色和资源还没有记录。首次 record 请用 --opening 填写当天期初余额。")
    start, balance, target = resource
    rows = db.execute(
        "SELECT day, income, expense FROM entries WHERE profile=? AND item=? ORDER BY day", key
    ).fetchall()
    end = date.fromisoformat(rows[-1][0])
    count = min(days, (end - date.fromisoformat(start)).days + 1)
    since = (end - timedelta(days=count - 1)).isoformat()
    history = []
    for day, income, expense in rows:
        balance += income - expense
        if balance < 0:
            raise XianError(f"{day} 的账面余额将为负数，请核对期初与每日收支。")
        if day >= since:
            history.append({"date": day, "income": income, "expense": expense, "balance": balance})
    income = sum(row["income"] for row in history)
    expense = sum(row["expense"] for row in history)
    # Missing dates before the selected window also affect the available balance.
    missing = (end - date.fromisoformat(start)).days + 1 - len(rows)
    rate = None
    if daily is not None:
        rate = Fraction(_amount(daily))
    elif not missing and count >= 2:
        rate = Fraction(income - expense, count)
    if spends and target is None:
        raise XianError("比较方案前，请先用 player goal 设置目标。")
    plans = (
        []
        if target is None
        else [_forecast(balance, target, rate, spend) for spend in dict.fromkeys([0, *spends])]
    )
    return {
        "profile": key[0],
        "item": key[1],
        "since": since,
        "as_of": end.isoformat(),
        "balance": balance,
        "income": income,
        "expense": expense,
        "net": income - expense,
        "history": history,
        "missing_days": missing,
        "target": target,
        "plans": plans,
        "daily_net": None if rate is None else float(rate),
        "rate_source": "manual" if daily is not None else "history" if rate is not None else None,
    }


def _update(db, key, args):
    if args.action == "goal":
        if not _amount(args.target):
            raise XianError("目标余额须大于 0。")
        db.execute("UPDATE resources SET target=? WHERE profile=? AND item=?", (args.target, *key))
        return
    day = _day(args.date).isoformat()
    totals = (_amount(args.income), _amount(args.expense))
    resource = db.execute("SELECT start, opening FROM resources WHERE profile=? AND item=?", key).fetchone()
    if resource is None:
        if args.opening is None:
            raise XianError("首次记录请用 --opening 填写当天期初余额。")
        db.execute("INSERT INTO resources VALUES (?, ?, ?, ?, NULL)", (*key, day, _amount(args.opening)))
    else:
        start, opening = resource
        if day < start or (args.opening is not None and day != start):
            raise XianError(f"账本从 {start} 开始，仅首日可设期初余额。")
        if args.opening is not None and args.opening != opening:
            if not args.replace:
                raise XianError("期初余额不同。如需更正，请核对首日收支后加 --replace。")
            db.execute(
                "UPDATE resources SET opening=? WHERE profile=? AND item=?", (_amount(args.opening), *key)
            )
    existing = db.execute(
        "SELECT income, expense FROM entries WHERE profile=? AND item=? AND day=?", (*key, day)
    ).fetchone()
    if existing is not None and existing != totals and not args.replace:
        raise XianError(f"{day} 已记录收入 {existing[0]}、支出 {existing[1]}。更正全天合计请加 --replace。")
    db.execute("INSERT OR REPLACE INTO entries VALUES (?, ?, ?, ?, ?)", (*key, day, *totals))


def _demo() -> dict:
    key = ("演示", "机缘")
    with closing(sqlite3.connect(":memory:")) as db:
        _schema(db)
        db.execute("INSERT INTO resources VALUES (?, ?, '2026-01-01', 1000, 2000)", key)
        for day in ("2026-01-01", "2026-01-02"):
            db.execute("INSERT INTO entries VALUES (?, ?, ?, 150, 50)", (*key, day))
        return {**_report(db, key, spends=[300]), "demo": True}


def run(args, data_dir: Path | None) -> dict:
    if args.action == "demo":
        return _demo()
    if data_dir is None:
        raise XianError("未配置账本数据目录。")
    key = (args.profile.strip(), args.item.strip())
    if any(not name or len(name) > 64 or not name.isprintable() for name in key):
        raise XianError("请用 1–64 个可打印字符填写角色代号和资源名称。")
    path = data_dir / "player" / "ledger.sqlite3"
    if not path.is_file():
        if args.action != "record":
            raise XianError("还没有账本。先用 player record 记账，或用 player demo 体验。")
        # Validate before SQLite can create an empty database for a rejected first entry.
        if args.opening is None:
            raise XianError("首次记录请用 --opening 填写当天期初余额。")
        _day(args.date)
        if _amount(args.opening) + _amount(args.income) < _amount(args.expense):
            raise XianError("期初余额加收入不足以支付当天支出。")
    try:
        if args.action == "plan":
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                db.execute("BEGIN")
                return _report(db, key, days=args.days, daily=args.daily, spends=args.spend)
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            _schema(db)
            _update(db, key, args)
            result = _report(db, key)
            if args.action == "record":
                result["recorded_date"] = args.date
            return result
    except (sqlite3.Error, OSError) as exc:
        raise XianError(f"账本读写失败：{exc}", code=3) from exc


def format_report(result: dict) -> str:
    lines = ["示例数据，不写入个人账本。"] if result.get("demo") else []
    if result.get("recorded_date"):
        lines.append(f"已记录 {result['recorded_date']} 的全天合计。")
    lines.append(
        f"{result['profile']} · {result['item']}：截至 {result['as_of']} 账面余额 {result['balance']}"
    )
    lines.append(
        f"从 {result['since']} 起共记录 {len(result['history'])} 天："
        f"收入 {result['income']}，支出 {result['expense']}，净增 {result['net']}。"
    )
    if result["missing_days"]:
        lines.append(f"整个账本有 {result['missing_days']} 天未记，余额可能不完整，请补记。")
    if result["target"] is not None:
        lines.append(f"目标余额 {result['target']}。")
        if result["daily_net"] is None:
            lines.append("至少连续记录两天并补齐缺口，或用 --daily 指定假设日净增。")
        else:
            source = "手动假设" if result["rate_source"] == "manual" else "历史均值"
            lines.append(f"按日净增 {result['daily_net']:g}（{source}）从最后记录日估算。")
        for plan in result["plans"]:
            label = f"先花 {plan['spend']}" if plan["spend"] else "不额外花费"
            if not plan["affordable"]:
                lines.append(f"{label}：余额不足。")
            elif not plan["gap"]:
                lines.append(f"{label}：已达标。")
            else:
                eta = f"预计还需 {plan['days']} 天" if plan["days"] else "暂无法预计达标时间"
                lines.append(f"{label}：还差 {plan['gap']}，{eta}。")
    return "\n".join(lines)
