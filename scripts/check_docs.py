"""Read-only publication documentation checks; run with ./test.sh docs."""
import hashlib
import json
from pathlib import Path
import re
import tomllib
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
required = ["README.md", "LICENSE", "THIRD_PARTY_NOTICES.md", "docs/quickstart.md",
            "docs/reference.md", "docs/verification.md", "docs/images/local-agent.png",
            "third_party/README.md", "third_party/THIRD_PARTY_LICENSES.txt",
            "third_party/manifest.json", "third_party/upstream.json"]
for name in required:
    assert (ROOT / name).is_file() and (ROOT / name).stat().st_size, f"Missing or empty: {name}"
assert not (ROOT / "TODO.md").exists(), "Completed TODO file still present"
assert tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["license"] == "MIT"
manifest = json.loads((ROOT / "third_party/manifest.json").read_text())
assert manifest["uv_lock_sha256"] == hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(), "License lock snapshot stale"
assert all(p["wheel_notices"] or p["upstream_supplement"] for p in manifest["python_packages"])
assert manifest["upstream_components"] == json.loads((ROOT / "third_party/upstream.json").read_text())["components"]
files = [ROOT / "README.md", ROOT / "THIRD_PARTY_NOTICES.md", ROOT / "third_party/README.md"]
files += sorted((ROOT / "docs").rglob("*.md"))
links = 0
for path in files:
    text = path.read_text()
    assert "TODO.md" not in text, f"Stale TODO link: {path.name}"
    for link in re.findall(r"!?\[[^\]]*\]\(([^)]+)\)", text):
        target = urlsplit(link.strip("<>"))
        if target.scheme or target.netloc or not target.path:
            continue
        resolved = (path.parent / unquote(target.path)).resolve()
        assert resolved.is_relative_to(ROOT), f"Link escapes repository: {link}"
        assert resolved.exists(), f"Broken link in {path.relative_to(ROOT)}: {link}"
        links += 1
    assert text.count("```") % 2 == 0, f"Unclosed code fence: {path.name}"
print(f"Checked {len(files)} Markdown files, {links} local links, required artifacts and license provenance.")
