"""Install a pinned official Textractor CLI locally; no system installation."""
from __future__ import annotations
import hashlib
from pathlib import Path
import tempfile
import urllib.request
import zipfile

URL = "https://github.com/Artikash/Textractor/releases/download/v5.2.0/Textractor-5.2.0-Zip-Version-English-Only.zip"
SHA256 = "3efdcf390261fcfb6a44220113c68b06eba22a3ef441ac618208238b52ee7974"
RUNTIME_FILES = {"TextractorCLI.exe", "texthook.dll", "concrt140.dll", "msvcp140.dll",
                 "msvcp140_1.dll", "msvcp140_2.dll", "msvcp140_atomic_wait.dll",
                 "msvcp140_codecvt_ids.dll", "vcruntime140.dll", "vcruntime140_1.dll"}


def install(archive: Path, destination: Path):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
        raise RuntimeError("Textractor archive checksum mismatch.")
    with zipfile.ZipFile(archive) as package:
        for arch in ("x86", "x64"):
            target = destination / arch
            target.mkdir(parents=True, exist_ok=True)
            for entry in package.infolist():
                path = Path(entry.filename)
                if path.parent.as_posix() == f"Textractor/{arch}" and path.name in RUNTIME_FILES:
                    (target / path.name).write_bytes(package.read(entry))
            if not all((target / name).is_file() for name in ("TextractorCLI.exe", "texthook.dll")):
                raise RuntimeError(f"Incomplete Textractor archive: {arch}")


def main():
    destination = Path(__file__).resolve().parent / "textractor"
    if all((destination / arch / name).is_file() for arch in ("x86", "x64")
           for name in ("TextractorCLI.exe", "texthook.dll")) and (destination / "LICENSE.txt").is_file():
        print("Textractor x86/x64 runtimes are ready.")
        return
    with tempfile.TemporaryDirectory(prefix="vntrans-hook-") as temporary:
        archive = Path(temporary) / "textractor.zip"
        print("Downloading official Textractor 5.2.0...")
        with urllib.request.urlopen(URL, timeout=60) as response:
            archive.write_bytes(response.read(64 * 1024 * 1024))
        install(archive, destination)
    # Keep license and corresponding-source information alongside the binaries.
    (destination / "NOTICE.txt").write_text(
        "Textractor 5.2.0 by Artikash, GPL-3.0.\n"
        "Official source: https://github.com/Artikash/Textractor/tree/v5.2.0\n"
        "Source archive: https://github.com/Artikash/Textractor/archive/refs/tags/v5.2.0.zip\n"
        "License: https://github.com/Artikash/Textractor/blob/v5.2.0/LICENSE\n",
        encoding="utf-8")
    with urllib.request.urlopen("https://raw.githubusercontent.com/Artikash/Textractor/v5.2.0/LICENSE", timeout=30) as response:
        (destination / "LICENSE.txt").write_bytes(response.read(128 * 1024))
    print(f"Installed x86/x64 hook runtimes in {destination}")


if __name__ == "__main__":
    main()
