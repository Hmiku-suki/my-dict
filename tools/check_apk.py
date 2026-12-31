"""Check a release package against the current offline data and report compressed sizes."""
import argparse
from pathlib import Path
from zipfile import ZipFile

from build_dictionary import ASSETS, DB, ROOT, digest


def check(path):
    with ZipFile(path) as apk:
        bad = apk.testzip()
        if bad:
            raise ValueError(f"Corrupt APK member: {bad}")
        for name in ("dictionary.db", "dictionary.sha256", "lookup.sql", "prefix.sql"):
            with apk.open("assets/" + name) as packed, (ASSETS / name).open("rb") as local:
                while True:
                    chunk = local.read(1024 * 1024)
                    if packed.read(1024 * 1024) != chunk:
                        raise ValueError(f"Stale asset: {name}")
                    if not chunk:
                        break
        if DB.with_suffix(".sha256").read_text().strip() != digest(DB):
            raise ValueError("Dictionary does not match its content ID")
        if any(name.endswith(".kotlin_builtins") for name in apk.namelist()):
            raise ValueError("Unexpected Kotlin reflection metadata")
        dex = sum(i.compress_size for i in apk.infolist() if i.filename.endswith(".dex"))
        if dex == 0:
            raise ValueError("APK has no executable code")
        data = apk.getinfo("assets/dictionary.db")
        print(f"APK {path.stat().st_size:,} B | compressed DEX {dex:,} B | "
              f"dictionary {data.compress_size:,} B ({data.file_size:,} B installed)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path, nargs="?",
                        default=ROOT / "app/build/outputs/apk/release/app-release-unsigned.apk")
    check(parser.parse_args().apk)
