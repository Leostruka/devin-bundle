"""gcal extension (ICS-only): ics parsing, free slots, roteiro packing, CLI.

Migrated from test_gcal.py when the Google OAuth and CalDAV network
backends were removed (owner decision 2026-12-19, Rule 25 recorded in
the self-improvement ledger): every offline-path test was preserved and
adapted; network-backend coverage left with the backends it tested.
"""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "extensions", "gcal"))
import ics_local  # noqa: E402
import plan  # noqa: E402

WRAPPER = os.path.join(ROOT, "extensions", "gcal", "wrapper.py")


def _tz_available():
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo("America/Sao_Paulo")
        return True
    except Exception:
        return False


needs_tzdata = pytest.mark.skipif(
    not _tz_available(), reason="zoneinfo tzdata unavailable")

ICS = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
DTSTART:20261106T090000Z
DTEND:20261106T100000Z
SUMMARY:standup
END:VEVENT
BEGIN:VEVENT
DTSTART;TZID=America/Sao_Paulo:20261106T140000
DTEND;TZID=America/Sao_Paulo:20261106T153000
SUMMARY:focus
END:VEVENT
BEGIN:VEVENT
DTSTART:20261106T110000Z
DTEND:20261106T113000Z
SUMMARY:a very long event summary that keeps
 going on a folded continuation line
