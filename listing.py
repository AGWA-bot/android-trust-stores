#!/usr/bin/env python3
"""Read Google's list of Pixel factory images.

    listing.py latest DEVICE     print the URL of the device's newest image
    listing.py monthly DEVICE    print one image URL for each month, oldest first

Where a month has several images (builds for particular carriers or regions),
"monthly" prefers the one that is not restricted to any.
"""
import re
import sys
import time
import urllib.request

PAGE = "https://developers.google.com/android/images"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
LINK = re.compile(
    r'href="(https://dl\.google\.com/dl/android/aosp/'
    r'([a-z0-9_]+)-([a-z0-9.]+)-factory-[0-9a-f]+\.zip)"'
)
DESCRIPTION = re.compile(r"<td>(.*?)</td>", re.S)
MONTH = re.compile(r"\b(%s)[a-z]* (20\d\d)\b" % "|".join(MONTHS))


def images():
    """Returns the listed images in page order: for each device, oldest first."""
    # The cookie acknowledges the terms shown in front of the list.
    req = urllib.request.Request(PAGE, headers={"Cookie": "devsite_wall_acks=nexus-image-tos"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                page = r.read().decode()
            break
        except OSError:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)
    found = []
    for row in page.split("<tr")[1:]:
        link = LINK.search(row)
        description = DESCRIPTION.search(row)
        if not link or not description:
            continue
        text = re.sub(r"\s+", " ", description.group(1)).replace("&amp;", "&").strip()
        month = MONTH.search(text)
        found.append(
            {
                "url": link.group(1),
                "device": link.group(2),
                "build": link.group(3),
                "description": text,
                # "2026-11", from "17.0.0 (CP4A.261105.040.D1, Nov 2026)"
                "month": "%s-%02d" % (month.group(2), MONTHS.index(month.group(1)) + 1)
                if month
                else None,
                # Nothing after the month: not a carrier or regional build.
                "general": bool(month) and text.endswith(month.group(0) + ")"),
            }
        )
    return found


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("latest", "monthly"):
        sys.exit(__doc__)
    mine = [i for i in images() if i["device"] == sys.argv[2]]
    if not mine:
        sys.exit("No factory image listed for " + sys.argv[2])
    if sys.argv[1] == "latest":
        print(mine[-1]["url"])
        return
    by_month = {}
    for image in mine:
        if image["month"] is None:
            continue
        chosen = by_month.get(image["month"])
        if chosen is None or (image["general"] and not chosen["general"]):
            by_month[image["month"]] = image
    for month in sorted(by_month):
        print(by_month[month]["url"])


if __name__ == "__main__":
    main()
