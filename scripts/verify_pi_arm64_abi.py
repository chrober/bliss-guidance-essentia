#!/usr/bin/env python3
"""Fail-closed ABI gate for the approved piCorePlayer ARM64 research artifact."""
import argparse
from pathlib import Path
import re
import subprocess


def verify(report):
    for pattern, reason in (
        (r"(?m)^\s*Class:\s+ELF64\s*$", "expected ELF64"),
        (r"(?m)^\s*Data:\s+.*little endian\s*$", "expected little endian"),
        (r"(?m)^\s*Machine:\s+AArch64\s*$", "expected AArch64"),
        (r"\[Requesting program interpreter: /lib/ld-linux-aarch64\.so\.1\]", "unexpected interpreter"),
    ):
        if not re.search(pattern, report):
            raise ValueError(reason)
    # Check version needs, not symbol definitions. Reject unknown GLIBC tags.
    if "Version needs section" not in report:
        raise ValueError("missing version needs section")
    needs = report.split("Version needs section", 1)[1]
    tags = re.findall(r"\bName:\s+(GLIBC_[^\s]+)", needs)
    if not tags:
        raise ValueError("missing required GLIBC versions")
    versions = []
    for tag in tags:
        match = re.fullmatch(r"GLIBC_(\d+)\.(\d+)(?:\.(\d+))?", tag)
        if not match:
            raise ValueError("unknown GLIBC requirement: " + tag)
        versions.append(tuple(int(part or 0) for part in match.groups()))
    maximum = max(versions)
    if maximum > (2, 40, 0):
        raise ValueError("required GLIBC version exceeds 2.40")
    libs = re.findall(r"\(NEEDED\).*?\[(.*?)\]", report)
    if "libc.so.6" not in libs:
        raise ValueError("expected dynamic glibc dependency")
    print("PASS: AArch64 ELF64, expected interpreter, max GLIBC " +
          ".".join(map(str, maximum)) + "; NEEDED=" + ",".join(libs))
    return maximum


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    # Read the actual binary, not a pre-existing supplied report.
    result = subprocess.run(["readelf", "-W", "-h", "-l", "-d", "-V", str(args.binary)],
                            check=True, capture_output=True, text=True)
    verify(result.stdout)
    args.report.write_text(result.stdout, encoding="utf-8")
