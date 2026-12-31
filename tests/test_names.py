"""NAMES.md is the dictionary: every name of these kinds the code uses is in it, and it lists
none the code doesn't have. A new name goes into NAMES.md in the same change that brings it in."""

import importlib
import pkgutil
import re
import unittest
from pathlib import Path

from cc0ac import catalog, display, names, subscriber, output_plugins, source_plugins

ROOT = Path(__file__).resolve().parent.parent
NAMES_MD = ROOT / "NAMES.md"


def section(heading: str, text: str | None = None) -> set[str]:
    """The names in the first column of the table under a heading (`## 4 Source plugins`)."""
    text = NAMES_MD.read_text() if text is None else text
    m = re.search(rf"^#+ {re.escape(heading)}\n(.*?)(?=^#+ |\Z)", text, re.M | re.S)
    if not m:
        raise AssertionError(f"NAMES.md has no section {heading!r}")
    out = set()
    for line in m.group(1).splitlines():
        cell = re.match(r"^\| `([^`]+)` \|", line)
        if cell:
            out.add(cell.group(1))
    return out


def plugins(package) -> dict[str, object]:
    """Each module of a plugin package that names itself (NAME)."""
    out = {}
    for info in pkgutil.iter_modules(package.__path__):
        if info.name.startswith("_"):
            continue
        mod = importlib.import_module(f"{package.__name__}.{info.name}")
        if isinstance(getattr(mod, "NAME", None), str):
            out[mod.NAME] = mod
    return out


class TheDictionary(unittest.TestCase):
    def same(self, heading: str, code: set[str]):
        listed = section(heading)
        self.assertEqual(sorted(code - listed), [], f"in the code but not in NAMES.md {heading}: add them")
        self.assertEqual(sorted(listed - code), [], f"in NAMES.md {heading} but not in the code")

    def test_roots(self):
        self.same("2 Roots", set(names.ROOTS))

    def test_transports(self):
        self.same("4 Source plugins", set(plugins(source_plugins)))

    def test_sensors_built_in(self):
        code = {s for mod in plugins(source_plugins).values() for s in getattr(mod, "SENSORS", ())}
        self.assertTrue(code, "no source plugin names the sensors it carries (SENSORS)")
        self.same("5 Sources built in", code)

    def test_subscribers(self):
        self.same("6 Subscribers", set(plugins(output_plugins)) | {subscriber.DATABASE["name"]})

    def test_channels(self):
        self.same("7 Channels", {channel for channel, _ in names.CHANNELS.values()})

    def test_documents(self):
        self.same("8 Documents", set(names.DOCUMENTS))

    def test_old_catalog(self):
        self.same("9 The old source catalog", set(catalog.BUILT_IN))

    def test_display_elements(self):
        shipped = display.load(None)
        code = set(shipped["units"]) | {f for f in shipped["files"] if not f.startswith("kind:")}
        self.same("10.2 Elements", code)

    def test_display_kinds(self):
        shipped = display.load(None)
        code = {u["kind"] for u in shipped["units"].values() if u.get("kind")}
        code |= {f[len("kind:"):] for f in shipped["files"] if f.startswith("kind:")}
        self.same("10.1 Kinds", code)

    def test_the_reader_sees_a_missing_name(self):
        """The section reader itself: a name left out of a table is not read as listed."""
        text = "## 4 Source plugins\n\n| Name | x |\n|---|---|\n| `rtl_433` | radio |\n\n## 5 Next\n| `nope` | |\n"
        self.assertEqual(section("4 Source plugins", text), {"rtl_433"})
        with self.assertRaises(AssertionError):
            section("9 Missing", text)


class TheRules(unittest.TestCase):
    def test_six_roots_reserved(self):
        """source_plugin is a root, so a source can't be given it as its key."""
        self.assertIn("source_plugin", names.RESERVED)

    def test_the_spec_points_here(self):
        spec = (ROOT / "SPEC.md").read_text()
        self.assertIn("NAMES.md", spec)


if __name__ == "__main__":
    unittest.main()
