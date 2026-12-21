"""Ghép video demo từ bản quay Playwright + giọng đọc.

    python assemble3.py <narration.json> <thư mục audio> <thư mục quay (có marks.json)> <file mp4 ra>

Mỗi đoạn lời thoại gắn với một cửa sổ và hai mốc (from, to) trong marks.json. Đoạn hình dài hơn lời thì tua nhanh
tối đa 2,5 lần; lời dài hơn hình thì giữ khung cuối. ffmpeg lấy từ biến FFMPEG, nếu không có thì từ gói imageio-ffmpeg.
"""
import json
import os
import subprocess
import sys
import tempfile
import wave

NARR, AUDIO, REC, OUT = sys.argv[1:5]
FF = os.environ.get("FFMPEG")
if not FF:
    import imageio_ffmpeg
    FF = imageio_ffmpeg.get_ffmpeg_exe()

R = json.load(open(f"{REC}/marks.json"))
vids = R["vids"]
OFF = 0.3        # bù độ trễ giữa mốc ghi trong script và khung hình
MAX_SPEED = float(os.environ.get("MAX_SPEED", "2.5"))
marks = {}
for m in R["marks"]:
    marks[(m["win"], m["label"])] = m["t"]  # nhãn lặp (câu hỏi thử lại) lấy lần cuối


def dur(path):
    with wave.open(path) as w:
        return w.getnframes() / w.getframerate()


seg_dir = tempfile.mkdtemp(prefix="seg_")
parts, total = [], 0.0
for s in json.load(open(NARR)):
    a = f"{AUDIO}/{s['id']}.wav"
    d = dur(a)
    t0 = marks[(s["win"], s["from"])] + OFF
    t1 = marks[(s["win"], s["to"])] + OFF
    v = t1 - t0
    if v <= 0:
        raise SystemExit(f"{s['id']}: mốc {s['from']} -> {s['to']} không hợp lệ ({v:.2f}s)")
    T = d + 0.6
    if v > T:
        speed = min(v / T, MAX_SPEED)
        out = max(T, v / speed)
    else:
        speed, out = 1.0, T
    vf = (f"setpts=PTS/{speed:.4f},fps=30,tpad=stop_mode=clone:stop_duration={max(0, out - v / speed) + 0.1:.3f},"
          "scale=1600:900,format=yuv420p")
    af = f"apad=whole_dur={out:.3f},aresample=48000"
    o = f"{seg_dir}/{s['id']}.mp4"
    subprocess.run([FF, "-loglevel", "error", "-y", "-ss", f"{t0:.3f}", "-t", f"{v:.3f}", "-i", vids[s["win"]], "-i", a,
                    "-vf", vf, "-af", af, "-t", f"{out:.3f}", "-c:v", "libx264", "-preset", "fast", "-crf", "20",
                    "-c:a", "aac", "-b:a", "160k", "-ac", "1", o], check=True)
    total += out
    print(f"{s['id']} {s['win']:14} video {v:5.1f}s x{speed:.2f}  audio {d:4.1f}s -> {out:5.1f}s", flush=True)
    parts.append(o)

lst = f"{seg_dir}/list.txt"
with open(lst, "w") as f:
    f.writelines(f"file '{p}'\n" for p in parts)
subprocess.run([FF, "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy",
                "-movflags", "+faststart", OUT], check=True)
print(f"DONE {OUT}  ~{int(total // 60)}:{int(total % 60):02d}")
