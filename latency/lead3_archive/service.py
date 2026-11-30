"""Arm or inspect the independent archive research jobs in the current Mac GUI session."""

import argparse
import json
import os
import plistlib
import shutil
import subprocess
from pathlib import Path

from .catalog import database, status
from .net import DATA, ARCHIVE_REVISION, ORIGINAL_REVISION

ROOT = Path(__file__).resolve().parents[2]


def arm():
    DATA.mkdir(parents=True, exist_ok=True)
    if (DATA / "reconciled-stop.json").is_file():
        print("C-10 stopped after the two-date comparison in journal 2037Z.")
        return
    pin = "" if ARCHIVE_REVISION == ORIGINAL_REVISION else "-" + ARCHIVE_REVISION[:12]
    domain = f"gui/{os.getuid()}"
    py = str(ROOT / "latency/.venv/bin/python")
    uv = shutil.which("uv")
    site = subprocess.check_output(
        [
            uv,
            "run",
            "--offline",
            "--isolated",
            "--no-project",
            "--python",
            py,
            "--with",
            "pyarrow==20.0.0",
            "python",
            "-c",
            "import pathlib,pyarrow;print(pathlib.Path(pyarrow.__file__).resolve().parents[1])",
        ],
        text=True,
    ).strip()
    for name, args in [
        ("catalog", ["latency.lead3_archive.catalog", "run"]),
        ("replay", ["latency.lead3_archive.workflow"]),
    ]:
        label = "lab.polymarket.c10-" + name + pin
        plist = DATA / (name + ".plist")
        config = dict(
            Label=label,
            RunAtLoad=True,
            ProgramArguments=[py, "-m", *args],
            WorkingDirectory=str(ROOT),
            Umask=0o077,
            EnvironmentVariables={
                "PYTHONPATH": site,
                "PMLAB_C10_REVISION": ARCHIVE_REVISION,
            },
            StandardOutPath=str(DATA / (name + ".out")),
            StandardErrorPath=str(DATA / (name + ".err")),
        )
        plist.write_bytes(plistlib.dumps(config))
        if subprocess.run(
            ["launchctl", "print", domain + "/" + label], capture_output=True
        ).returncode:
            subprocess.run(["launchctl", "bootstrap", domain, str(plist)], check=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["arm", "status"])
    args = p.parse_args()
    if args.command == "arm":
        arm()
    state_path = DATA / "status.json"
    print(
        json.dumps(
            dict(
                revision=ARCHIVE_REVISION,
                catalog=status(database()),
                sealed_days=len(list((DATA / "days").glob("????-??-??.json"))),
                worker=json.loads(state_path.read_bytes())
                if state_path.exists()
                else None,
            ),
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
