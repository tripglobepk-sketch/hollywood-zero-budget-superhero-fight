#!/usr/bin/env python3
"""Download the free CC0 environment assets (Poly Haven) used by the scene.

Usage: python3 scripts/get_assets.py [--dest assets]
Poly Haven assets are CC0 (public domain). No login or API key is needed.
"""
import argparse
import json
import os
import sys
import urllib.request

UA = {"User-Agent": "hollywood-zero-budget/1.0 (free fan film project)"}

HDRI = ("shanghai_bund", "4k", "hdr")

# asset id -> texture maps to fetch at 2k (jpg)
TEXTURES = {
    "concrete_floor_damaged_01": ["Diffuse", "nor_gl", "Rough", "AO", "Displacement"],
    "asphalt_02": ["Diffuse", "nor_gl", "Rough", "AO"],
    "metal_plate": ["Diffuse", "nor_gl", "Rough", "Metallic", "AO"],
    "corrugated_iron_02": ["Diffuse", "nor_gl", "Rough", "AO"],
}
TEX_RES = "2k"


def api(path):
    req = urllib.request.Request("https://api.polyhaven.com" + path, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def download(url, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 1024:
        print("have", dest)
        return
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=180) as r, open(dest + ".part", "wb") as f:
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            f.write(chunk)
    os.replace(dest + ".part", dest)
    print("got ", dest, os.path.getsize(dest) // 1024, "KB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", default="assets")
    a = ap.parse_args()
    hdir = os.path.join(a.dest, "hdri")
    tdir = os.path.join(a.dest, "textures")
    os.makedirs(hdir, exist_ok=True)
    os.makedirs(tdir, exist_ok=True)

    name, res, fmt = HDRI
    f = api("/files/" + name)
    url = f["hdri"][res][fmt]["url"]
    download(url, os.path.join(hdir, "%s_%s.%s" % (name, res, fmt)))

    for tex, maps in TEXTURES.items():
        try:
            f = api("/files/" + tex)
        except Exception as e:  # noqa
            print("WARN could not query", tex, e)
            continue
        for m in maps:
            if m not in f:
                print("WARN map missing", tex, m)
                continue
            try:
                url = f[m][TEX_RES]["jpg"]["url"]
            except Exception as e:  # noqa
                print("WARN no jpg for", tex, m, e)
                continue
            ext = os.path.splitext(url.split("?")[0])[1] or ".jpg"
            download(url, os.path.join(tdir, "%s_%s_%s%s" % (tex, m, TEX_RES, ext)))
    print("assets ready in", os.path.abspath(a.dest))


if __name__ == "__main__":
    sys.exit(main())
