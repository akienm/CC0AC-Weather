"""The documentation stays true to itself (1.8.29): every link between the docs lands, on
a file that exists and a heading that's there, and every page of the guide is reachable
from the README's front page."""
import os
import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
SKIP = ("/build/", "/.gradle/", "node_modules", "/.git/")


def docs() -> list[Path]:
    return [p for p in sorted(HERE.rglob("*.md")) if not any(s in str(p) for s in SKIP)
            and "/tests/" not in str(p)]


def slug(heading: str) -> str:
    h = re.sub(r"[^\w\- ]", "", heading.strip().lower())
    return h.replace(" ", "-")


def anchors(path: Path) -> set[str]:
    seen: dict[str, int] = {}
    found: set[str] = set()
    fence = False
    for line in path.read_text(encoding="utf-8").split("\n"):
        if line.startswith("```"):
            fence = not fence
        m = re.match(r"^#{1,6} (.*)", line)
        if m and not fence:
            s = slug(m.group(1))
            n = seen.get(s, 0)
            seen[s] = n + 1
            found.add(s if n == 0 else f"{s}-{n}")
        found.update(re.findall(r'<a id="([^"]+)"', line))
    return found


def links(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"`[^`\n]*`", "", text)
    return re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'href="([^"]+)"', text)


class EveryLinkLands(unittest.TestCase):
    def test_every_relative_link_finds_its_file_and_heading(self):
        broken = []
        cache: dict[Path, set[str]] = {}
        for page in docs():
            for target in links(page):
                if re.match(r"^[a-z]+:", target):
                    continue
                path, _, anchor = target.partition("#")
                dest = (page.parent / path).resolve() if path else page
                if not dest.exists():
                    broken.append(f"{page.relative_to(HERE)}: {target} (no such file)")
                    continue
                if anchor and dest.suffix == ".md":
                    if dest not in cache:
                        cache[dest] = anchors(dest)
                    if anchor not in cache[dest]:
                        broken.append(f"{page.relative_to(HERE)}: {target} (no such heading)")
        self.assertEqual(broken, [])

    def test_links_to_this_repo_on_github_land_too(self):
        broken = []
        for page in docs():
            for m in re.finditer(r"github\.com/akienm/CC0AC-Weather/blob/main/([\w./-]+\.md)#([\w-]+)",
                                 page.read_text(encoding="utf-8")):
                dest = HERE / m.group(1)
                if not dest.exists() or m.group(2) not in anchors(dest):
                    broken.append(f"{page.relative_to(HERE)}: {m.group(0)}")
            for m in re.finditer(r"github\.com/akienm/CC0AC-Weather#([\w-]+)", page.read_text(encoding="utf-8")):
                if m.group(1) not in anchors(HERE / "README.md"):
                    broken.append(f"{page.relative_to(HERE)}: {m.group(0)}")
        self.assertEqual(broken, [])


class TheGuideHangsTogether(unittest.TestCase):
    def test_the_front_page_links_every_guide_page_and_the_changelog(self):
        front = (HERE / "README.md").read_text(encoding="utf-8")
        for page in sorted((HERE / "docs").glob("*.md")):
            self.assertIn(f"](docs/{page.name}", front, page.name)
        self.assertIn("](CHANGELOG.md", front)

    def test_each_guide_page_leads_back_to_the_front_page(self):
        for page in sorted((HERE / "docs").glob("*.md")):
            self.assertIn("](../README.md)", page.read_text(encoding="utf-8"), page.name)

    def test_the_changelog_is_newest_first_and_names_the_current_version(self):
        log = (HERE / "CHANGELOG.md").read_text(encoding="utf-8")
        version = (HERE / "VERSION").read_text().split("/")[0].strip()
        first = re.search(r"^\*\*(\d+\.\d+\.\d+)\*\* ·", log, re.M)
        self.assertIsNotNone(first)
        self.assertEqual(first.group(1), version)


if __name__ == "__main__":
    unittest.main()
