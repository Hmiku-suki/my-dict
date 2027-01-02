"""Rebuild build/lexicon/assets from a verified prior lexicon ZIP by replaying fixed_core."""
import argparse
from contextlib import closing
import csv
import gzip
from io import BytesIO
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED
import zlib

from build_dictionary import ROOT, create_tables, digest
import fixed_core as core
from pack import HEADER, pack
from trilingual import local_hashes
from verify_pack import integer, number, verify

OUTPUT = ROOT / "build/lexicon"
ASSETS = OUTPUT / "assets"


def unpack_syd(syd_path: Path, db_path: Path):
    db_path.unlink(missing_ok=True)
    with closing(sqlite3.connect(db_path)) as db:
        db.execute("PRAGMA synchronous=OFF")
        db.execute("PRAGMA journal_mode=OFF")
        db.execute("PRAGMA cache_size=-131072")
        create_tables(db)
        with syd_path.open("rb") as f:
            magic, groups, senses, per_block, directory, length = HEADER.unpack(f.read(HEADER.size))
            if magic != b"SYD1":
                raise ValueError("Not a SYD1 file")
            f.seek(directory)
            catalog = zlib.decompress(f.read())
            if len(catalog) != length:
                raise ValueError("Directory length mismatch")
            info = BytesIO(catalog)
            blocks = groups + (senses + per_block - 1) // per_block
            offsets = [integer(info) for _ in range(blocks + 1)]
            _anchors = [info.read(number(info)) for _ in range(groups)]
            seed = info.read(integer(info))
            meta = json.loads(info.read())
            with db:
                db.executemany("INSERT INTO metadata VALUES(?,?)", meta.items())
                ordinal = 0
                batch = []
                for b in range(groups, blocks):
                    f.seek(offsets[b])
                    _size = integer(f)
                    blob = f.read(offsets[b + 1] - offsets[b] - 4)
                    if seed:
                        inflater = zlib.decompressobj(zdict=seed)
                        raw = inflater.decompress(blob) + inflater.flush()
                    else:
                        raw = zlib.decompress(blob)
                    data = BytesIO(raw)
                    count = min(per_block, senses - (b - groups) * per_block)
                    for _ in range(count):
                        ordinal += 1
                        row = data.read(number(data)).decode("utf-8").split("\0")
                        batch.append((ordinal, *row))
                    if len(batch) >= 50000:
                        db.executemany("INSERT INTO senses VALUES(?,?,?,?,?,?,?,?,?)", batch)
                        batch.clear()
                if batch:
                    db.executemany("INSERT INTO senses VALUES(?,?,?,?,?,?,?,?,?)", batch)
                    batch.clear()
                for b in range(groups):
                    f.seek(offsets[b])
                    _size = integer(f)
                    blob = f.read(offsets[b + 1] - offsets[b] - 4)
                    raw = zlib.decompress(blob)
                    data = BytesIO(raw)
                    count = integer(data)
                    lanes = [data.read(count) for _ in range(4)]
                    key = b""
                    for parts in zip(*lanes):
                        shared, added = number(data), number(data)
                        key = key[:shared] + data.read(added)
                        ord_val = int.from_bytes(bytes(parts), "big") + 1
                        batch.append((key.decode("utf-8"), ord_val))
                    if len(batch) >= 200000:
                        db.executemany("INSERT INTO lookup VALUES(?,?)", batch)
                        batch.clear()
                if batch:
                    db.executemany("INSERT INTO lookup VALUES(?,?)", batch)
                    batch.clear()


def git_bytes(rev: str, relpath: str) -> bytes:
    return subprocess.check_output(["git", "show", f"{rev}:{relpath}"], cwd=ROOT)


