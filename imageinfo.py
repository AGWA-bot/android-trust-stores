#!/usr/bin/env python3
"""Describe a factory image, with every date that can be found for it, as JSON.

usage: imageinfo.py URL BUILD_PROP [PREVIOUS_INFO_JSON]

The timestamps, roughly in the order they happen:

    built                 ro.build.date.utc in the system image
    factory_zip_created   the modification time of the files in the factory zip
    uploaded              the Last-Modified header of the download. Images
                          from before 2023 were uploaded again then.
    listed_month          the month given in Google's list of images
    security_patch        the security patch level, which is the nominal
                          release date rather than a real one
    first_seen            when a scheduled run of the workflow first found
                          the image in Google's list; null for images
                          collected by hand or backfilled

None of them is the date the image was published. For a recent image,
first_seen (if set) and uploaded are closest.
"""
import datetime
import email.utils
import io
import json
import os
import struct
import sys
import urllib.request
import zipfile

import listing
import remotezip


def iso(epoch):
    return datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


def zip_created(url):
    """The newest modification time in the zip, from the entries' "extended
    timestamp" fields, which unlike the basic zip timestamps are in UTC."""
    z = zipfile.ZipFile(io.BufferedReader(remotezip.HttpFile(url), 1 << 20))
    newest = None
    for info in z.infolist():
        extra = info.extra
        while len(extra) >= 4:
            tag, size = struct.unpack("<HH", extra[:4])
            if tag == 0x5455 and size >= 5 and extra[4] & 1:
                mtime = struct.unpack("<I", extra[5:9])[0]
                newest = max(newest or 0, mtime)
            extra = extra[4 + size :]
    return iso(newest) if newest else None


def uploaded(url):
    with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=60) as r:
        header = r.headers.get("Last-Modified")
    return iso(email.utils.parsedate_to_datetime(header).timestamp()) if header else None


def main():
    url, build_prop = sys.argv[1:3]
    previous = {}
    if len(sys.argv) > 3 and os.path.exists(sys.argv[3]):
        previous = json.load(open(sys.argv[3]))

    props = {}
    for line in open(build_prop, errors="replace"):
        key, eq, value = line.strip().partition("=")
        if eq and not key.startswith("#"):
            props.setdefault(key, value)

    label = url.rsplit("/", 1)[-1].split("-factory-")[0]
    listed = next((i for i in listing.images() if i["url"] == url), None)

    first_seen = previous.get("timestamps", {}).get("first_seen")
    if first_seen is None and os.environ.get("GITHUB_EVENT_NAME") == "schedule":
        first_seen = iso(datetime.datetime.now(datetime.timezone.utc).timestamp())

    built = props.get("ro.build.date.utc") or props.get("ro.system.build.date.utc")
    json.dump(
        {
            "image": label,
            "source": url,
            "description": listed["description"] if listed else None,
            "fingerprint": props.get("ro.system.build.fingerprint")
            or props.get("ro.build.fingerprint"),
            "android_version": props.get("ro.build.version.release"),
            "timestamps": {
                "built": iso(int(built)) if built else None,
                "factory_zip_created": zip_created(url),
                "uploaded": uploaded(url),
                "listed_month": listed["month"] if listed else None,
                "security_patch": props.get("ro.build.version.security_patch"),
                "first_seen": first_seen,
            },
            "conscrypt_version": None,
        },
        sys.stdout,
        indent=2,
    )
    print()


if __name__ == "__main__":
    main()
