import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

import wifi_book as wb


def run(path, *argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = wb.main(["--file", path] + list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "book.json")

    def r(self, *argv):
        return run(self.path, *argv)


class Parsing(unittest.TestCase):
    def test_mbps(self):
        self.assertEqual(wb.parse_mbps("45", "download"), 4500)
        self.assertEqual(wb.parse_mbps("2.1", "upload"), 210)
        self.assertEqual(wb.fmt_mbps(210), "2.10 Mbps")
        self.assertEqual(wb.fmt_avg(2875), "28.8")

    def test_mbps_rejects(self):
        for bad in ("-1", "abc", "1.234", "NaN"):
            with self.assertRaises(wb.BookError):
                wb.parse_mbps(bad, "download")

    def test_latency(self):
        self.assertEqual(wb.parse_ms("40"), 40)
        for bad in ("-1", "4.5", "abc"):
            with self.assertRaises(wb.BookError):
                wb.parse_ms(bad)

    def test_slug(self):
        self.assertEqual(wb.slug("Blue Tokai (Hauz Khas)"), "blue-tokai-hauz-khas")


class Places(Base):
    def test_add_place(self):
        code, out, _ = self.r("place", "Blue Tokai", "--city", "Delhi")
        self.assertEqual(code, 0)
        self.assertIn("place blue-tokai: Blue Tokai, Delhi", out)

    def test_duplicate_place(self):
        self.r("place", "Blue Tokai")
        code, _, err = self.r("place", "blue tokai", "--city", "Delhi")
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)

    def test_unknown_place_for_test(self):
        code, _, err = self.r("test", "Ghost", "--on", "2026-12-10", "--at", "10:00",
                              "--down", "10", "--up", "2", "--dropped", "no")
        self.assertEqual(code, 2)
        self.assertIn("add it first", err)


class Tests(Base):
    def setUp(self):
        super().setUp()
        self.r("place", "Blue Tokai")

    def test_test_logged(self):
        code, out, _ = self.r("test", "Blue Tokai", "--on", "2026-12-10", "--at", "11:30",
                              "--down", "45", "--up", "8", "--latency", "40", "--dropped", "no")
        self.assertEqual(code, 0)
        self.assertIn("test t1 for blue-tokai: down 45.00 Mbps, up 8.00 Mbps on 2026-12-10 11:30", out)

    def test_bad_dropped_value(self):
        code, _, _ = self.r("test", "Blue Tokai", "--on", "2026-12-10", "--at", "11:30",
                            "--down", "45", "--up", "8", "--dropped", "maybe")
        self.assertEqual(code, 2)

    def test_negative_down(self):
        code, _, err = self.r("test", "Blue Tokai", "--on", "2026-12-10", "--at", "11:30",
                              "--down", "-5", "--up", "8", "--dropped", "no")
        self.assertEqual(code, 2)
        self.assertIn("zero or more", err)


