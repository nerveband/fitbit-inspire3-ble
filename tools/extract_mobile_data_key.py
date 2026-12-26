#!/usr/bin/env python3
"""Extract the per-device GoldenGate mobile-data key from a rooted Android install.

The Google Health app keeps the AES keys in a plain BKS keystore in its private data
directory. The store passphrase is derived in the app as:

    android_id + mobileDataInstanceId + uid

  defpackage/xjl.java:92-96 (BKS, MobileDataKeyManagerKeyStore.keystore, passphrase)
  defpackage/pbz.java:54    (entry name is the key id as a decimal string)

Usage:
  python3 extract_mobile_data_key.py [--serial emulator-5554]
Requires: adb, a rooted or userdebug device, and pyjks >= 20 for BKS support.
"""
import argparse
import os
import re
import subprocess
import sys

PKG = "com.fitbit.FitbitMobile"
STORE = "MobileDataKeyManagerKeyStore.keystore"


def adb(serial, *args, binary=False):
    cmd = ["adb"] + (["-s", serial] if serial else []) + list(args)
    out = subprocess.run(cmd, capture_output=True, check=False)
    if out.returncode != 0:
        raise RuntimeError("%s failed: %s" % (" ".join(cmd), out.stderr.decode()[:300]))
    return out.stdout if binary else out.stdout.decode("utf-8", "replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--serial", default=None)
    ap.add_argument("--workdir", default=os.path.expanduser("~/fitbit-inspire3-re/keys"))
    args = ap.parse_args()
    s = args.serial
    os.makedirs(args.workdir, exist_ok=True)

    who = adb(s, "shell", "id").strip()
    if "uid=0" not in who:
        sys.exit("not root on device: %s" % who)

    data = adb(s, "shell", "find", "/data/data/%s" % PKG, "-name", STORE, "-o", "-name", "*.keystore")
    path = None
    for line in data.splitlines():
        if STORE in line:
            path = line.strip()
    if not path:
        sys.exit("no %s under /data/data/%s yet; has the app signed in and paired?" % (STORE, PKG))
    print("keystore:", path)

    raw = adb(s, "exec-out", "cat", path, binary=True)
    store_path = os.path.join(args.workdir, STORE)
    open(store_path, "wb").write(raw)
    print("saved:", store_path, len(raw), "bytes")

    # On Android 8+ the app sees a per app ANDROID_ID (its ssaid), not the shell's
    # `settings get secure android_id`. Read the package's ssaid from the system settings
    # file (root), and keep the shell value as a fallback.
    def read_android_ids():
        ids = []
        blob = adb(s, "shell", "cat", "/data/system/users/0/settings_ssaid.xml", binary=True)
        if blob:
            i = blob.find(b"com.fitbit.FitbitMobile")
            if i != -1:
                window = blob[max(0, i - 400):i].decode("latin-1")
                ids.extend(re.findall(r"[0-9a-f]{16}", window)[-1:])
        ids.append(adb(s, "shell", "settings", "get", "secure", "android_id").strip())
        return list(dict.fromkeys(x for x in ids if x))

    uid = adb(s, "shell", "stat", "-c", "%u", "/data/data/%s" % PKG).strip()
    listing = adb(s, "shell", "ls", "/data/data/%s/shared_prefs/" % PKG)
    instance = None
    for name in listing.split():
        content = adb(s, "exec-out", "cat", "/data/data/%s/shared_prefs/%s" % (PKG, name))
        m = re.search(r'"mobileDataInstanceId"[^>]*>([^<]+)<', content or "")
        if m:
            instance = m.group(1)
            break
    if instance is None:
        # qvn.g(): when the pref is absent the app uses String.valueOf(Process.myUid())
        print("mobileDataInstanceId pref absent; falling back to the uid (qvn.g())")
        instance = uid
    if not uid or not instance:
        sys.exit("missing passphrase inputs")

    try:
        import jks
    except ImportError:
        sys.exit("pip install pyjks (>=20) for BKS support")

    ks = None
    for aid in read_android_ids():
        passphrase = aid + instance + uid
        print("trying android_id %s (passphrase length %d)" % (aid, len(passphrase)))
        try:
            ks = jks.bks.BksKeyStore.load(store_path, passphrase)
            print("opened the store with that android_id")
            break
        except Exception:
            ks = None
    if ks is None:
        sys.exit("no passphrase candidate opened the store")
    entries = ks.entries.items() if isinstance(ks.entries, dict) else [(e.alias, e) for e in ks.entries]
    print("aliases:", [alias for alias, _ in entries])
    for alias, e in entries:
        key = e.key if hasattr(e, "key") else e
        print("alias %s -> %s %d bytes" % (alias, type(key).__name__, len(key)))
        print("   hex:", key.hex())


if __name__ == "__main__":
    main()