def revert_to_baseline(db: sqlite3.Connection, prior_rev: str):
    """Revert fixed_core completions and corrections from prior_rev back to ORIGINAL baseline."""
    corr_raw = git_bytes(prior_rev, "data/evidence/core-corrections.tsv").decode("utf-8")
    comp_raw = gzip.decompress(git_bytes(prior_rev, "data/core-completions.tsv.gz")).decode("utf-8")
    with db:
        for note in csv.DictReader(corr_raw.splitlines(), delimiter="\t"):
            field = note["field"]
            if field not in {name for name, _, _ in core.GLOSSES.values()}:
                raise ValueError(f"Unexpected correction field {field}")
            db.execute(f"UPDATE senses SET {field}=? WHERE id=?", (note["before"], note["id"]))
        for row in csv.DictReader(comp_raw.splitlines(), delimiter="\t"):
            wid = row["id"]
            old = db.execute(
                "SELECT label,zh,en,ja FROM senses WHERE id=? AND ordinal<=?", (wid, core.SIZE)
            ).fetchone()
            label, zh, en, ja = old
            new_label = label.removesuffix(" · 参考补译")
            if row["zh"]:
                zh = ""
            if row["en"]:
                en = ""
            if row["ja"]:
                ja = ""
            db.execute("UPDATE senses SET label=?,zh=?,en=?,ja=? WHERE id=?", (new_label, zh, en, ja, wid))
    core.inventory(db, baseline=True)


def replay(base_zip: Path, prior_rev: str):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    db_path = OUTPUT / "trilingual.db"
    with TemporaryDirectory(dir=OUTPUT) as tmp:
        stage = Path(tmp)
        with ZipFile(base_zip) as zf:
            zf.extractall(stage)
        prior_assets = stage / "assets"
        manifest = json.loads((prior_assets / "manifest.json").read_text(encoding="utf-8"))
        locked = json.loads((ROOT / "data/sources.lock.json").read_text(encoding="utf-8"))
        if manifest["sources"] != locked:
            raise ValueError("Prior lexicon ZIP sources differ from data/sources.lock.json")

        unpack_syd(prior_assets / "trilingual.syd", db_path)
        with closing(sqlite3.connect(db_path)) as db:
            db.execute("PRAGMA cache_size=-131072")
            revert_to_baseline(db, prior_rev)
            with db:
                for name, h in local_hashes().items():
                    db.execute("INSERT OR REPLACE INTO metadata VALUES(?,?)", (name, h))
                fixed = core.apply(db)
            total, complete = db.execute(
                "SELECT count(*),sum(zh<>'' AND en<>'' AND ja<>'') FROM senses"
            ).fetchone()
            postings, terms = db.execute("SELECT count(*),count(DISTINCT term) FROM lookup").fetchone()
            if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise ValueError("Replayed database failed integrity check")

        v1 = manifest["stats"]["trilingual"]["v1"]
        v1["fixed"] = fixed
        v1["remaining"] = {}
        core.validate_totals(total, complete, v1)

        new_assets = stage / "out_assets"
        shutil.copytree(prior_assets / "licenses", new_assets / "licenses")
        dest = new_assets / "trilingual.syd"
        pack(db_path, dest)
        verify(db_path, dest)

        manifest["local"] = local_hashes()
        manifest["stats"]["trilingual"].update(
            records=total, complete=complete, keys=terms, postings=postings,
            bytes=dest.stat().st_size, v1=v1,
        )
        manifest["sha256"] = {
            p.relative_to(new_assets).as_posix(): digest(p)
            for p in sorted(new_assets.rglob("*")) if p.is_file()
        }
        (new_assets / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        if ASSETS.exists():
            shutil.rmtree(ASSETS)
        new_assets.replace(ASSETS)

    out_zip = OUTPUT / "lexicon.zip"
    with ZipFile(out_zip, "w") as bundle:
        for p in sorted(ASSETS.rglob("*")):
            if p.is_file():
                ctype = ZIP_STORED if p.suffix == ".syd" else ZIP_DEFLATED
                bundle.write(p, p.relative_to(OUTPUT).as_posix(), compress_type=ctype)
    print(json.dumps(fixed, ensure_ascii=False, indent=2))
    print(f"Rebuilt {ASSETS / 'trilingual.syd'} ({(ASSETS / 'trilingual.syd').stat().st_size:,} B)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_zip", type=Path, help="Prior release lexicon ZIP (e.g. SanYu-v1.1.0-lexicon.zip)")
    parser.add_argument("--prior-rev", default="v1.1.0", help="Git revision matching base_zip (default: v1.1.0)")
    args = parser.parse_args()
    replay(args.base_zip, args.prior_rev)
