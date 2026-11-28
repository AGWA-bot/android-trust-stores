# Helpers for reading Android filesystem images and APEX files. Source this
# file.
#
# Android partition images and APEX payloads are ext4 or EROFS filesystem
# images. They are read here with userspace tools (debugfs, fsck.erofs), so
# nothing needs to be mounted and nothing needs root.

# fs_prepare IMAGE: makes IMAGE readable by the fs_* functions. Sparse images
# are expanded in place and EROFS images are unpacked next to the image.
fs_prepare() {
    local img=$1 magic
    magic=$(od -An -tx1 -N4 "$img" | tr -d ' ')
    if [ "$magic" = 3aff26ed ]; then
        simg2img "$img" "$img.raw"
        mv "$img.raw" "$img"
    fi
    if [ "$(od -An -tx1 -j1024 -N4 "$img" | tr -d ' ')" = e2e1f5e0 ]; then
        rm -rf "$img.tree"
        fsck.erofs --extract="$img.tree" --no-preserve "$img" >/dev/null
    elif [ "$(od -An -tx1 -j1080 -N2 "$img" | tr -d ' ')" != 53ef ]; then
        echo "$img: neither ext4 nor EROFS" >&2
        return 1
    fi
}

# fs_ls IMAGE DIR: prints the names in DIR, one per line. Prints nothing if
# DIR does not exist.
fs_ls() {
    local img=$1 dir=$2
    if [ -d "$img.tree" ]; then
        [ -d "$img.tree$dir" ] && ls -A "$img.tree$dir"
    else
        debugfs -R "ls -p $dir" "$img" 2>/dev/null |
            awk -F/ 'NF >= 6 && $6 != "." && $6 != ".." {print $6}'
    fi
    return 0
}

# fs_copy IMAGE PATH DEST: copies the file or directory PATH into the
# directory DEST.
fs_copy() {
    local img=$1 path=$2 dest=$3
    mkdir -p "$dest"
    if [ -d "$img.tree" ]; then
        cp -R "$img.tree$path" "$dest/"
    else
        # debugfs complains that it cannot restore the files' ownership.
        debugfs -R "rdump $path $dest" "$img" >/dev/null 2>&1
        [ -e "$dest/$(basename "$path")" ]
    fi
    chmod -R u+rwX,go+rX,go-w "$dest"
}

# fs_copy_cacerts IMAGE PREFIX DEST: copies the certificate directories
# (cacerts, cacerts_wfa, ...) found in PREFIX/ and PREFIX/etc/security/ of the
# image to the same paths under DEST. Prints the paths it copied.
fs_copy_cacerts() {
    local img=$1 prefix=$2 dest=$3 dir name
    for dir in "" /etc/security; do
        for name in $(fs_ls "$img" "$prefix$dir/" | grep '^cacerts' || true); do
            fs_copy "$img" "$prefix$dir/$name" "$dest$dir"
            echo "${dir#/}${dir:+/}$name"
        done
    done
}

# apex_unpack APEX DIR: unpacks an APEX (or compressed APEX) into DIR, leaving
# the payload filesystem ready for the fs_* functions at DIR/apex_payload.img.
apex_unpack() {
    local apex=$1 dir=$2
    rm -rf "$dir"
    mkdir -p "$dir"
    unzip -q -o "$apex" -d "$dir"
    if [ -f "$dir/original_apex" ]; then
        # A compressed APEX wraps the real one.
        mv "$dir/original_apex" "$dir.inner"
        rm -rf "$dir"
        mkdir -p "$dir"
        unzip -q -o "$dir.inner" -d "$dir"
        rm -f "$dir.inner"
    fi
    fs_prepare "$dir/apex_payload.img"
}

# apex_manifest DIR: prints the name and version from an unpacked APEX's
# manifest, separated by a space.
apex_manifest() {
    python3 -I - "$1/apex_manifest.pb" <<'EOF'
import sys

# apex_manifest.pb is a protobuf: field 1 is the name, field 2 the version.
data = open(sys.argv[1], "rb").read()
pos, name, version = 0, "?", 0


def varint():
    global pos
    value = shift = 0
    while True:
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        shift += 7
        if not byte & 0x80:
            return value


while pos < len(data):
    key = varint()
    field, wire = key >> 3, key & 7
    if wire == 0:
        value = varint()
        if field == 2:
            version = value
    elif wire == 2:
        length = varint()
        if field == 1:
            name = data[pos : pos + length].decode()
        pos += length
    else:
        break
print(name, version)
EOF
}

# count_certs DIR: prints the number of files in DIR.
count_certs() {
    find "$1" -type f | wc -l | tr -d ' '
}
