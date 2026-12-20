#!/usr/bin/env python3
"""Adds Sorcery card pictures that aren't here yet: lists the official public picture folder, downloads each new
PNG, shrinks it to WebP (680 px on the long side) into img/<slug>.webp, and rewrites manifest.json.

The folder is the one https://api.sorcerytcg.com names as "the public image folder". Files are named by printing slug,
e.g. 006-apply_alkahest-b-s.png. Listing uses the Drive API when a DRIVE_API_KEY is set, otherwise Drive's public
embedded folder view. Needs Pillow.
"""
import html
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

from PIL import Image

FOLDER = "17IrJkRGmIU9fDSTU2JQEU9JlFzb5liLJ"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
IMG = os.path.join(ROOT, "img")
ALLOWED = {"drive.google.com", "drive.usercontent.google.com", "www.googleapis.com"}
UA = {"User-Agent": "TheCollector-pictures/1.0 (github.com/xOfekShovalx/collector-sorcery-images)"}
SLUG = re.compile(r"^[0-9a-z][0-9a-z_\-]*$")
LIMIT = int(os.environ.get("LIMIT", "2500"))  # per run; the next run carries on


def get(url, limit=60_000_000):
    if urllib.parse.urlparse(url).hostname not in ALLOWED:
        raise ValueError(f"not an allowed host: {url}")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise IOError("file larger than expected")
    return data


def list_api(key):
    out, token = {}, ""
    while True:
        q = urllib.parse.urlencode({"q": f"'{FOLDER}' in parents and trashed = false", "key": key, "pageSize": 1000,
                                    "fields": "nextPageToken,files(id,name)", **({"pageToken": token} if token else {})})
        d = json.loads(get("https://www.googleapis.com/drive/v3/files?" + q))
        for f in d.get("files", []):
            out[f["name"]] = f["id"]
        token = d.get("nextPageToken")
        if not token:
            return out


def list_embedded():
    page = get(f"https://drive.google.com/embeddedfolderview?id={FOLDER}").decode("utf-8", "replace")
    out = {}
    for m in re.finditer(r'id="entry-([\w-]+)".*?class="flip-entry-title">([^<]+)<', page, re.S):
        out[html.unescape(m.group(2)).strip()] = m.group(1)
    return out


def main():
    key = os.environ.get("DRIVE_API_KEY")
    files = list_api(key) if key else list_embedded()
    pngs = {n[:-4]: i for n, i in files.items() if n.lower().endswith(".png") and SLUG.match(n[:-4].lower())}
    print(f"Folder lists {len(files)} files, {len(pngs)} card pictures")
    if not pngs:
        print("Nothing listed; the folder view may have changed", file=sys.stderr)
        return 1
    os.makedirs(IMG, exist_ok=True)
    have = {f[:-5] for f in os.listdir(IMG) if f.endswith(".webp")}
    todo = sorted(s for s in pngs if s.lower() not in have)
    print(f"{len(have)} already here, {len(todo)} new; doing up to {LIMIT}")
    done = failed = 0
    for slug in todo[:LIMIT]:
        try:
            data = get(f"https://drive.usercontent.google.com/download?id={pngs[slug]}&export=download")
            im = Image.open(io.BytesIO(data))
            im.load()
            im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
            im.thumbnail((680, 680), Image.LANCZOS)
            im.save(os.path.join(IMG, slug.lower() + ".webp"), "WEBP", quality=80, method=6)
            done += 1
        except Exception as e:
            failed += 1
            print(f"  {slug}: {e}")
            if failed > 50 and done == 0:
                break
            time.sleep(2)
    names = sorted(f[:-5] for f in os.listdir(IMG) if f.endswith(".webp"))
    json.dump({"updated": time.strftime("%Y-%m-%d"), "pictures": names}, open(os.path.join(ROOT, "manifest.json"), "w"), separators=(",", ":"))
    print(f"Added {done}, failed {failed}; {len(names)} pictures in total")
    return 0


if __name__ == "__main__":
    sys.exit(main())
