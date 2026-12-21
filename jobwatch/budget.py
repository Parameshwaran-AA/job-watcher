"""Fail closed before spending Tavily credits. One ledger per Mac install, even on key changes."""
from datetime import datetime, timezone
import fcntl
import json
import os
import time
from urllib.request import Request, urlopen

LIMIT = 900  # Keep 100 free credits in reserve on Researcher. Never opt into PAYG.
NAME = "tavily-budget.json"


class Paused(Exception):
    """Only fixed messages (never provider responses or credentials) are shown."""


def month(now):
    return datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m")


def usage(key):
    req = Request("https://api.tavily.com/usage", headers={"Authorization": "Bearer " + key})
    with urlopen(req, timeout=12) as stream:
        return json.loads(stream.read(65536))


def count(value):
    if type(value) is not int or value < 0:
        raise ValueError("Invalid credit count")
    return value


def read(path):
    try:
        row = json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    if not isinstance(row["month"], str) or datetime.strptime(row["month"], "%Y-%m").strftime("%Y-%m") != row["month"]:
        raise ValueError("Invalid month")
    for k in ("used", "limit", "reported", "reserved", "checked"):
        count(row[k])
    if row["used"] < max(row["reserved"], row["reported"]) or row["limit"] > LIMIT or month(row["checked"]) != row["month"]:
        raise ValueError("Inconsistent budget ledger")
    return {k: row[k] for k in ("used", "month", "limit", "reported", "reserved", "checked")}


def summary(directory):
    try:
        prior = read(directory / NAME)
        if prior and prior["month"] == month(time.time()):
            return prior
        return dict(limit=LIMIT, month=month(time.time()))
    except Exception:
        return dict(limit=LIMIT, error="Cannot read usage ledger. Searches paused.")


def reserve(directory, key, amount):
    """Book every attempted Basic request before the first network search, including failures."""
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = directory / NAME
        with (directory / "credit.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            ledger = read(path)
            before = time.time()
            data = usage(key)
            now = time.time()
            period = month(now)
            if month(before) != period or ledger.get("month", "") > period:
                raise Paused("Month changed. Check your Mac clock and try again.")
            account, token = data["account"], data["key"]
            reported = count(account["plan_usage"])
            ceiling = min(LIMIT, count(account["plan_limit"]))
            spent = count(token["usage"])
            if count(account["paygo_usage"]):
                raise Paused("Pay-as-you-go usage detected. Check Tavily billing before continuing.")
            # A lower key cap must also be respected. A null limit means no per-key cap.
            if token["limit"] is not None:
                ceiling = min(ceiling, reported + max(0, count(token["limit"]) - spent))
            prior = ledger if ledger.get("month") == period else {}
            used = max(reported, spent, prior.get("used", 0))
            if not 1 <= count(amount) <= 4:
                raise Paused("Unexpected batch size. Search paused.")
            granted = amount if used + amount <= ceiling else 0
            row = dict(month=period, checked=int(now), limit=ceiling, reported=reported,
                       used=used+granted, reserved=prior.get("reserved", 0)+granted)
            tmp = path.with_suffix(".tmp")
            with tmp.open("w") as out:
                json.dump(row, out)
                out.flush()
                os.fsync(out.fileno())
            tmp.replace(path)
            if not granted:
                raise Paused(f"Credit limit · {used} used or reserved. This sweep needs {amount}. "
                             "Try a smaller sweep or use free board searches.")
            return period
    except Paused:
        raise
    except Exception:
        raise Paused("Cannot verify Tavily usage. No search started. Check the key, connection and budget.") from None
