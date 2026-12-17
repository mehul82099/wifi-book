#!/usr/bin/env python3
"""wifi-book: which cafés, hotels and airports actually work for a call.

A place's WiFi is a number, not a feeling. This keeps the speed tests you run
where you sit (down, up, latency, whether it dropped) and reports per place
what it really gives you: averages, the worst test, dropouts, and flags for an
upload too weak for a call or a latency too high for one.

Zero dependencies, Python 3.9+. Data is one JSON file, replaced atomically.
"""
import argparse
import json
import os
import re
import sys
import tempfile
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

DEFAULT_FILE = "wifi-book.json"


class BookError(Exception):
    pass


def parse_date(text):
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise BookError("bad date %r, use YYYY-MM-DD" % text)


def parse_time(text):
    try:
        return datetime.strptime(text, "%H:%M").time()
    except ValueError:
        raise BookError("bad time %r, use HH:MM (24-hour)" % text)


def parse_mbps(text, label):
    """Speed in Mbps to hundredths. Rejects negatives and >2 decimals."""
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise BookError("bad %s %r" % (label, text))
    if not value.is_finite() or value < 0:
        raise BookError("%s must be zero or more: %r" % (label, text))
    if value != value.quantize(Decimal("0.01")):
        raise BookError("%s has more than 2 decimals: %r" % (label, text))
    return int(value * 100)


def parse_ms(text):
    try:
        value = int(text)
    except (TypeError, ValueError):
        raise BookError("bad latency %r, use whole milliseconds" % text)
    if value < 0:
        raise BookError("latency must be zero or more")
    return value


def fmt_mbps(hundredths):
    return "%.2f Mbps" % (hundredths / 100.0)


def fmt_avg(hundredths):
    value = Decimal(hundredths) / Decimal(100)
    return "%.1f" % value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def tests_text(count):
    return "1 test" if count == 1 else "%d tests" % count


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not s:
        raise BookError("name needs letters or digits")
    return s


def load(path):
    if not os.path.exists(path):
        return {"places": {}, "tests": [], "next_test": 1}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise BookError("cannot read %s: %s" % (path, exc))
    for key in ("places", "tests", "next_test"):
        if key not in data:
            raise BookError("%s is not a wifi-book file" % path)
    return data


def save(path, data):
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".wifi-book-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def find_place(data, name):
    key = slug(name)
    if key not in data["places"]:
        raise BookError("no place %r, add it first" % name)
    return key


def cmd_place(data, args):
    key = slug(args.name)
    if key in data["places"]:
        raise BookError("place %r already exists" % key)
    data["places"][key] = {
        "name": args.name,
        "city": args.city or "",
        "note": args.note or "",
    }
    print("place %s: %s%s" % (key, args.name, ", %s" % args.city if args.city else ""))


def cmd_test(data, args):
    key = find_place(data, args.place)
    down = parse_mbps(args.down, "download")
    up = parse_mbps(args.up, "upload")
    latency = parse_ms(args.latency) if args.latency is not None else None
    if args.dropped not in ("yes", "no"):
        raise BookError("--dropped must be yes or no")
    test_id = "t%d" % data["next_test"]
    data["next_test"] += 1
    data["tests"].append({
        "id": test_id,
        "place": key,
        "date": parse_date(args.on).isoformat(),
        "at": parse_time(args.at).strftime("%H:%M"),
        "down": down,
        "up": up,
        "latency": latency,
        "dropped": args.dropped == "yes",
    })
    print("test %s for %s: down %s, up %s on %s %s"
          % (test_id, key, fmt_mbps(down), fmt_mbps(up),
             data["tests"][-1]["date"], data["tests"][-1]["at"]))


