"""Check local Markdown links, GitHub-style heading anchors and showcase image hashes."""

import hashlib
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


def prose(path: Path) -> str:
    return re.sub(r"```.*?```", "", path.read_text(), flags=re.S)


def anchors(path: Path) -> set[str]:
    seen: dict[str, int] = {}
    result = set(re.findall(r'<a\s+(?:id|name)=["\x27]([^"\x27]+)', path.read_text()))
    for heading in re.findall(r"^#{1,6}\s+(.+?)\s*#*$", prose(path), re.M):
        heading = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", heading)
        slug = "".join(
            char
            for char in heading.lower()
            if not unicodedata.category(char).startswith(("P", "S")) or char in "-_"
        ).replace(" ", "-")
        occurrence = seen.get(slug, 0)
        seen[slug] = occurrence + 1
        result.add(slug + (f"-{occurrence}" if occurrence else ""))
    return result


def main() -> None:
    paths = [ROOT / name for name in ("README.md", "CONTRIBUTING.md", "SECURITY.md")]
    paths += sorted((ROOT / "docs").rglob("*.md"))
    errors: list[str] = []
    count = 0
    for path in paths:
        for link in re.findall(r"!?\[[^\]]*\]\(([^)]+)\)", prose(path)):
            parsed = urlsplit(link)
            if parsed.scheme or parsed.netloc or link.startswith("/"):
                continue
            target = path.parent / unquote(parsed.path) if parsed.path else path
            count += 1
            if not target.exists():
                errors.append(f"{path.relative_to(ROOT)}: missing {link}")
            elif (
                parsed.fragment
                and target.is_file()
                and target.suffix == ".md"
                and unquote(parsed.fragment) not in anchors(target)
            ):
                errors.append(f"{path.relative_to(ROOT)}: missing anchor {link}")
    directory = ROOT / "docs/assets/showcase"
    manifest = json.loads((directory / "manifest.json").read_text())
    for item in manifest["images"]:
        image = directory / item["file"]
        if not image.is_file() or hashlib.sha256(image.read_bytes()).hexdigest() != item["sha256"]:
            errors.append(f"Showcase image checksum mismatch: {item['file']}")
    if errors:
        raise SystemExit("\n".join(errors))
    print(
        f"Checked {count} local references/anchors and {len(manifest['images'])} image checksums."
    )


if __name__ == "__main__":
    main()
