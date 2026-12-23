"""1.7.22: publishing. The station composes its dashboard, its charts or both as plain files on
a timer and sends them to a web server of your own (Marian, 2026-12-22: "periodically upload
the HTML and the other web files to an external web server via FTP"; Akien's design: "regen
[dashboard/charts/both] every [60=Default] seconds... no entry in 'send composed pages to'
just means it never happens. regen pages N means that never happens")."""
import configparser
import ftplib
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cc0ac import private, publish, store, upkeep, web, wizard

HERE = Path(__file__).resolve().parent.parent
TEMPLATE = (HERE / "config.ini.example").read_text()


def station(d: Path, **publish_values) -> configparser.ConfigParser:
    cfg = configparser.ConfigParser()
    cfg.read_string(f"[device]\nwrite_path = {d}\n[station]\nname = Test Station\n")
    cfg["publish"] = {k: str(v) for k, v in publish_values.items()}
    return cfg


def readings(d: Path) -> None:
    con = store.open_db(d / "weather.db")
    now = store.time.time() if hasattr(store, "time") else __import__("time").time()
    for i in range(12):
        con.execute("INSERT INTO readings (received_utc, sensor_id, type, temp_f, query) VALUES (?, ?, ?, ?, ?)",
                    (store.epoch_to_iso(now - 300 * i), "a1", "Atlas", 30 + i, f"q{i}"))
    con.commit()
    con.close()


def data_files(d: Path) -> None:
    (d / "current.js").write_text("var weather = {};")
    (d / "forecast.js").write_text("var forecast = {};")


