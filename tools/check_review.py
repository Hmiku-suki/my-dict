"""Recheck the frozen model audit against a freshly drawn v1 review kit."""
import argparse
from collections import Counter
import csv
from pathlib import Path

from sense_review import ROOT, read_index, RATINGS


def check(index, path=ROOT / "data/eval/semantic-v1.tsv"):
    population, sample, _ = read_index(index)
    counts, passes, total = Counter(), Counter(), Counter()
    with path.open(encoding="utf-8", newline="") as stream:
        rows = csv.reader(stream, delimiter="\t")
        if next(rows, None) != "code id stratum A B decision outcome".split():
            raise ValueError("Bad rating table")
        for code, wid, group, a, b, decision, outcome in rows:
            if (sample.pop(code, None) != [group, wid] or a not in RATINGS or b not in RATINGS
                    or (a != b or a == "待定") != bool(decision)
                    or outcome not in RATINGS or outcome != (decision or a)):
                raise ValueError("Invalid result: " + wid)
            total[outcome] += 1
            counts[group] += 1
            passes[group] += outcome == "正确"
    if sample or not all(counts.values()):
        raise ValueError("Missing reviews")
    # All uncertain or contested items without a definite positive count as non-passes.
    weighted = sum(population[g] * passes[g] / n for g, n in counts.items()) / sum(population.values())
    return total, passes, weighted


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("index", type=Path)
    total, passes, rate = check(cli.parse_args().index)
    print(total, passes, f"Weighted share rated correct: {rate:.2%}")
