"""Export installed notices and checksum-pinned upstream licenses as a tar stream.

Only this explicit maintenance tool fetches license URLs. It never opens app data.
Run through licenses.sh, which provides the built image and read-only inputs.
"""
import hashlib
from importlib.metadata import distributions
import io
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
import tarfile
import tomllib
from urllib.request import urlopen

ROOT = Path("/config")


def canonical(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def notice_file(path):
    parts = [part.lower() for part in path.parts]
    return (any(part in ("licenses", "licences") for part in parts)
            or bool(re.search(r"licen[cs]e|copying|copyright|notice", parts[-1])))


def collect():
    upstream = json.loads((ROOT / "upstream.json").read_text())
    lock_bytes = Path("/uv.lock").read_bytes()
    if Path("/app/uv.lock").read_bytes() != lock_bytes:
        raise RuntimeError("The application image has a different uv.lock; rebuild it before collecting notices")
    lock = tomllib.loads(lock_bytes.decode("utf-8"))
    locked = {(canonical(p["name"]), p["version"]): p for p in lock["package"] if "version" in p}
    supplements = {canonical(c["python_name"]): c for c in upstream["components"] if "python_name" in c}
    sections, files = [], []

    def add(label, content, origin):
        if not content.strip():
            raise RuntimeError(f"Empty notice: {label}")
        text = content.decode("utf-8")  # Keep original notice contents; reject silent decoding loss.
        sections.append(f"\n{'=' * 78}\n{label}\nSource: {origin}\n{'=' * 78}\n\n{text}\n")
        record = {"label": label, "source": origin, "sha256": hashlib.sha256(content).hexdigest()}
        files.append(record)
        return record

    external = []
    for component in upstream["components"]:
        entry = dict(component)
        for record in component["files"]:
            if not record["url"].startswith("https://"):
                raise RuntimeError("Upstream notice URLs must use HTTPS")
            print(f"Fetching {component['id']} / {record['name']}", file=sys.stderr)
            with urlopen(record["url"], timeout=30) as response:
                content = response.read(8 * 1024 * 1024 + 1)
            if len(content) > 8 * 1024 * 1024 or hashlib.sha256(content).hexdigest() != record["sha256"]:
                raise RuntimeError(f"Notice checksum changed: {record['url']}; review upstream.json")
            add(f"Upstream: {component['id']} {component['version']} / {record['name']}", content, record["url"])
        external.append(entry)

    packages = []
    for dist in sorted(distributions(), key=lambda d: canonical(d.metadata["Name"])):
        name, version = dist.metadata["Name"], dist.version
        package = locked.get((canonical(name), version))
        if package is None:
            raise RuntimeError(f"Installed distribution is not in uv.lock: {name} {version}")
        paths = sorted(p for p in (dist.files or []) if notice_file(p))
        supplement = supplements.get(canonical(name))
        if supplement and supplement["version"] != version:
            raise RuntimeError(f"Update upstream.json for {name} {version}")
        if not paths and not supplement:
            raise RuntimeError(f"No installed or upstream notice for {name} {version}")
        refs = []
        for path in paths:
            refs.append(add(f"Python: {name} {version} / {path}", dist.locate_file(path).read_bytes(),
                            f"Installed wheel, {name}=={version}"))
        packages.append({"name": name, "version": version,
                         "license": dist.metadata.get("License-Expression") or dist.metadata.get("License"),
                         "license_classifiers": [c for c in dist.metadata.get_all("Classifier", []) if "License ::" in c],
                         "project_urls": dist.metadata.get_all("Project-URL", []),
                         "source_archive": package.get("sdist"),
                         "wheel_notices": refs,
                         "upstream_supplement": supplement["id"] if supplement else None})

    system = []
    paths = sorted(set(Path("/usr/share/doc").glob("*/copyright"))
                   | set(Path("/usr/share/common-licenses").glob("*"))
                   | {Path("/usr/local/lib/python3.12/LICENSE.txt")})
    for path in paths:
        if path.is_file():
            system.append(add(f"Base image: {path}", path.read_bytes(), str(path)))
    debian_packages = subprocess.check_output(
        ["dpkg-query", "-W", "-f=${Package}\t${Version}\n"], text=True).splitlines()
    uv_version = subprocess.check_output(["uv", "--version"], text=True).split()[1]
    expected_uv = next(c["version"] for c in external if c["id"] == "uv")
    if uv_version != expected_uv:
        raise RuntimeError(f"Update upstream.json for uv {uv_version}")

    manifest = {"format": 1, "platform": {"system": platform.system(), "machine": platform.machine(),
                 "python": platform.python_version()},
                "uv_lock_sha256": hashlib.sha256(Path("/uv.lock").read_bytes()).hexdigest(),
                "python_packages": packages, "upstream_components": external,
                "system_packages": [dict(zip(("name", "version"), line.split("\t", 1))) for line in debian_packages],
                "system_notices": system, "notice_files": files}
    header = ("LOCAL AGENT — THIRD-PARTY LICENSE TEXTS AND NOTICES\n\n"
              "Generated by ./licenses.sh from installed distributions, base-image notices\n"
              "and checksum-verified upstream sources. See manifest.json for versions,\n"
              "source archive URLs, notice checksums and platform. These texts retain\n"
              "their original terms and copyright notices; Local Agent's MIT license\n"
              "does not replace them. Upstream files with multiple licenses are preserved\n"
              "in full. Model weights are downloaded separately and are not in this repo.\n")
    index = ("# Third-party license bundle\n\n"
             "Generated by `./licenses.sh`. Do not edit the generated bundle or manifest by hand.\n\n"
             "- [Full license texts and notices](THIRD_PARTY_LICENSES.txt)\n"
             "- [Version, source and checksum manifest](manifest.json)\n"
             "- [Pinned upstream inputs](upstream.json)\n"
             "- [Scope and refresh instructions](../THIRD_PARTY_NOTICES.md)\n\n"
             f"Snapshot: {len(packages)} installed Python distributions; "
             f"{len(system)} base-image notice/license files; {len(files)} total notice files. "
             f"Platform: {platform.machine()}, Python {platform.python_version()}.\n\n"
             "The bundle includes wheel LICENSE/LICENCE/COPYING/NOTICE/copyright files,\n"
             "including bundled-library notices and license directories. It also retains\n"
             "Debian copyright files, their referenced common license texts, Python's license,\n"
             "and the configured upstream supplements for uv, Ollama and Qwen models.\n\n"
             "## Installed Python distributions\n\n| Package | Version |\n|---|---|\n"
             + "".join(f"| {p['name']} | {p['version']} |\n" for p in packages))
    outputs = {"third_party/THIRD_PARTY_LICENSES.txt": header + "".join(sections),
               "third_party/manifest.json": json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
               "third_party/README.md": index}
    # Fixed paths, sorted members and no generation timestamp keep output reproducible.
    with tarfile.open(fileobj=sys.stdout.buffer, mode="w|") as archive:
        for name, value in sorted(outputs.items()):
            payload = value.encode("utf-8")
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(payload), 0o644
            archive.addfile(info, io.BytesIO(payload))
    print(f"Collected {len(packages)} Python distributions and {len(files)} notices.", file=sys.stderr)


if __name__ == "__main__":
    collect()
