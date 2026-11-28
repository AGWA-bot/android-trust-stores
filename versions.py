#!/usr/bin/env python3
"""Rebuild the index files in versions/ from what has been collected.

For every Conscrypt version with a bundle (versions/<version>.pem), writes
versions/<version>.json, listing the factory images that version was found
in and their timestamps (see imageinfo.py for what each one means). The
top-level "timestamps" are the earliest of each kind among those images: the
first that is known of the version.

Also writes versions/latest.txt, the highest version.

Everything here is derived from factory/*/info.json and the bundles, so it
can be run at any time.
"""
import glob
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    images = {}
    for path in sorted(glob.glob(os.path.join(HERE, "factory", "*", "info.json"))):
        info = json.load(open(path))
        if info.get("conscrypt_version"):
            images.setdefault(info["conscrypt_version"], []).append(info)

    versions = []
    for path in glob.glob(os.path.join(HERE, "versions", "*.pem")):
        version = int(os.path.basename(path)[: -len(".pem")])
        versions.append(version)
        pem = open(path, "rb").read()
        found = sorted(
            images.get(version, []),
            key=lambda i: (i["timestamps"]["built"] or "", i["image"]),
        )
        earliest = {}
        for image in found:
            for kind, value in image["timestamps"].items():
                if value is not None and (earliest.get(kind) is None or value < earliest[kind]):
                    earliest[kind] = value
                earliest.setdefault(kind, None)
        index = {
            "version": version,
            "certificates": pem.count(b"-----BEGIN CERTIFICATE-----"),
            "sha256": hashlib.sha256(pem).hexdigest(),
            "timestamps": earliest,
            "images": [
                {k: i[k] for k in ("image", "source", "description", "timestamps")}
                for i in found
            ],
        }
        with open(path[: -len(".pem")] + ".json", "w") as f:
            json.dump(index, f, indent=2)
            f.write("\n")

    latest = os.path.join(HERE, "versions", "latest.txt")
    if versions:
        with open(latest, "w") as f:
            f.write("%d\n" % max(versions))


if __name__ == "__main__":
    main()