class Settings(unittest.TestCase):
    def test_off_unless_asked(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(publish.settings(station(Path(d))))
            self.assertIsNone(publish.settings(station(Path(d), regen="no", path="ftp://x/y")))

    def test_defaults_and_the_floor(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(publish.settings(station(Path(d), regen="yes")),
                             {"pages": "dashboard", "every": 60, "path": ""})
            self.assertEqual(publish.settings(station(Path(d), regen="yes", every="1"))["every"], publish.FLOOR_S)
            self.assertEqual(publish.settings(station(Path(d), regen="yes", pages="Both"))["pages"], "both")

    def test_off_clears_a_failure_left_from_before(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(upkeep, "publish_record_path",
                                                                   return_value=Path(d) / "publish.json"):
            (Path(d) / "publish.json").write_text(json.dumps({"ok": False, "failures": 9, "to": "x", "problem": "y"}))
            publish.run(station(Path(d)), Path(d))
            self.assertFalse((Path(d) / "publish.json").exists())


class Compose(unittest.TestCase):
    def test_the_dashboard_alone(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            data_files(d)
            files = publish.compose(station(d), d, d / "published", "dashboard")
            names = {f.name for f in files}
            self.assertTrue({"index.html", "weather.html", "current.js", "forecast.js", "theme.css", "units.js"} <= names)
            self.assertFalse(any(n.startswith("history-") or n == "charts.html" for n in names))
            page = (d / "published" / "index.html").read_text()
            mark = json.loads(re.search(r"window\.CC0AC_PUBLISHED = (\{.*?\});", page)[1])
            self.assertEqual((mark["dashboard"], mark["charts"]), (True, False))
            self.assertLess(page.index("CC0AC_PUBLISHED"), page.index("<script src=\"units.js\""))

    def test_the_charts_get_one_file_per_period_button(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            readings(d)
            publish.compose(station(d), d, d / "published", "charts")
            for period in publish.CHART_PERIODS:
                got = json.loads((d / "published" / f"history-{period}.json").read_text())
                self.assertEqual(got["title"], "Test Station")
                self.assertIn("units", got)
            self.assertIn("CC0AC_PUBLISHED", (d / "published" / "index.html").read_text())   # the charts, as index

    def test_only_the_periods_asked_for_are_made_afresh(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            readings(d)
            publish.compose(station(d), d, d / "published", "charts")
            for period in publish.CHART_PERIODS:
                (d / "published" / f"history-{period}.json").write_text("old")
            files = publish.compose(station(d), d, d / "published", "charts", periods=["today"])
            self.assertNotEqual((d / "published" / "history-today.json").read_text(), "old")
            self.assertEqual((d / "published" / "history-year.json").read_text(), "old")
            self.assertIn(d / "published" / "history-year.json", files)   # kept, still published

    def test_the_pages_are_the_same_from_one_composition_to_the_next(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            publish.compose(station(d), d, d / "published", "dashboard")
            first = (d / "published" / "index.html").read_text()
            publish.compose(station(d), d, d / "published", "dashboard")
            self.assertEqual(first, (d / "published" / "index.html").read_text())   # so not sent again

    def test_only_what_the_station_already_shows_outsiders(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            data_files(d)
            (d / "secrets.env").write_text("X=1")
            readings(d)
            for f in publish.compose(station(d), d, d / "published", "both"):
                if f.name == "index.html" or f.name.startswith("history-"):
                    continue   # index is weather.html; history-<p>.json is /history.json?period=<p>
                self.assertIn("/" + f.name, web.OUTSIDE_PATHS)

    def test_a_file_gone_from_the_station_goes_from_the_copy(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            data_files(d)
            (d / "alerts.js").write_text("var alerts = [];")
            publish.compose(station(d), d, d / "published", "dashboard")
            (d / "alerts.js").unlink()
            publish.compose(station(d), d, d / "published", "dashboard")
            self.assertFalse((d / "published" / "alerts.js").exists())


class Pace(unittest.TestCase):
    """The charts cost 150 s for all six on akientiny (measured 2026-12-23): each period at its own pace."""

    def test_nothing_due_while_fresh(self):
        made = {p: 1000.0 for p in publish.CHART_PERIODS}
        self.assertEqual(publish.due(made, 60, 1100.0), [])

    def test_the_stalest_one_only(self):
        made = {p: 0.0 for p in publish.CHART_PERIODS}
        made["24h"] = 100.0
        self.assertEqual(publish.due(made, 60, 400.0), ["today"])

    def test_a_year_waits_hours_whatever_the_interval(self):
        fresh = lambda now: {p: now - 10 for p in publish.CHART_PERIODS}   # the others just made
        self.assertEqual(publish.due({**fresh(19800.0), "year": 0.0}, 60, 19800.0), [])   # 5.5 hours
        self.assertEqual(publish.due({**fresh(21600.0), "year": 0.0}, 60, 21600.0), ["year"])

    def test_a_longer_interval_than_the_pace_wins(self):
        made = {p: 0.0 for p in publish.CHART_PERIODS}
        self.assertEqual(publish.due({**made, "24h": 1000.0}, 900, 600.0), [])


class Send(unittest.TestCase):
    def test_only_what_changed_goes_and_the_gone_is_deleted(self):
        dest = mock.Mock()
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "a.js", Path(d) / "b.html"
            a.write_text("1")
            b.write_text("1")
            sent, n = publish.send(dest, [a, b], {})
            self.assertEqual(n, 2)
            self.assertEqual([f.name for f in dest.put_all.call_args[0][0]], ["a.js", "b.html"])   # pages last
            a.write_text("2")
            sent, n = publish.send(dest, [a], sent)
            self.assertEqual(n, 1)
            dest.delete.assert_called_once_with("b.html")

    def test_ftp_sends_them_all_in_one_login(self):
        logins = []

        class Fake:
            def __init__(self, *a, **k):
                self.files = {}

            def connect(self, *a):
                pass

            def auth(self):
                raise ftplib.error_perm("500 no TLS")

            def close(self):
                pass

            def login(self, *a):
                logins.append(a)

            def set_pasv(self, v):
                pass

            def cwd(self, p):
                pass

            def storbinary(self, cmd, fh):
                self.files[cmd.split(" ", 1)[1]] = fh.read()

            def delete(self, n):
                self.files.pop(n, None)

            def rename(self, a, b):
                self.files[b] = self.files.pop(a)

            def quit(self):
                pass

        with tempfile.TemporaryDirectory() as d, mock.patch.object(upkeep, "_ReusingFTP_TLS", Fake), \
                mock.patch.object(upkeep.ftplib, "FTP", Fake):
            files = []
            for n in ("x.js", "y.js", "z.html"):
                (Path(d) / n).write_text(n)
                files.append(Path(d) / n)
            upkeep.Ftp("ftp://me@host/www", "", "pw").put_all(files)
        self.assertEqual(len(logins), 1)

    def test_the_place_comes_from_the_publish_section(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = station(Path(d), regen="yes", path=str(Path(d) / "www"))
            cfg["backup"] = {"path": str(Path(d) / "backups")}
            self.assertEqual(upkeep.destination(cfg, "publish").path, Path(d) / "www")


class Failures(unittest.TestCase):
    def test_three_failures_running_make_an_advisory_with_a_fix(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(upkeep, "publish_record_path",
                                                                   return_value=Path(d) / "publish.json"):
            record = {"ok": False, "to": "ftp://me@host/www", "problem": "530 Login incorrect.", "failures": 2}
            (Path(d) / "publish.json").write_text(json.dumps(record))
            self.assertEqual(upkeep.publish_problems(), [])
            (Path(d) / "publish.json").write_text(json.dumps({**record, "failures": 3}))
            got = upkeep.advisories(upkeep.publish_problems())
            self.assertEqual(got[0]["short"], "publishing")
            self.assertIn("ftp://me@host/www", got[0]["fix"])


class Setup(unittest.TestCase):
    def saved(self, publish_answers, text=TEMPLATE):
        out = wizard.apply_setup(text, {"publish": publish_answers})
        cfg = private.parser()
        cfg.read_string(out)
        return out, cfg

    def test_saved_and_read_back(self):
        out, cfg = self.saved({"regen": True, "pages": "both", "every": "300", "path": "ftp://me@host/www",
                               "user": "me", "password": "p%w"})
        s = publish.settings(cfg)
        self.assertEqual(s, {"pages": "both", "every": 300, "path": "ftp://me@host/www"})
        self.assertEqual(private.get_raw(cfg, "publish", "password"), "p%w")
        state = wizard.setup_state(cfg)["current"]["publish"]
        self.assertEqual((state["regen"], state["pages"], state["every"], state["password_set"]), (True, "both", "300", True))

    def test_a_blank_password_keeps_the_saved_one(self):
        out, _ = self.saved({"regen": True, "path": "ftp://me@host/www", "password": "secret"})
        _, cfg = self.saved({"regen": True, "path": "ftp://me@host/www", "password": ""}, out)
        self.assertEqual(private.get_raw(cfg, "publish", "password"), "secret")

    def test_too_often_is_refused(self):
        with self.assertRaises(ValueError):
            self.saved({"regen": True, "every": "5"})

    def test_off_is_written_off(self):
        _, cfg = self.saved({"regen": False, "path": ""})
        self.assertIsNone(publish.settings(cfg))


class Pages(unittest.TestCase):
    def test_links_between_pages_work_from_any_folder(self):
        for name in ("weather.html", "charts.html"):
            page = (HERE / name).read_text()
            self.assertNotIn('href="/charts.html', page)
            self.assertNotIn("`/charts.html", page)
            self.assertNotIn('href="/"', page)
            self.assertNotIn("fetch(`/history.json", page)

    def test_a_published_chart_reads_its_period_file_and_has_no_range(self):
        page = (HERE / "charts.html").read_text()
        self.assertIn("history-${p.period}.json", page)
        self.assertIn('getElementById("range").hidden = true', page)

    def test_a_published_dashboard_never_asks_that_server_for_status(self):
        page = (HERE / "weather.html").read_text()
        self.assertIn('if (!window.CC0AC_PUBLISHED) fetch("/status"', page)

    def test_the_setup_page_has_the_fields(self):
        page = (HERE / "setup.html").read_text()
        for field in ("pub_on", "pub_pages", "pub_every", "pub_path", "pub_user", "pub_password", "publishnow"):
            self.assertIn(f'id="{field}"', page)

    def test_the_readme_says_the_charts_are_heavy(self):
        readme = (HERE / "README.md").read_text()
        self.assertIn("### Publishing to a web server", readme)
        section = readme.split("### Publishing to a web server", 1)[1].split("\n### ", 1)[0]
        self.assertIn("heavy", section)


if __name__ == "__main__":
    unittest.main()