class Report(Base):
    def setUp(self):
        super().setUp()
        self.r("place", "Blue Tokai", "--city", "Delhi")
        self.r("test", "Blue Tokai", "--on", "2026-12-10", "--at", "11:30",
               "--down", "45", "--up", "8", "--latency", "40", "--dropped", "no")
        self.r("test", "Blue Tokai", "--on", "2026-12-12", "--at", "17:00",
               "--down", "12.5", "--up", "2.1", "--latency", "220", "--dropped", "no")
        self.r("place", "Hotel lobby")
        self.r("test", "Hotel lobby", "--on", "2026-12-11", "--at", "09:00",
               "--down", "20", "--up", "5", "--latency", "60", "--dropped", "no")
        self.r("place", "Airport lounge")
        self.r("test", "Airport lounge", "--on", "2026-12-13", "--at", "19:00",
               "--down", "3.2", "--up", "0.8", "--latency", "320", "--dropped", "yes")

    def test_place_lines(self):
        code, out, _ = self.r("report", "--from", "2026-12-01", "--to", "2026-12-15")
        self.assertEqual(code, 0)
        self.assertIn("blue-tokai (Blue Tokai): 2 tests, avg down 28.8 Mbps, avg up 5.1 Mbps, "
                      "worst 12.50 Mbps, latency 130 ms", out)
        self.assertIn("hotel-lobby (Hotel lobby): 1 test, avg down 20.0 Mbps, avg up 5.0 Mbps, "
                      "worst 20.00 Mbps, latency 60 ms", out)
        self.assertIn("airport-lounge (Airport lounge): 1 test, avg down 3.2 Mbps, avg up 0.8 Mbps, "
                      "worst 3.20 Mbps, latency 320 ms, 1 dropout(s)", out)

    def test_ordering(self):
        _, out, _ = self.r("report", "--from", "2026-12-01", "--to", "2026-12-15")
        order = [line.strip().split(" ")[0] for line in out.split("\n")
                 if line.startswith("  ") and " test" in line and ", avg down" in line]
        self.assertEqual(order, ["blue-tokai", "hotel-lobby", "airport-lounge"])

    def test_flags(self):
        _, out, _ = self.r("report", "--from", "2026-12-01", "--to", "2026-12-15")
        self.assertIn("! WEAK UPLOAD: airport-lounge averages 0.8 Mbps up, under 3.00 Mbps", out)
        self.assertIn("! HIGH LATENCY: airport-lounge averages 320 ms, over 150 ms", out)
        self.assertIn("! DROPPED CONNECTION: airport-lounge logged 1 dropout(s)", out)
        self.assertIn("! SINGLE TEST: airport-lounge tested once", out)
        self.assertIn("! SINGLE TEST: hotel-lobby tested once", out)
        self.assertNotIn("! WEAK UPLOAD: blue-tokai", out)

    def test_threshold_overrides(self):
        _, out, _ = self.r("report", "--from", "2026-12-01", "--to", "2026-12-15",
                           "--min-up", "6", "--max-latency", "500")
        self.assertIn("! WEAK UPLOAD: blue-tokai averages 5.1 Mbps up, under 6.00 Mbps", out)
        self.assertNotIn("HIGH LATENCY", out)

    def test_place_filter(self):
        _, out, _ = self.r("report", "--from", "2026-12-01", "--to", "2026-12-15", "Blue Tokai")
        self.assertIn("blue-tokai", out)
        self.assertNotIn("hotel-lobby", out)

    def test_window(self):
        _, out, _ = self.r("report", "--from", "2026-12-12", "--to", "2026-12-12")
        self.assertIn("blue-tokai", out)
        self.assertNotIn("hotel-lobby", out)
        self.assertNotIn("airport-lounge", out)

    def test_empty_window(self):
        _, out, _ = self.r("report", "--from", "2026-12-20", "--to", "2026-12-25")
        self.assertIn("no tests in this window", out)

    def test_bad_window(self):
        code, _, err = self.r("report", "--from", "2026-12-15", "--to", "2026-12-01")
        self.assertEqual(code, 2)
        self.assertIn("is before", err)

    def test_report_is_read_only(self):
        with open(self.path, "rb") as fh:
            before = fh.read()
        self.r("report", "--from", "2026-12-01", "--to", "2026-12-15")
        with open(self.path, "rb") as fh:
            self.assertEqual(fh.read(), before)


class Durability(Base):
    def test_failed_write_keeps_old_file(self):
        self.r("place", "Blue Tokai")
        with open(self.path, "rb") as fh:
            before = fh.read()
        with mock.patch("os.replace", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                run(self.path, "place", "Other")
        with open(self.path, "rb") as fh:
            self.assertEqual(fh.read(), before)
        leftovers = [n for n in os.listdir(self.dir.name) if n.startswith(".wifi-book-")]
        self.assertEqual(leftovers, [])

    def test_corrupt_file(self):
        with open(self.path, "w") as fh:
            fh.write("{not json")
        code, _, err = self.r("report", "--from", "2026-12-01", "--to", "2026-12-15")
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err)

    def test_store_shape(self):
        self.r("place", "Blue Tokai")
        self.r("test", "Blue Tokai", "--on", "2026-12-10", "--at", "11:30",
               "--down", "45", "--up", "8", "--dropped", "no")
        with open(self.path) as fh:
            data = json.load(fh)
        self.assertEqual(data["tests"][0]["down"], 4500)
        self.assertEqual(data["next_test"], 2)

    def test_missing_required_arg_exit_2(self):
        self.assertEqual(self.r("test", "Blue Tokai")[0], 2)


if __name__ == "__main__":
    unittest.main()
