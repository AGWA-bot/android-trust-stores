#!/bin/bash
# Pull the root certificate stores out of a Pixel factory image.
#
# Only system.img is downloaded from the factory image zip. The certificates
# are in two places in it: /system/etc/security/cacerts, and (from Android 14)
# inside the Conscrypt APEX in /system/apex. Other APEXes that carry a
# certificate directory are collected too.
#
# The Conscrypt APEX's certificates are also bundled into
# versions/<APEX version>.pem, and versions.py then rebuilds the index files
# beside the bundles.
#
# usage: factory.sh FACTORY_IMAGE_URL
set -euo pipefail
export LC_ALL=C

URL=$1
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=${RUNNER_TEMP:-/tmp}/factory-work
. "$HERE/lib.sh"

zip_name=$(basename "$URL")
label=${zip_name%%-factory-*}
if [ "$label" = "$zip_name" ]; then
    echo "$zip_name does not look like a factory image" >&2
    exit 1
fi
OUT=$HERE/factory/$label
echo "Factory image: $zip_name -> $OUT"

rm -rf "$WORK"
mkdir -p "$WORK"
IMG=$WORK/system.img
python3 "$HERE/remotezip.py" "$URL" 'image-*.zip!system.img' -o "$IMG"
fs_prepare "$IMG"

# Images of devices that boot with system-as-root have the system partition's
# files under /system. Older ones have them at the top.
SYS=/system
[ -n "$(fs_ls "$IMG" /system/etc/security/)" ] || SYS=

# Keeps the date the image was first seen when extracting it again.
[ ! -f "$OUT/info.json" ] || cp "$OUT/info.json" "$WORK/previous.json"
rm -rf "$OUT"
mkdir -p "$OUT"

fs_copy "$IMG" "$SYS/build.prop" "$WORK"
prop() {
    grep -m1 "^$1=" "$WORK/build.prop" | cut -d= -f2- || true
}

python3 "$HERE/imageinfo.py" "$URL" "$WORK/build.prop" "$WORK/previous.json" >"$OUT/info.json"

{
    echo "Source: $URL"
    fingerprint=$(prop ro.system.build.fingerprint)
    echo "Fingerprint: ${fingerprint:-$(prop ro.build.fingerprint)}"
    echo "Android version: $(prop ro.build.version.release)"
    echo "Security patch: $(prop ro.build.version.security_patch)"
    echo "Build date: $(prop ro.build.date)"
    echo
    echo "system:"
    for path in $(fs_copy_cacerts "$IMG" "$SYS" "$OUT/system"); do
        echo "    $path: $(count_certs "$OUT/system/$path") certificates"
    done
} >"$OUT/info.txt"

# bundle DIR VERSION: writes the certificates in DIR to versions/VERSION.pem,
# unless that version has been bundled before, and notes the version in the
# image's info.json.
bundle() {
    local dir=$1 version=$2 versions=$HERE/versions file
    mkdir -p "$versions"
    # Only the certificates: the files also have a text dump of each one.
    for file in "$dir"/*; do
        sed -n '/^-----BEGIN CERTIFICATE-----/,/^-----END CERTIFICATE-----/p' "$file"
    done >"$WORK/bundle.pem"
    if [ ! -e "$versions/$version.pem" ]; then
        cp "$WORK/bundle.pem" "$versions/$version.pem"
    elif ! cmp -s "$WORK/bundle.pem" "$versions/$version.pem"; then
        echo "warning: this image's certificates differ from versions/$version.pem, which is left as it is" >&2
    fi
    jq --argjson version "$version" '.conscrypt_version = $version' "$OUT/info.json" >"$WORK/info.json"
    mv "$WORK/info.json" "$OUT/info.json"
}

if [ -n "$(fs_ls "$IMG" "$SYS/apex/")" ]; then
    fs_copy "$IMG" "$SYS/apex" "$WORK"
    for apex in "$WORK"/apex/*apex; do
        # Android 10 images can have unpacked APEX directories instead.
        [ -f "$apex" ] || continue
        apex_unpack "$apex" "$WORK/unpacked"
        read -r name version < <(apex_manifest "$WORK/unpacked")
        file=$(basename "$apex")
        dest=$OUT/apex/${file%.*}
        paths=$(fs_copy_cacerts "$WORK/unpacked/apex_payload.img" "" "$dest")
        [ -n "$paths" ] || continue
        {
            echo
            echo "system/apex/$file:"
            echo "    name: $name"
            echo "    version: $version"
            echo "    sha256: $(sha256sum "$apex" | cut -d' ' -f1)"
            for path in $paths; do
                echo "    $path: $(count_certs "$dest/$path") certificates"
            done
        } >>"$OUT/info.txt"
        if [ "$name" = com.android.conscrypt ] && [ -d "$dest/cacerts" ]; then
            bundle "$dest/cacerts" "$version"
        fi
    done
fi

python3 "$HERE/versions.py"

rm -rf "$WORK"
echo
cat "$OUT/info.txt"
cat "$OUT/info.json"
