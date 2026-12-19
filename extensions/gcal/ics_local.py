#!/usr/bin/env python3
"""Offline ICS machinery for the calendar wrapper.

Extracted verbatim from the former gcal.py when the Google OAuth and
CalDAV network backends were removed (owner decision 2026-12-19). Only
backend-independent, stdlib-only pieces live here: ICS parsing, timezone
resolution, free-slot computation. No network, no credentials.
"""
import re
from datetime import datetime, timezone, timedelta

HTTP_TIMEOUT = 30


def _parse_dt(s):
    """ISO-8601 -> aware datetime (Z or offset; naive treated as UTC)."""
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def free_slots(busy, tmin, tmax):
    """Sorted gaps between busy intervals inside [tmin, tmax]."""
    lo, hi = _parse_dt(tmin), _parse_dt(tmax)
    ivs = sorted((_parse_dt(b["start"]), _parse_dt(b["end"]))
                 for b in busy)
    out, cur = [], lo
    for s, e in ivs:
        if s > cur:
            out.append({"start": cur.isoformat(), "end": s.isoformat()})
        cur = max(cur, e)
    if cur < hi:
        out.append({"start": cur.isoformat(), "end": hi.isoformat()})
    return out


_ICS_DT = re.compile(
    r"^(?P<d>\d{8})(?:T(?P<t>\d{6})(?P<z>Z)?)?$")

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover - py<3.9
    ZoneInfo = None
    ZoneInfoNotFoundError = KeyError

_tz_cache = {}


def _tz(name, warnings):
    if name in _tz_cache:
        return _tz_cache[name]
    try:
        tz = ZoneInfo(name) if ZoneInfo else None
        if tz is None:
            raise ZoneInfoNotFoundError(name)
    except Exception:
        warnings.append(f"TZID {name!r} unresolved; assumed UTC")
        tz = timezone.utc
    _tz_cache[name] = tz
    return tz


def _ics_dt(value, params, warnings):
    """Parse an ICS DATE/DATE-TIME property.

    params: raw ';'-separated parameter string (TZID=, VALUE=).
    Returns (all_day, dt) - all_day True for VALUE=DATE or bare
    YYYYMMDD; dt is an aware UTC datetime (floating times assumed UTC
    with a warning; TZID resolved via zoneinfo/tzdata when present).
    """
    m = _ICS_DT.match(value.strip())
    if not m:
        return False, None
    d, t, z = m.group("d"), m.group("t"), m.group("z")
    p = {}
    for seg in params.split(";"):
        k, _, v = seg.partition("=")
        if v:
            p[k.strip().upper()] = v.strip()
    if t is None or p.get("VALUE") == "DATE":
        return True, datetime.strptime(d, "%Y%m%d").replace(
            tzinfo=timezone.utc)
    dt = datetime.strptime(d + t, "%Y%m%d%H%M%S")
    if z:
        return False, dt.replace(tzinfo=timezone.utc)
    tzid = p.get("TZID")
    if tzid:
        return False, dt.replace(tzinfo=_tz(tzid, warnings)
                                 ).astimezone(timezone.utc)
    warnings.append("floating time (no Z/TZID) assumed UTC")
    return False, dt.replace(tzinfo=timezone.utc)


def _unfold(text):
    lines = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    return lines


def ics_busy(text):
    """Parse VEVENTs from unfolded .ics text.

    Returns {"busy": [{start,end}], "all_day": [{summary,start,end}],
    "recurring": <RRULE count>, "warnings": [...]}.

    Semantics aligned with the api path (issue #397): all-day VEVENTs
    are informational, never full-day busy. TZID parameters convert via
    zoneinfo (#396). RRULE/EXDATE are NOT expanded (stdlib-only): each
    recurring VEVENT contributes only its DTSTART instance and is
    counted in "recurring" so callers can warn (#398).
    """
    busy, all_day, warnings = [], [], []
    recurring = 0
    cur = {}
    in_ev = False
    for line in _unfold(text):
        head, _, val = line.partition(":")
        parts = head.split(";")
        prop = parts[0].upper()
        params = ";".join(parts[1:])
        if prop == "BEGIN" and val.upper() == "VEVENT":
            in_ev, cur = True, {}
        elif prop == "END" and val.upper() == "VEVENT":
            if cur.get("transp") != "TRANSPARENT":
                if cur.get("all_day") and cur.get("start"):
                    end = cur.get("end") or (
                        cur["start"] + timedelta(days=1))
                    all_day.append({
                        "summary": cur.get("summary"),
                        "start": cur["start"].date().isoformat(),
                        "end": end.date().isoformat()})
                elif cur.get("start") and cur.get("end") \
                        and cur["end"] > cur["start"]:
                    busy.append({"start": cur["start"].isoformat(),
                                 "end": cur["end"].isoformat()})
            in_ev = False
        elif not in_ev:
            continue
        elif prop == "RRULE":
            recurring += 1
        elif prop == "TRANSP":
            cur["transp"] = val.upper()
        elif prop == "SUMMARY":
            cur["summary"] = val
        elif prop in ("DTSTART", "DTEND"):
            all_day_flag, dt = _ics_dt(val, params, warnings)
            if dt is not None:
                key = ("start" if prop == "DTSTART" else "end")
                cur[key] = dt
                if prop == "DTSTART":
                    cur["all_day"] = all_day_flag
    # de-duplicate identical floating-time warnings
    seen, uniq = set(), []
    for w in warnings:
        if w not in seen:
            seen.add(w)
            uniq.append(w)
    return {"busy": busy, "all_day": all_day, "recurring": recurring,
            "warnings": uniq}
