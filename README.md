# android-trust-stores

Android's root certificate trust stores, collected by a GitHub Actions
workflow.

## From Pixel factory images (`factory/`)

The `extract-factory-image` workflow takes a device codename (or the URL of a
specific image from <https://developers.google.com/android/images>), fetches
`system.img` out of the factory image, and commits the certificate
directories it finds under `factory/<device>-<build>/`. It runs every day for
the newest image of the Pixel 11 (`cubs`), and can be run by hand for others.
An image that has been collected before is not downloaded again; the run then
makes an empty commit, which keeps GitHub from turning the schedule off for
inactivity.

    info.txt                        build details, APEX versions, counts
    system/etc/security/cacerts/    the system partition's root store
    apex/<apex file>/cacerts/       the root store in the Conscrypt APEX
    apex/<apex file>/...            certificate directories in other APEXes

Since Android 14 the roots that apps actually use come from the Conscrypt
APEX, which is updated separately from the system image; the copy collected
here is the one preinstalled in the image. The Wi-Fi APEX carries the Wi-Fi
Alliance roots (`cacerts_wfa`) used for Passpoint.

## Root store by Conscrypt version (`versions/`)

The same workflow bundles the Conscrypt APEX's certificates into a single PEM
file named after the APEX's version code:

    versions/<APEX version>.pem     the roots shipped in that Conscrypt version
    versions/latest.txt             the highest version collected so far

They are published with GitHub Pages:

    base=https://agwa-bot.github.io/android-trust-stores/versions
    curl -fsS -o roots.pem "$base/$(curl -fsS "$base/latest.txt").pem"

A bundle is written the first time a version is seen and not touched again.
Version codes increase with each Conscrypt release, but a new version does
not necessarily have different roots. Images older than Android 14 have no
roots in the APEX and add nothing here.

Each certificate file is named by the hash of its subject, as on the device.

`remotezip.py` reads the factory image with HTTP range requests, so only
`system.img` (about 5% of the archive) is downloaded. The filesystem images
are read with `debugfs` and `fsck.erofs`, without mounting anything:

    sudo apt-get install erofs-utils android-sdk-libsparse-utils
    ./factory.sh https://dl.google.com/dl/android/aosp/<device>-<build>-factory-<hash>.zip

This needs Ubuntu 26.04 or an equally recent erofs-utils: the 1.7.1 in
Ubuntu 24.04 silently truncates files when extracting the Pixel 11's system
image.

This has been run on images from Android 8.1 (Nexus 6P) to Android 17
(Pixel 11). Older images also have `cacerts_google` and `cacerts_wfa`
directories on the system partition, which are collected as well.
