"""Check a release package against the current offline data and report compressed sizes."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED

from build_dictionary import PACK, ROOT, ASSETS
from trilingual import local_hashes
from fixed_core import validate_totals


def check(path, full=False):
    bundle = path.suffix == ".aab"
    asset_prefix = "base/assets/" if bundle else "assets/"
    dex_prefix = "base/dex/" if bundle else ""
    kind = "AAB" if bundle else "APK"
    with ZipFile(path) as apk:
        bad = apk.testzip()
        if bad:
            raise ValueError(f"Corrupt {kind} member: {bad}")
        size = 0
        assets = [i[len(asset_prefix):] for i in apk.namelist() if i.startswith(asset_prefix)]
        if full or "manifest.json" in assets:
            manifest = json.loads(apk.read(asset_prefix + "manifest.json"))
            if not manifest["stats"]["wiktionary"].get("reverse_postings"):
                raise ValueError("Missing bilingual reverse index")
            locked = json.loads((ROOT / "data/sources.lock.json").read_text(encoding="utf-8"))
            if manifest["sources"] != locked:
                raise ValueError("Dictionary sources differ from the lock file")
            names = {"trilingual.syd", "licenses/sources.txt",
                     "licenses/edrdg.html", "licenses/jmproject.html", "licenses/cc.txt",
                     "licenses/cow.txt", "licenses/pwn.txt", "licenses/wnja.txt"}
            stats = manifest["stats"]["trilingual"]
            validate_totals(stats["records"], stats["complete"], stats["v1"])
            if (manifest.get("local") != local_hashes() or not stats["complete"] or
                    not all(stats.get("v1", {}).get(stage, {}).get("added") for stage in ("links", "search"))):
                raise ValueError("Outdated lexicon or missing trilingual records")
            if sorted(assets) != sorted([*names, "manifest.json"]) or names != set(manifest["sha256"]):
                raise ValueError("Missing pack or license")
            for name in sorted(names):
                item = apk.getinfo(asset_prefix + name)
                if name.endswith(".syd"):
                    if not bundle and item.compress_type != ZIP_STORED:
                        raise ValueError(f"{name} not directly accessible")
                    size += item.file_size if bundle else item.compress_size
                with apk.open(item) as file:
                    checksum = hashlib.sha256()
                    for block in iter(lambda: file.read(1024 * 1024), b""):
                        checksum.update(block)
                    if checksum.hexdigest() != manifest["sha256"][name]:
                        raise ValueError(f"Bad digest for {name}")
            print("Single trilingual pack and seven license/document files verified.")
        else:
            if sorted(assets) != ["dictionary.syd", "phrases.syd"]:
                raise ValueError("Unexpected sample assets")
            data = apk.getinfo(asset_prefix + "dictionary.syd")
            if not bundle and data.compress_type != ZIP_STORED:
                raise ValueError("Dictionary needs ZIP_STORED for Android AssetManager.openFd")
            if asset_prefix + "dictionary.db" in apk.namelist():
                raise ValueError("Duplicate unpacked dictionary")
            with apk.open(data) as packed, PACK.open("rb") as local:
                while True:
                    chunk = local.read(1024 * 1024)
                    if packed.read(1024 * 1024) != chunk:
                        raise ValueError("Packaged dictionary differs from the local build")
                    if not chunk:
                        break
            phrases = apk.getinfo(asset_prefix + "phrases.syd")
            if (not bundle and phrases.compress_type != ZIP_STORED) or apk.read(phrases) != (ASSETS / "phrases.syd").read_bytes():
                raise ValueError("Phrase pack mismatch")
            size = (data.file_size + phrases.file_size) if bundle else (data.compress_size + phrases.compress_size)
        if any(name.endswith(".kotlin_builtins") for name in apk.namelist()):
            raise ValueError("Unexpected Kotlin reflection metadata")
        dex = sum(i.compress_size for i in apk.infolist()
                  if i.filename.endswith(".dex") and i.filename.startswith(dex_prefix))
        if dex == 0:
            raise ValueError(f"{kind} has no executable code")
        mode = "Play App Bundle" if bundle else "direct APK access"
        print(f"{kind} {path.stat().st_size:,} B | compressed DEX {dex:,} B | "
              f"dictionary {size:,} B ({mode})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path, nargs="?",
                        default=ROOT / "app/build/outputs/apk/release/app-release-unsigned.apk")
    parser.add_argument("--full", action="store_true", help="require all licensed data")
    args = parser.parse_args()
    check(args.apk, args.full)
