"""Ghép video cô đọng: giao diện nằm trọn khung, phụ đề ở dải riêng phía dưới nên không che giao diện.

    python assemble4.py narration4.json <thư mục audio> <thư mục quay có marks.json> <mp4 ra>

Mỗi đoạn lời gắn với một hoặc nhiều khoảng [mốc đầu, mốc cuối]; đoạn chờ mô hình trả lời nằm ngoài các khoảng nên bị bỏ.
"""
import json, os, subprocess, sys, tempfile, wave
from concurrent.futures import ThreadPoolExecutor

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

NARR, AUDIO, REC, OUT = sys.argv[1:5]
FF = imageio_ffmpeg.get_ffmpeg_exe()
MAX = float(os.environ.get("MAX_SPEED", "1.08"))
OFF = float(os.environ.get("OFF", "0.3"))
W, H, UW, UH = 1920, 1080, 1760, 990  # khung và phần giao diện
R = json.load(open(f"{REC}/marks.json"))
marks = {(m["win"], m["label"]): m["t"] for m in R["marks"]}  # câu hỏi lại: lấy lần cuối
tmp = tempfile.mkdtemp(prefix="seg4_")
font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 34)


def build(s):
    with wave.open(f"{AUDIO}/{s['id']}.wav") as w:
        d = w.getnframes() / w.getframerate()
    rs = [(marks[(s["win"], a)] + OFF, marks[(s["win"], b)] + OFF) for a, b in s["ranges"]]
    v = sum(b - a for a, b in rs)
    assert all(b > a for a, b in rs), (s["id"], rs)
    out = max(d + 0.7, v / MAX) if v > d + 0.7 else d + 0.7
    k = max(v / out, 1.0)
    bg = Image.new("RGB", (W, H), "#1f2937")
    dr = ImageDraw.Draw(bg)
    dr.text((W / 2, UH + (H - UH) / 2), s["cap"], font=font, fill="white", anchor="mm")
    png, o = f"{tmp}/{s['id']}.png", f"{tmp}/{s['id']}.mp4"
    bg.save(png)
    inp, fc = [], ""
    for i, (a, b) in enumerate(rs):
        inp += ["-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", R["vids"][s["win"]]]
        fc += f"[{i}:v]setpts=(PTS-STARTPTS)/{k:.4f},fps=30,scale={UW}:{UH}:flags=lanczos,setsar=1[v{i}];"
    n = len(rs)
    fc += "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1,tpad=stop_mode=clone:stop_duration=6[u];"
    fc += f"[{n}:v][u]overlay={(W - UW) // 2}:0,format=yuv420p[v];[{n + 1}:a]adelay=200:all=1,apad=whole_dur={out:.3f},aresample=48000[a]"
    subprocess.run([FF, "-v", "error", "-y", *inp, "-loop", "1", "-framerate", "30", "-i", png, "-i", f"{AUDIO}/{s['id']}.wav",
                    "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", f"{out:.3f}", "-c:v", "libx264", "-preset", "fast",
                    "-crf", "19", "-threads", "3", "-c:a", "aac", "-b:a", "160k", "-ac", "1", o], check=True)
    return s["id"], v, k, d, out, o


with ThreadPoolExecutor(2) as ex:
    res = list(ex.map(build, json.load(open(NARR))))
t = 0
for i, v, k, d, out, o in res:
    print(f"{int(t // 60)}:{t % 60:04.1f} {i} hình {v:.1f}s x{k:.2f} lời {d:.1f}s -> {out:.1f}s")
    t += out
open(f"{tmp}/l.txt", "w").writelines(f"file '{r[5]}'\n" for r in res)
subprocess.run([FF, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{tmp}/l.txt", "-c", "copy", "-movflags", "+faststart", OUT], check=True)
print(f"TỔNG {int(t // 60)}:{t % 60:04.1f}")
