"""1.7.21: a % typed on the setup page saves and reads back as typed (Anthony, 2026-12-19:
an outbound email password with a '%' "is improperly escaped and causes an error when trying
to save the change")."""
import tempfile
import unittest
from pathlib import Path

from cc0ac import alerts, private, wizard

HERE = Path(__file__).resolve().parent.parent
TEXT = (HERE / "config.ini.example").read_text()

ANSWERS = {
    "sensors": [{"id": "00001111", "name": "Kitchen 100%"}],
    "station": {"name": "Ridge 50%", "latitude": "32.5", "longitude": "-108.25", "elevation_ft": "6031"},
    "forecast": True,
    "alerts": {"email_to": "me@example.com", "email_from": "x%y@example.com", "smtp_host": "smtp.example.com", "smtp_user": "me",
               "smtp_password": "ab%cd%%e"},
    "backup": {"path": r"\\nas\share 50%", "user": "u%1", "password": "p%w", "keep": "8"},
}


def read(text, config_path=None):
    cfg = private.parser(config_path)
    cfg.read_string(text)
    return cfg


def typed_back(cfg):
    return (cfg.get("alerts", "smtp_password"), cfg.get("alerts", "email_from"),
            cfg.get("station", "name"), cfg.get("backup", "path"), cfg.get("backup", "user"),
            private.get_raw(cfg, "backup", "password"))


AS_TYPED = ("ab%cd%%e", "x%y@example.com", "Ridge 50%", r"\\nas\share 50%", "u%1", "p%w")


class APercentSavesAsTyped(unittest.TestCase):
    def test_the_setup_page_reads_its_saved_answers(self):
        cfg = read(wizard.apply_setup(TEXT, ANSWERS))
        state = wizard.setup_state(cfg, leases=Path("/nonexistent"))      # this raised: the save failed
        now = state["current"]
        self.assertTrue(now["smtp_password_set"])
        self.assertEqual((now["station"]["name"], now["alerts"]["email_from"]), ("Ridge 50%", "x%y@example.com"))
        self.assertEqual(typed_back(cfg), AS_TYPED)

    def test_saving_again_keeps_the_password(self):
        once = wizard.apply_setup(TEXT, ANSWERS)
        again = wizard.apply_setup(once, {**ANSWERS, "alerts": {**ANSWERS["alerts"], "smtp_password": ""},
                                          "backup": {**ANSWERS["backup"], "password": ""}})
        self.assertEqual(typed_back(read(again)), AS_TYPED)

    def test_and_after_moving_into_secrets_env(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "config.ini"
            text = wizard.apply_setup(TEXT, ANSWERS)
            path.write_text(text)
            moved = private.move_private(text, path)
            self.assertNotIn("ab%cd", moved)
            self.assertEqual(typed_back(read(moved, path)), AS_TYPED)

    def test_the_email_goes_out_with_the_password_as_typed(self):
        cfg = read(wizard.apply_setup(TEXT, ANSWERS))
        logins = []

        class SMTP:
            def __init__(self, host, port, timeout=None):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def starttls(self, context=None):
                pass

            def ehlo(self):
                pass

            def login(self, user, password):
                logins.append(password)

            def send_message(self, msg):
                pass

        real = alerts.smtplib.SMTP
        alerts.smtplib.SMTP = SMTP
        try:
            alerts._email(cfg, "me@example.com", "test", "hello")
        finally:
            alerts.smtplib.SMTP = real
        self.assertEqual(logins, ["ab%cd%%e"])


if __name__ == "__main__":
    unittest.main()
