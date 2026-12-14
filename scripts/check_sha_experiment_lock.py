#!/usr/bin/env python3
"""Fail if optional SHA assembly experiment resolves unrelated lock changes."""
import sys
import tomllib
from pathlib import Path


def load(path):
    doc=tomllib.loads(Path(path).read_text(encoding="utf-8"))
    rows={(p["name"],p["version"],p.get("source","")):p for p in doc["package"]}
    if len(rows)!=len(doc["package"]):
        raise ValueError("ambiguous dependency identity")
    return doc["version"],rows


def verify(before,after):
    bv,b=load(before)
    av,a=load(after)
    if bv!=av or not b.keys()<=a.keys():
        raise ValueError("lock version or existing package changed; removed: "+repr(sorted(b.keys()-a.keys())))
    added=a.keys()-b.keys()
    if len(added)!=1:
        raise ValueError("expected exactly one optional dependency; added: "+repr(sorted(added)))
    key=next(iter(added))
    if (key[0]!="sha2-asm" or not key[2].startswith("registry+")
            or not a[key].get("checksum")):
        raise ValueError("unexpected optional dependency identity")
    changed=[]
    for ident,row in b.items():
        new=a[ident]
        if new==row:
            continue
        if ident[:2]!=("sha2","0.10.9"):
            raise ValueError("unrelated package changed: "+ident[0])
        copy=dict(new)
        deps=copy.pop("dependencies")
        old=dict(row)
        prev=old.pop("dependencies")
        if copy!=old or set(deps)-set(prev)!={"sha2-asm"} or not set(prev)<=set(deps):
            raise ValueError("unexpected SHA dependency mutation")
        changed.append(ident)
    if len(changed)!=1:
        raise ValueError("missing SHA dependency change")
    print("PASS: optional sha2-asm only:",key[1],a[key]["checksum"])


if __name__=="__main__":
    verify(*sys.argv[1:])
