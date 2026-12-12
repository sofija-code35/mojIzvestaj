# -*- coding: utf-8 -*-
import os
import sys

import ai_doktor as ai
import benchmark_kardio_100 as b
from speech_to_text import transkribiraj

TUKA = os.path.dirname(os.path.abspath(__file__))
if len(sys.argv) < 2:
    sys.exit(__doc__)
model = sys.argv[1]
if model == "--modeli":
    sys.exit("\n".join(m.id for m in ai._klient().models.list()))


def vo_tekst(pateka):
    os.environ["STT_MODEL"] = model
    return transkribiraj(pateka)


broj_na = {(z, a, p, d, plan): i for i, (z, a, p, d, mkb, plan, lek, w) in enumerate(b.S, 1)}


def transkript_od_wav(*slucaj):
    i = broj_na[slucaj]
    kesh = os.path.join(TUKA, "transkripti_v2", model.replace("/", "_"), f"{i:03d}.txt")
    if os.path.exists(kesh):
        with open(kesh, encoding="utf-8") as f:
            return f.read()
    try:
        tekst = vo_tekst(os.path.join(TUKA, "wavs", f"slucaj_{i:03d}.wav"))
    except Exception as e:
        print(f"[грешка при препознавање на говор, случај {i}]: {e}")
        return ""
    os.makedirs(os.path.dirname(kesh), exist_ok=True)
    with open(kesh, "w", encoding="utf-8") as f:
        f.write(tekst)
    return tekst


b.transkript = transkript_od_wav
limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else len(b.S)
b.cel_test(min(limit, len(b.S)))
