"""Replay seven named, digest-checked EPW files. The input folder stays separate."""

import argparse
from hashlib import sha1
from pathlib import Path

from sunpost.annual_print import audit, read
from sunpost.climate import climate
from sunpost.project import json_text

BASE = "https://github.com/NatLabRockies/OpenStudio-HPXML"
REVISION = "dd85e55afcd06d0fa6b9365547a9e18bc7ec84a9"
INPUTS = {
    "USA_AR_Fayetteville-Drake.Field.723445_TMY3.epw": "f85b26261f817cf4c7b47e9510b2f7139eebe54d",
    "USA_AZ_Phoenix-Sky.Harbor.Intl.AP.722780_TMY3.epw": "e7790e3dfcaca91df7dc68e4beb9896b8493eac0",
    "USA_NC_Charlotte-Douglas.Intl.AP.723140_TMY3.epw": "1c07991b4205271d48f5f71fe2793b80ccc5f057",
    "USA_NV_Las.Vegas-McCarran.Intl.AP.723860_TMY3.epw": "16967f80b5b1fce1b5ddff9c90150c480acbf7a7",
    "USA_OK_Oklahoma.City-Wiley.Post.Field.723544_TMY3.epw": "0469aff9e754950b2c1aaae36a5960ce3a53f1b3",
    "USA_TX_Dallas-Fort.Worth.Intl.AP.722590_TMY3.epw": "c46b401bd45c70a4f640d2439da6572fbb49b15f",
    "ZAF_Cape.Town.688160_IWEC.epw": "41ba4252f2531b5a9d211569d6bb919c0ec1aebe",
}


def replay(folder, plate):
    audit(plate)
    d = read(plate)
    rows = []
    for name, blob in INPUTS.items():
        f = folder / name
        raw = f.read_bytes()
        if sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() != blob:
            raise ValueError(f"Weather file does not match pinned revision: {name}")
        r = climate(d, f)
        print(
            r["station"],
            r["hourly"]["passed"],
            r["hourly"]["full_days"],
            r["midpoint_interpolation"]["passed"],
            flush=True,
        )
        rows.append(dict(input=name, blob=blob, **r))
    return dict(source=BASE + "/tree/" + REVISION + "/weather", stations=rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("weather", type=Path)
    p.add_argument("plate", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    data = replay(a.weather, a.plate)
    with a.out.open("x", encoding="utf-8") as fp:
        fp.write(json_text(data))
