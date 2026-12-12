#!/usr/bin/env python3
"""Check the exact reviewed native dependency inventory, not legal clearance."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import tarfile
import zipfile

LOCK_SHA = "32ea6f06426878345431fc4577ef8acc7635c50d9e36b19886bd8e3553572dee"
MIT_NOTICE = "third-party-licenses/essentia-similarity-MIT.txt"
MIT_BLOB = "1f0fae5ac30d0003ba06f47d1f24097e94f22d84"
ESSENTIA_SOURCE = "git+https://github.com/chrober/essentia-similarity?rev=eec0abcd7aecbe108a1a9da055a4151687d70bd1#eec0abcd7aecbe108a1a9da055a4151687d70bd1"
LICENSE_COUNTS = {
    "MIT OR Apache-2.0": 36,
    "MIT": 6,
    "MIT/Apache-2.0": 4,
    "GPL-3.0-only": 2,
    "BSD-2-Clause OR Apache-2.0 OR MIT": 2,
    "Unlicense OR MIT": 1,
    "MIT OR Apache-2.0 OR LGPL-2.1-or-later": 1,
    "(MIT OR Apache-2.0) AND Unicode-3.0": 1,
}
MISSING_ROOT_NOTICE = {"essentia-feature-store", "essentia-similarity-core"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(source, notices, commit):
    from collections import Counter
    with tarfile.open(source, "r:gz") as tar, zipfile.ZipFile(notices) as bundle:
        members = tar.getmembers()
        names = {m.name for m in members}
        require(len(names) == len(members), "duplicate source member")
        for m in members:
            path = PurePosixPath(m.name)
            require(path.parts and path.parts[0] == "source" and ".." not in path.parts
                    and not path.is_absolute() and "\\" not in m.name and ":" not in m.name,
                    "unsafe source path")
            require(m.isfile() or m.isdir(), "unexpected non-regular source member")
            if m.isfile() and path.suffix.lower() in {".dll", ".exe", ".onnx", ".so", ".a", ".lib", ".dylib"}:
                require(m.size == 0 and m.name.startswith("source/vendor/vcpkg-0.2.15/test-data/"),
                        "unexpected compiled or model payload")
        def read(name):
            m = tar.getmember("source/" + name)
            require(m.isfile(), "nonregular required file")
            return tar.extractfile(m).read()
        require(hashlib.sha256(read("Cargo.lock")).hexdigest() == LOCK_SHA,
                "dependency lock changed: review required")
        inventory = read("SOURCE_MANIFEST.json")
        require(bundle.read("SOURCE_MANIFEST.json") == inventory, "notice inventory differs")
        manifest = json.loads(inventory)
        require(manifest["source_commit"] == commit, "source commit mismatch")
        packages = manifest["packages"]
        require(len(packages) == 53 and Counter(p["license"] for p in packages) == LICENSE_COUNTS,
                "dependency license inventory changed")
        text = read(MIT_NOTICE)
        require(hashlib.sha1(b"blob " + str(len(text)).encode() + b"\0" + text).hexdigest() == MIT_BLOB,
                "pinned upstream MIT notice changed")
        require(bundle.read(MIT_NOTICE) == text, "missing or altered supplemental notice")
        for p in packages:
            files = p["notice_files"]
            if p["name"] in MISSING_ROOT_NOTICE:
                require(p["source"] == ESSENTIA_SOURCE and p["license"] == "MIT",
                        "shared Essentia dependency changed")
                continue
            require(bool(files), "missing package notice: " + p["name"])
            for name in files:
                require(bundle.read(name) == read(name), "notice mismatch: " + name)
        require("source/vendor/libsqlite3-sys-0.30.1/sqlite3/sqlite3.c" in names,
                "bundled SQLite source missing")
        require("source/vendor/libsqlite3-sys-0.30.1/sqlite3/sqlite3.h" in names,
                "bundled SQLite header missing")
    return {"source_commit": commit, "packages": 53, "lock_sha256": LOCK_SHA,
            "notice_inventory_verified": True, "upstream_mit_notice_preserved": True,
            "unexpected_compiled_payloads": False,
            "legal_clearance": False, "public_release_authorized": False}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--notices", type=Path, required=True)
    p.add_argument("--commit", required=True)
    args = p.parse_args()
    print(json.dumps(verify(args.source, args.notices, args.commit), indent=2))
