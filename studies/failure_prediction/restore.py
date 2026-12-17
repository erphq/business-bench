"""Reconstitute private study trees from the audited offline package."""

import argparse
from pathlib import Path
from shutil import copyfile
from zipfile import ZipFile

from bank import HERE, digest, require, table, tree


def restore(source, out):
    pins = {
        name: checksum
        for checksum, name in (line.split() for line in (HERE / "release.sha256").read_text().splitlines())
    }
    for name, checksum in pins.items():
        require(digest(source / name) == checksum, "Changed audit artifact " + name)
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    for label, folder, metadata, features in [
        ("Development", "bank", "verified-bank.csv", "features.csv"),
        ("Stress", "stress", "stress.csv", "stress-features.csv"),
    ]:
        d = out / folder
        ready = d / "ready"
        ready.mkdir(parents=True)
        copyfile(source / metadata, d / "bank.csv")
        copyfile(source / features, ready / "cases.csv")
        if label == "Development":
            for stage in ("pilot", "expansion"):
                copyfile(source / (stage + ".csv"), ready / (stage + ".csv"))
        else:
            copyfile(source / features, ready / "stress.csv")
        for file, suffix in [("Inputs", "cases"), ("Grading", "cases"), ("Text-prompts", "ready/prompts")]:
            with ZipFile(source / f"{label}-{file}.zip") as z:
                z.extractall(d / suffix)
        records = table(d / "bank.csv")
        for row in records:
            require(
                tree(d / "cases" / row["case"]) == row["fixture_sha256"], "Fixture drift on " + row["case"]
            )
        for row in table(ready / "cases.csv"):
            if row["track"] == "text":
                require(
                    digest(ready / "prompts" / (row["case"] + ".txt")) == row["prompt_sha256"], "Prompt drift"
                )
        print(label, len(records), "fixtures verified")
    with ZipFile(source / "Run-plans.zip") as z:
        z.extractall(out / "plans")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    ap.add_argument("out", type=Path)
    a = ap.parse_args()
    restore(a.source, a.out)
