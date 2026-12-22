"""Repeated, ordered crossover with a separate process per variant and image."""

import argparse
import csv
import itertools
import re
import subprocess
import sys
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
EXE = HERE.parents[2] / ".build/release/formula-metal"
VARIANTS = ("current", "metal", "neutral")


def measure(variant, path, scale, material, program, count):
    result = subprocess.run(
        ["/usr/bin/time", "-l", EXE, "benchmark", variant, path, str(scale), program, str(count), material],
        capture_output=True,
        check=False,
        text=True,
    )
    if result.returncode:
        raise RuntimeError(result.stderr)

    def memory(name):
        return int(re.search(r"(\d+)\s+" + name, result.stderr)[1])

    for i, line in enumerate(result.stdout.splitlines()):
        mode, src, width, height, iteration, ms = line.split()
        if mode != variant or material != src or int(iteration) != i or int(width) * int(height) < 1:
            raise ValueError(line)
        yield {
            "source": src,
            "scale": scale,
            "width": width,
            "height": height,
            "variant": mode,
            "iteration": i,
            "ms": float(ms),
            "rss": memory("maximum resident set size"),
            "peak": memory("peak memory footprint"),
        }


def summarize(items):
    print("material scale variant | runs | first ms | warm ms | peak MiB | RSS MiB")
    for s in ("raw", "cached"):
        for k in [1, 2]:
            for v in VARIANTS:
                all_rows = [
                    i for i in items if i["source"] == s and int(i["scale"]) == k and i["variant"] == v
                ]
                cold = [i for i in all_rows if int(i["iteration"]) == 0]
                warm = [i for i in all_rows if int(i["iteration"]) != 0]
                if cold and warm:
                    print(
                        s,
                        k,
                        v,
                        len(cold),
                        round(median(float(i["ms"]) for i in cold), 2),
                        round(median(float(i["ms"]) for i in warm), 2),
                        round(median(float(i["peak"]) for i in cold) / 2**20, 1),
                        round(median(float(i["rss"]) for i in cold) / 2**20, 1),
                    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data", type=Path)
    ap.add_argument("--library", type=Path)
    ap.add_argument("--sources", nargs="+", type=Path)
    ap.add_argument("--iterations", type=int, default=7)
    ap.add_argument("--rounds", type=int, default=6)
    opts = ap.parse_args()
    if not opts.sources:
        with opts.data.open() as f:
            summarize(list(csv.DictReader(f)))
        return
    if not opts.library or opts.iterations < 2 or opts.rounds < 1:
        raise ValueError("Supply a compiled library, at least one round and at least two renders")
    items = []
    with opts.data.open("x") as f:
        writer = None
        orders = list(itertools.permutations(VARIANTS))
        for j in range(opts.rounds):
            for i, path in enumerate(opts.sources):
                for material, k in [("raw", 1), ("raw", 2), ("cached", 1), ("cached", 2)]:
                    order = orders[(j + 3 * i) % len(orders)]
                    for variant in order:
                        samples = list(measure(variant, path, k, material, opts.library, opts.iterations))
                        if len(samples) != opts.iterations:
                            raise ValueError("Incomplete measurement")
                        for sample in samples:
                            sample.update(image=i + 1, round=j + 1)
                        items += samples
                        if not writer:
                            writer = csv.DictWriter(f, fieldnames=list(samples[0]), lineterminator="\n")
                            writer.writeheader()
                        writer.writerows(samples)
                        f.flush()
                    print("completed", j + 1, i + 1, material, k, file=sys.stderr, flush=True)
    summarize(items)


if __name__ == "__main__":
    main()
