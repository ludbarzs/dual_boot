#!/usr/bin/env python3
"""
Rebuild NuvioTV-1.9.6-LanCast.wgt from the official NuvioTVSmart GitHub release
with lan-cast.js and the Tizen appControl hook injected.
"""

import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

RELEASE_URL = "https://github.com/NuvioMedia/NuvioTVSmart/releases/download/1.9.6/NuvioTV-Tizen-1.9.6.wgt"
HOOK = 'if(globalThis.__NUVIO_LAN_URL__)return{uri:globalThis.__NUVIO_LAN_URL__,data:[{key:"contentTarget",value:[globalThis.__NUVIO_LAN_URL__]}]};'


def patch_bundle(src: str, label: str) -> str:
    idx = src.find("getRequestedAppControl")
    if idx == -1:
        raise RuntimeError(f"getRequestedAppControl not found in {label}")
    try_idx = src.rfind("try{", max(0, idx - 300), idx)
    if try_idx == -1:
        raise RuntimeError(f"try{{ not found before getRequestedAppControl in {label}")
    return src[:try_idx] + HOOK + src[try_idx:]


def main() -> int:
    here = Path(__file__).resolve().parent
    orig = here / "work" / "orig.wgt"
    orig.parent.mkdir(parents=True, exist_ok=True)
    if not orig.exists():
        print(f"Downloading {RELEASE_URL} ...")
        urllib.request.urlretrieve(RELEASE_URL, orig)

    lan_cast = (here / "lan-cast.js").read_text(encoding="utf-8")
    out = here / "NuvioTV-1.9.6-LanCast.wgt"

    with zipfile.ZipFile(orig, "r") as zin, zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "index.html":
                html = data.decode("utf-8")
                html = html.replace("</body>", '  <script defer src="lan-cast.js"></script>\n</body>', 1)
                data = html.encode("utf-8")
            elif item.filename in ("app.bundle.js", "app.bundle.legacy.js"):
                data = patch_bundle(data.decode("utf-8"), item.filename).encode("utf-8")
            zout.writestr(item, data)
        zout.writestr("lan-cast.js", lan_cast)

    print(f"Built {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
