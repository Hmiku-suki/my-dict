"""Replay the taxon identity, rank and ancestry checks against an NCBI Taxonomy dump."""
import argparse
from array import array
from collections import Counter, defaultdict
import json
from pathlib import Path
import tarfile

from fixed_core import SOURCES, records


def verify(taxa, lines):
    # Keep full paths out of the dictionary. Many scientific names are homonyms,
    # so key by identifier and check rank and lineage independently of spelling.
    expected = {t[3] for t in taxa.values()}
    groups = {t[2] for t in taxa.values()}
    names, ranks, group_ids = {}, {}, defaultdict(set)
    parents = array("I", [0])
    for source, stream in lines:
        if source == "names.dmp":
            for line in stream:
                if line.endswith(b"\tscientific name\t|\n"):
                    number, text, *_ = line.split(b"\t|\t")
                    number = int(number)
                    name = text.decode("utf-8")
                    if number in expected:
                        names[number] = name
                    if name in groups:
                        group_ids[name].add(number)
        elif source == "nodes.dmp":
            for line in stream:
                number, parent, rank, _ = line.split(b"\t|\t", 3)
                number = int(number)
                if number >= len(parents):
                    parents.extend(array("I", [0]) * (number + 65536 - len(parents)))
                parents[number] = int(parent)
                if number in expected:
                    ranks[number] = rank.decode("ascii")
    counts = Counter()
    for wid, (name, rank, group, number) in taxa.items():
        if names.get(number) != name or ranks.get(number) != rank:
            raise ValueError("Name or rank changed for " + wid)
        seen = set()
        while number not in seen and 0 < number < len(parents):
            seen.add(number)
            number = parents[number]
            if number in group_ids[group]:
                break
        else:
            raise ValueError("Unconfirmed ancestry for " + wid)
        counts[rank] += 1
    return counts


def tables(path):
    with tarfile.open(path, "r|gz") as archive:
        for member in archive:
            if member.isfile() and member.name in ("names.dmp", "nodes.dmp"):
                with archive.extractfile(member) as stream:
                    yield member.name, stream


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dump", type=Path)
    args = parser.parse_args()
    entries = {}
    for row in records(SOURCES, "id evidence"):
        data = json.loads(row["evidence"])
        if data.get("subject") == "taxa":
            entries[row["id"]] = data["taxonomy"]
    if not entries:
        parser.error("No taxonomy records")
    print(len(entries), "verified", verify(entries, tables(args.dump)))
