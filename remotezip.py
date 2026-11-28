#!/usr/bin/env python3
"""List or extract members of a zip file on a web server without downloading
the whole archive, using HTTP range requests.

A member path may descend into a zip stored (uncompressed) inside the outer
zip by joining the names with "!", which is how Pixel factory images carry
their partition images:

    remotezip.py URL                          list the outer zip
    remotezip.py URL 'image-*.zip!'           list a nested zip
    remotezip.py URL 'image-*.zip!system.img' -o system.img

Each path component is a glob matched against the member's base name and
must match exactly one member.
"""
import argparse
import fnmatch
import io
import shutil
import struct
import sys
import time
import urllib.error
import urllib.request
import zipfile


class HttpFile(io.RawIOBase):
    """A read-only seekable file backed by HTTP range requests."""

    def __init__(self, url):
        self.url = url
        self.pos = 0
        with self._open(urllib.request.Request(url, method="HEAD")) as r:
            self.size = int(r.headers["Content-Length"])

    @staticmethod
    def _open(req):
        for attempt in range(5):
            try:
                return urllib.request.urlopen(req, timeout=120)
            except urllib.error.HTTPError as e:
                if e.code < 500 or attempt == 4:
                    raise
            except OSError:
                if attempt == 4:
                    raise
            time.sleep(2 ** attempt)

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        base = (0, self.pos, self.size)[whence]
        self.pos = base + offset
        return self.pos

    def readinto(self, buf):
        n = min(len(buf), self.size - self.pos)
        if n <= 0:
            return 0
        req = urllib.request.Request(
            self.url, headers={"Range": "bytes=%d-%d" % (self.pos, self.pos + n - 1)}
        )
        with self._open(req) as r:
            if r.status != 206:
                raise OSError("server ignored the range request")
            data = r.read()
        buf[: len(data)] = data
        self.pos += len(data)
        return len(data)


class Window(io.RawIOBase):
    """A slice of another seekable file."""

    def __init__(self, f, offset, size):
        self.f, self.offset, self.size, self.pos = f, offset, size, 0

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        base = (0, self.pos, self.size)[whence]
        self.pos = base + offset
        return self.pos

    def readinto(self, buf):
        n = min(len(buf), self.size - self.pos)
        if n <= 0:
            return 0
        self.f.seek(self.offset + self.pos)
        data = self.f.read(n)
        buf[: len(data)] = data
        self.pos += len(data)
        return len(data)


def find(z, pattern):
    hits = [
        i
        for i in z.infolist()
        if not i.is_dir() and fnmatch.fnmatch(i.filename.rsplit("/", 1)[-1], pattern)
    ]
    if len(hits) != 1:
        names = ", ".join(i.filename for i in hits) or "nothing"
        sys.exit("%r matches %s" % (pattern, names))
    return hits[0]


def descend(f, z, pattern):
    """Opens a zip stored inside zip z, which was read from file f."""
    info = find(z, pattern)
    if info.compress_type != zipfile.ZIP_STORED:
        sys.exit("%s is compressed, cannot look inside it remotely" % info.filename)
    f.seek(info.header_offset)
    header = f.read(30)
    name_len, extra_len = struct.unpack("<HH", header[26:30])
    start = info.header_offset + 30 + name_len + extra_len
    sub = io.BufferedReader(Window(f, start, info.file_size), 1 << 20)
    return sub, zipfile.ZipFile(sub)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("url")
    p.add_argument("member", nargs="?", default="")
    p.add_argument("-o", "--output", help="write the member here")
    args = p.parse_args()

    f = io.BufferedReader(HttpFile(args.url), 1 << 20)
    z = zipfile.ZipFile(f)
    *outer, last = args.member.split("!")
    for pattern in outer:
        f, z = descend(f, z, pattern)

    if not last:
        for i in z.infolist():
            print("%12d  %s" % (i.file_size, i.filename))
        return
    if not args.output:
        sys.exit("-o is required to extract a member")
    info = find(z, last)
    with z.open(info) as src, open(args.output, "wb") as dst:
        shutil.copyfileobj(src, dst, 1 << 20)
    print("%s: %d bytes" % (info.filename, info.file_size), file=sys.stderr)


if __name__ == "__main__":
    main()
