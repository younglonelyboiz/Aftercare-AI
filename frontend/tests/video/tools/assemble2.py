import json, subprocess, os, wave, sys
NARR, AUDIO, REC, OUTNAME = sys.argv[1:5]
B = '/tmp/claude-1000/s/734970092792/scratchpad/build'
FF = open(f'{B}/env.sh').read().split('=',1)[1].strip()
R = json.load(open(f'{REC}/marks.json'))
vids = R['vids']; OFF = 0.3
marks = {}
for m in R['marks']: marks[(m['win'], m['label'])] = m['t']  # lấy lần cuối (câu hỏi thử lại)
def dur(p):
    w = wave.open(p); return w.getnframes() / w.getframerate()
SEG = f'{B}/seg2'; os.makedirs(SEG, exist_ok=True)
parts = []
for s in json.load(open(NARR)):
    a = f"{AUDIO}/{s['id']}.wav"; d = dur(a)
    t0 = marks[(s['win'], s['from'])] + OFF; t1 = marks[(s['win'], s['to'])] + OFF
    v = t1 - t0; T = d + 0.6
    if v > T: speed = min(v / T, 2.5); out = max(T, v / speed)
    else: speed = 1.0; out = T
    vf = f"setpts=PTS/{speed:.4f},fps=30,tpad=stop_mode=clone:stop_duration={max(0,out - v/speed)+0.1:.3f},scale=1600:900,format=yuv420p"
    af = f"apad=whole_dur={out:.3f},aresample=48000"
    o = f"{SEG}/{s['id']}.mp4"
    cmd = [FF, '-loglevel', 'error', '-y', '-ss', f'{t0:.3f}', '-t', f'{v:.3f}', '-i', vids[s['win']], '-i', a,
           '-vf', vf, '-af', af, '-t', f'{out:.3f}', '-c:v', 'libx264', '-preset', 'fast', '-crf', '20', '-c:a', 'aac', '-b:a', '160k', '-ac', '1', o]
    subprocess.run(cmd, check=True)
    print(s['id'], f'video {v:.1f}s x{speed:.2f} audio {d:.1f}s -> {out:.1f}s', flush=True)
    parts.append(o)
open(f'{B}/list2.txt', 'w').write(''.join(f"file '{p}'\n" for p in parts))
final = f'{B}/{OUTNAME}'
subprocess.run([FF, '-loglevel', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', f'{B}/list2.txt', '-c', 'copy', '-movflags', '+faststart', final], check=True)
print('DONE', final)
