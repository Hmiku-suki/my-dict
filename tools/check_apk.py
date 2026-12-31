"""Check a release package against the current offline data and report compressed sizes."""
import argparse
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED

from build_dictionary import PACK, ROOT


def check(path):
    with ZipFile(path) as apk:
        bad = apk.testzip()
        if bad:
            raise ValueError(f"Corrupt APK member: {bad}")
        data = apk.getinfo("assets/dictionary.syd")
        if data.compress_type != ZIP_STORED:
            raise ValueError("Dictionary needs ZIP_STORED for Android AssetManager.openFd")
        if "assets/dictionary.db" in apk.namelist():
            raise ValueError("Duplicate unpacked dictionary")
        with apk.open(data) as packed, PACK.open("rb") as local:
            while True:
                chunk = local.read(1024 * 1024)
                if packed.read(1024 * 1024) != chunk:
                    raise ValueError("Packaged dictionary differs from the local build")
                if not chunk:
                    break
        if any(name.endswith(".kotlin_builtins") for name in apk.namelist()):
            raise ValueError("Unexpected Kotlin reflection metadata")
        dex = sum(i.compress_size for i in apk.infolist() if i.filename.endswith(".dex"))
        if dex == 0:
            raise ValueError("APK has no executable code")
        print(f"APK {path.stat().st_size:,} B | compressed DEX {dex:,} B | "
              f"dictionary {data.compress_size:,} B (direct APK access)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path, nargs="?",
                        default=ROOT / "app/build/outputs/apk/release/app-release-unsigned.apk")
    check(parser.parse_args().apk)
