"""1.8.27: the renames round, stage 5: the word "transport" is gone (NAMES.md section 12).

What carries the sources in is a source plugin (Akien, Dec 31: "make it sensor plugins or
source plugins for input. just 'input' is too vague for my taste"). The pages, the SPEC and
the dictionary say so; the old word is kept only inside Akien's own words, and in the code
that moves old names to new.
python3 -m unittest tests/test_1_8_27.py"""

import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
QUOTED = re.compile(r'\*"[^*]*?"\*|"[^"\n]*"')   # Akien's words, as the SPEC and NAMES.md quote them


def unquoted(text: str) -> str:
    return QUOTED.sub("", text)


class TheWordIsGone(unittest.TestCase):
    def test_the_pages(self):
        for f in sorted(HERE.glob("*.html")) + sorted((HERE / "display").iterdir()):
            with self.subTest(file=f.name):
                self.assertNotRegex(f.read_text().lower(), r"transport")

    def test_the_spec_outside_akiens_words(self):
        found = [line for line in unquoted((HERE / "SPEC.md").read_text()).splitlines()
                 if re.search(r"transport", line, re.I)]
        self.assertEqual(found, [])

    def test_the_readme_and_the_guide(self):
        text = "\n".join(p.read_text() for p in [HERE / "README.md", *sorted((HERE / "docs").glob("*.md"))])
        self.assertEqual([l for l in unquoted(text).splitlines() if re.search(r"\btransports?\b", l, re.I)
                          and "--transport http" not in l], [])

    def test_the_code_keeps_it_only_to_move_old_names(self):
        allowed = {"renames.py", "catalog.py", "store.py", "mcp_server.py", "config.py"}
        for f in sorted((HERE / "cc0ac").rglob("*.py")):
            with self.subTest(file=str(f.relative_to(HERE))):
                if f.name not in allowed:
                    self.assertNotRegex(f.read_text().lower(), r"transport")


class TheThingsPage(unittest.TestCase):
    def test_its_heading_matches_its_tabs(self):
        text = (HERE / "things.html").read_text()
        self.assertIn("SOURCE PLUGINS · OUTPUT PLUGINS · SOURCES", text)
        for tab in ("Source plugins", "Output plugins", "Sources"):
            self.assertIn(f">{tab}</button>", text)


class OldLinksStillLand(unittest.TestCase):
    def test_every_spec_link_has_its_anchor(self):
        spec = (HERE / "SPEC.md").read_text()
        have = set(re.findall(r'<a id="([^"]+)"', spec))
        have |= {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in re.findall(r"^#+ (.+)$", spec, re.M)}
        for f in ("README.md", "NAMES.md", "CHANGELOG.md", *(f"docs/{p.name}" for p in (HERE / "docs").glob("*.md"))):
            for anchor in re.findall(r"SPEC\.md#([a-z0-9-]+)", (HERE / f).read_text()):
                with self.subTest(file=f, anchor=anchor):
                    self.assertIn(anchor, have)


if __name__ == "__main__":
    unittest.main()