END:VEVENT
BEGIN:VEVENT
DTSTART;VALUE=DATE:20261107
DTEND;VALUE=DATE:20261108
SUMMARY:all day
END:VEVENT
END:VCALENDAR
"""


@needs_tzdata
def test_ics_busy_parses_utc_tzid_folded_allday():
    res = ics_local.ics_busy(ICS)
    busy = res["busy"]
    assert len(busy) == 3  # 2 timed + all-day moved out of busy
    starts = sorted(b["start"] for b in busy)
    assert starts[0] == "2026-11-06T09:00:00+00:00"
    # TZID America/Sao_Paulo 14:00-03:00 -> 17:00Z
    assert any(b["start"] == "2026-11-06T17:00:00+00:00"
               for b in busy)
    assert res["all_day"] == [
        {"summary": "all day", "start": "2026-11-07",
         "end": "2026-11-08"}]
    assert res["recurring"] == 0


@needs_tzdata
def test_ics_busy_tzid_sao_paulo_issue396():
    ics = ("BEGIN:VCALENDAR\nBEGIN:VEVENT\n"
           "DTSTART;TZID=America/Sao_Paulo:20261108T090000\n"
           "DTEND;TZID=America/Sao_Paulo:20261108T100000\n"
           "END:VEVENT\nEND:VCALENDAR")
    res = ics_local.ics_busy(ics)
    assert res["busy"] == [
        {"start": "2026-11-08T12:00:00+00:00",
         "end": "2026-11-08T13:00:00+00:00"}]


def test_ics_busy_all_day_not_full_day_busy_issue397():
    ics = ("BEGIN:VCALENDAR\nBEGIN:VEVENT\n"
           "DTSTART;VALUE=DATE:20261108\nDTEND;VALUE=DATE:20261109\n"
           "SUMMARY:holiday\nEND:VEVENT\nEND:VCALENDAR")
    res = ics_local.ics_busy(ics)
    assert res["busy"] == []
    assert res["all_day"][0]["start"] == "2026-11-08"


def test_ics_busy_rrule_counted_not_expanded_issue398():
    ics = ("BEGIN:VCALENDAR\nBEGIN:VEVENT\n"
           "DTSTART:20261109T130000Z\nDTEND:20261109T133000Z\n"
           "RRULE:FREQ=WEEKLY;BYDAY=MO\nEND:VEVENT\nEND:VCALENDAR")
    res = ics_local.ics_busy(ics)
    assert len(res["busy"]) == 1
    assert res["recurring"] == 1


def test_ics_busy_unknown_tzid_warns_assumes_utc():
    ics = ("BEGIN:VCALENDAR\nBEGIN:VEVENT\n"
           "DTSTART;TZID=Mars/Olympus:20261108T090000\n"
           "DTEND;TZID=Mars/Olympus:20261108T100000\n"
           "END:VEVENT\nEND:VCALENDAR")
    res = ics_local.ics_busy(ics)
    assert res["busy"][0]["start"] == "2026-11-08T09:00:00+00:00"
    assert any("TZID" in w for w in res["warnings"])


def test_ics_busy_skips_malformed_and_inverted():
    bad = "BEGIN:VEVENT\nDTSTART:20261106T100000Z\n" \
          "DTEND:20261106T090000Z\nEND:VEVENT\n"
    assert ics_local.ics_busy(bad)["busy"] == []


def test_ics_busy_skips_transparent_events():
    ics = "BEGIN:VCALENDAR\n" \
          "BEGIN:VEVENT\nDTSTART:20261106T090000Z\n" \
          "DTEND:20261106T100000Z\nSUMMARY:busy\nEND:VEVENT\n" \
          "BEGIN:VEVENT\nDTSTART:20261106T110000Z\n" \
          "DTEND:20261106T120000Z\nSUMMARY:free-marked\n" \
          "TRANSP:TRANSPARENT\nEND:VEVENT\nEND:VCALENDAR\n"
    busy = ics_local.ics_busy(ics)["busy"]
    assert len(busy) == 1 and busy[0]["start"].startswith("2026-11-06T09")


def test_free_slots_gaps_and_edges():
    busy = [{"start": "2026-11-06T10:00:00+00:00",
             "end": "2026-11-06T11:00:00+00:00"},
            {"start": "2026-11-06T13:00:00+00:00",
             "end": "2026-11-06T14:00:00+00:00"}]
    slots = ics_local.free_slots(busy, "2026-11-06T08:00:00+00:00",
                                 "2026-11-06T18:00:00+00:00")
    assert [(s["start"], s["end"]) for s in slots] == [
        ("2026-11-06T08:00:00+00:00", "2026-11-06T10:00:00+00:00"),
        ("2026-11-06T11:00:00+00:00", "2026-11-06T13:00:00+00:00"),
        ("2026-11-06T14:00:00+00:00", "2026-11-06T18:00:00+00:00")]


def test_free_slots_overlapping_and_empty():
    busy = [{"start": "2026-11-06T09:00:00+00:00",
             "end": "2026-11-06T12:00:00+00:00"},
            {"start": "2026-11-06T10:00:00+00:00",
             "end": "2026-11-06T11:00:00+00:00"}]
    slots = ics_local.free_slots(busy, "2026-11-06T08:00:00+00:00",
                                 "2026-11-06T13:00:00+00:00")
    assert len(slots) == 2
    assert ics_local.free_slots([], "2026-11-06T08:00:00+00:00",
                                "2026-11-06T10:00:00+00:00") == \
        [{"start": "2026-11-06T08:00:00+00:00",
          "end": "2026-11-06T10:00:00+00:00"}]


def test_pack_priority_order_and_fit():
    tasks = [{"name": "low", "minutes": 60, "priority": 5},
             {"name": "high", "minutes": 60, "priority": 1}]
    slots = [{"start": "2026-11-06T08:00:00+00:00",
              "end": "2026-11-06T10:00:00+00:00"}]
    r = plan.pack(tasks, slots)
    assert [s["task"] for s in r["schedule"]] == ["high", "low"]
    assert r["schedule"][0]["start"] == "2026-11-06T08:00:00+00:00"
    assert r["schedule"][1]["start"] == "2026-11-06T09:00:00+00:00"
    assert not r["unscheduled"] and not r["overcommit"]


def test_pack_overcommit_flags_unscheduled():
    tasks = [{"name": "a", "minutes": 90, "priority": 1},
             {"name": "b", "minutes": 90, "priority": 2}]
    slots = [{"start": "2026-11-06T08:00:00+00:00",
              "end": "2026-11-06T10:00:00+00:00"}]
    r = plan.pack(tasks, slots)
    assert r["unscheduled"] == ["b"] and r["overcommit"]
    assert r["slack_min"] == 30


def test_pack_empty_slots():
    r = plan.pack([{"name": "x", "minutes": 30}], [])
    assert r["unscheduled"] == ["x"]


def test_wrapper_ics_free_busy(tmp_path):
    ics = tmp_path / "cal.ics"
    ics.write_text(ICS, encoding="utf-8")
    p = subprocess.run(
        [sys.executable, WRAPPER, "free-busy", "--ics", str(ics),
         "--from", "2026-11-06T08:00:00Z", "--to", "2026-11-06T18:00:00Z"],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = json.loads(p.stdout)
    assert p.returncode == 0 and out["status"] == "ok"
    assert out["source"] == "ics" and len(out["busy"]) == 3
    assert out["all_day"] and out["free_slots"]


def test_wrapper_ics_url_free_busy():
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            body = ICS.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/calendar")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        port = srv.server_address[1]
        p = subprocess.run(
            [sys.executable, WRAPPER, "free-busy",
             "--ics-url", f"http://127.0.0.1:{port}/cal.ics",
             "--from", "2026-11-06T08:00:00Z",
             "--to", "2026-11-06T18:00:00Z"],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
        out = json.loads(p.stdout)
        assert p.returncode == 0 and out["status"] == "ok"
        assert out["source"] == "ics-url" and len(out["busy"]) == 3
    finally:
        srv.shutdown()


def test_wrapper_no_source_is_missing_envelope():
    p = subprocess.run([sys.executable, WRAPPER, "free-busy"],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    out = json.loads(p.stdout)
    assert p.returncode == 1 and out["status"] == "missing"
    assert "--ics" in out["stderr"]


def test_wrapper_plan(tmp_path):
    ics = tmp_path / "cal.ics"
    ics.write_text(ICS, encoding="utf-8")
    tasks = tmp_path / "t.json"
    tasks.write_text(json.dumps(
        [{"name": "deep work", "minutes": 120, "priority": 1},
         {"name": "email", "minutes": 30, "priority": 3}]), encoding="utf-8")
    p = subprocess.run(
        [sys.executable, WRAPPER, "plan", "--tasks", str(tasks),
         "--ics", str(ics),
         "--from", "2026-11-06T08:00:00Z", "--to", "2026-11-06T18:00:00Z"],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = json.loads(p.stdout)
    assert p.returncode == 0
    r = out["roteiro"]
    assert [s["task"] for s in r["schedule"]][0] == "deep work"


def test_wrapper_add_apply_report_removed():
    for sub in ("add", "apply"):
        p = subprocess.run([sys.executable, WRAPPER, sub],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
        out = json.loads(p.stdout)
        assert p.returncode == 2 and out["status"] == "removed"


def test_wrapper_doctor_reports_offline_only():
    p = subprocess.run([sys.executable, WRAPPER, "doctor"],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    out = json.loads(p.stdout)
    assert p.returncode == 0 and out["status"] == "ok"
    assert out["backends"]["ics_file"] is True
    assert out["backends"]["google_oauth"] is False
    assert out["backends"]["caldav"] is False
    assert out["writes"] is False


def test_wrapper_unknown_flag_rejected():
    p = subprocess.run(
        [sys.executable, WRAPPER, "free-busy", "--caldav"],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = json.loads(p.stdout)
    assert p.returncode == 2
    assert "unknown flag" in out["stderr"]