def cmd_report(data, args):
    start = parse_date(args.from_)
    end = parse_date(args.to)
    if end < start:
        raise BookError("--to %s is before --from %s" % (end.isoformat(), start.isoformat()))
    min_up = parse_mbps(args.min_up, "min-up") if args.min_up is not None else 300
    max_latency = parse_ms(args.max_latency) if args.max_latency is not None else 150
    wanted = slug(args.place) if args.place else None
    tests = [t for t in data["tests"]
             if start <= parse_date(t["date"]) <= end and (wanted is None or t["place"] == wanted)]
    print("wifi-book report %s to %s" % (start.isoformat(), end.isoformat()))
    print("Only what you logged is counted. These are your own speed tests, not a coverage map.")
    if not tests:
        print("no tests in this window")
        return
    by_place = {}
    for test in tests:
        by_place.setdefault(test["place"], []).append(test)
    rows = []
    for key, items in by_place.items():
        downs = [t["down"] for t in items]
        ups = [t["up"] for t in items]
        latencies = [t["latency"] for t in items if t["latency"] is not None]
        rows.append({
            "key": key,
            "place": data["places"][key],
            "items": items,
            "downs": downs,
            "ups": ups,
            "avg_down": sum(downs) // len(downs),
            "avg_up": sum(ups) // len(ups),
            "worst_down": min(downs),
            "avg_latency": (sum(latencies) // len(latencies)) if latencies else None,
            "dropped": sum(1 for t in items if t["dropped"]),
        })
    rows.sort(key=lambda r: (-r["avg_down"], r["key"]))
    print("")
    print("place, tests, average down, average up, worst down, dropouts:")
    for row in rows:
        line = "  %s (%s): %s, avg down %s Mbps, avg up %s Mbps, worst %s" % (
            row["key"], row["place"]["name"], tests_text(len(row["items"])),
            fmt_avg(row["avg_down"]), fmt_avg(row["avg_up"]), fmt_mbps(row["worst_down"]))
        if row["avg_latency"] is not None:
            line += ", latency %d ms" % row["avg_latency"]
        if row["dropped"]:
            line += ", %d dropout(s)" % row["dropped"]
        print(line)
    flags = []
    for row in rows:
        if row["avg_up"] < min_up:
            flags.append("WEAK UPLOAD: %s averages %s Mbps up, under %s"
                         % (row["key"], fmt_avg(row["avg_up"]), fmt_mbps(min_up)))
        if row["avg_latency"] is not None and row["avg_latency"] > max_latency:
            flags.append("HIGH LATENCY: %s averages %d ms, over %d ms"
                         % (row["key"], row["avg_latency"], max_latency))
        if row["dropped"]:
            flags.append("DROPPED CONNECTION: %s logged %d dropout(s)"
                         % (row["key"], row["dropped"]))
        if len(row["items"]) == 1:
            flags.append("SINGLE TEST: %s tested once, so it is not a pattern yet" % row["key"])
    if flags:
        print("")
        print("flags:")
        for flag in flags:
            print("  ! %s" % flag)


def build_parser():
    p = argparse.ArgumentParser(prog="wifi_book.py",
                                description="Which places actually work for a call.")
    p.add_argument("--file", default=DEFAULT_FILE, help="data file (default %s)" % DEFAULT_FILE)
    sub = p.add_subparsers(dest="command", required=True)

    pl = sub.add_parser("place", help="add a place")
    pl.add_argument("name")
    pl.add_argument("--city")
    pl.add_argument("--note")

    t = sub.add_parser("test", help="log one speed test")
    t.add_argument("place")
    t.add_argument("--on", required=True, help="date YYYY-MM-DD")
    t.add_argument("--at", required=True, help="time HH:MM")
    t.add_argument("--down", required=True, help="download Mbps")
    t.add_argument("--up", required=True, help="upload Mbps")
    t.add_argument("--latency", help="milliseconds")
    t.add_argument("--dropped", required=True, choices=["yes", "no"],
                   help="did the connection drop during your session")

    r = sub.add_parser("report", help="per-place averages and flags")
    r.add_argument("--from", dest="from_", required=True, help="start date YYYY-MM-DD")
    r.add_argument("--to", required=True, help="end date YYYY-MM-DD")
    r.add_argument("--min-up", help="upload floor for a call, in Mbps (default 3)")
    r.add_argument("--max-latency", help="latency ceiling for a call, in ms (default 150)")
    r.add_argument("place", nargs="?", help="only this place")
    return p


HANDLERS = {
    "place": cmd_place,
    "test": cmd_test,
    "report": cmd_report,
}


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        data = load(args.file)
        HANDLERS[args.command](data, args)
        if args.command in ("place", "test"):
            save(args.file, data)
    except BookError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
