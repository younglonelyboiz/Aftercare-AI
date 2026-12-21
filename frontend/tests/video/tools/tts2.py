import json, sys, time, os, numpy as np
from vieneu import Vieneu
voice, narr, out = sys.argv[1], sys.argv[2], sys.argv[3]; only = sys.argv[4:]
os.makedirs(out, exist_ok=True)
t = time.time(); v = Vieneu(); print('loaded', round(time.time()-t,1), flush=True)
print([l for l in v.list_preset_voices()][:30], flush=True)
for s in json.load(open(narr)):
    if only and s['id'] not in only: continue
    t = time.time(); a = v.infer(s['text'], voice=voice)
    v.save(a, f"{out}/{s['id']}.wav"); print(s['id'], round(len(a)/48000,1), 's audio in', round(time.time()-t,1), flush=True)
