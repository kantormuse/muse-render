#!/usr/bin/env python3
"""Siapkan uji render 5 menit dari bahan Shorts 13.

VO 60,5 dtk di-loop 5x (total 302,5 dtk), words.json dan .ass diulang 5x
dengan offset waktu, scene_lens dikali 5. Pipeline ffmpeg sama persis
dengan build Shorts — hanya durasinya 5x.
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "test" / "shorts13"
DST = ROOT / "test" / "long5min"
LOOPS = 5


def ass_time_to_s(t):
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def s_to_ass_time(x):
    h = int(x // 3600)
    m = int((x % 3600) // 60)
    s = x % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def main():
    if DST.exists():
        shutil.rmtree(DST)
    (DST / "images").mkdir(parents=True)
    (DST / "audio").mkdir(parents=True)
    (DST / "out").mkdir(parents=True)

    for f in (SRC / "images").glob("*.webp"):
        shutil.copy(f, DST / "images" / f.name)
    for name in ("bgm-loop.wav", "whoosh.wav"):
        shutil.copy(SRC / "audio" / name, DST / "audio" / name)

    # VO loop 5x
    src_vo = SRC / "audio" / "vo-charon-60s.wav"
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(src_vo)], capture_output=True, text=True, check=True)
    one = float(out.stdout.strip())
    total = round(one * LOOPS, 2)
    print(f"VO 1x: {one:.2f} dtk -> loop {LOOPS}x = {total:.2f} dtk")
    r = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-stream_loop", str(LOOPS - 1),
         "-i", str(src_vo), "-t", str(total), str(DST / "audio" / "vo-loop.wav")])
    if r.returncode != 0:
        sys.exit("GAGAL loop VO")

    # words.json x5
    words = json.loads((SRC / "kucing-words-charon.words.json").read_text(encoding="utf-8"))
    long_words = []
    for k in range(LOOPS):
        off = one * k
        for w in words:
            long_words.append({**w, "start": round(w["start"] + off, 3),
                               "end": round(w["end"] + off, 3)})
    (DST / "kucing-words-charon-long.words.json").write_text(
        json.dumps(long_words, ensure_ascii=False), encoding="utf-8")
    print(f"words: {len(words)} -> {len(long_words)}")

    # .ass x5 (hanya baris Dialogue yang di-offset)
    lines = (SRC / "kucing-words-charon.ass").read_text(encoding="utf-8").splitlines()
    head, dialogues = [], []
    for ln in lines:
        (dialogues if ln.startswith("Dialogue:") else head).append(ln)
    out_lines = list(head)
    for k in range(LOOPS):
        off = one * k
        for ln in dialogues:
            parts = ln.split(",", 9)
            # Dialogue: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
            parts[1] = s_to_ass_time(ass_time_to_s(parts[1]) + off)
            parts[2] = s_to_ass_time(ass_time_to_s(parts[2]) + off)
            out_lines.append(",".join(parts))
    (DST / "kucing-words-charon-long.ass").write_text(
        "\n".join(out_lines) + "\n", encoding="utf-8")
    print(f"ass dialogue: {len(dialogues)} -> {len(dialogues) * LOOPS}")

    # config x5
    cfg = json.loads((SRC / "build-config.json").read_text(encoding="utf-8"))
    cfg["scene_lens"] = [n * LOOPS for n in cfg["scene_lens"]]
    cfg["audio"] = "audio/vo-loop.wav"
    cfg["words"] = "kucing-words-charon-long.words.json"
    cfg["ass"] = "kucing-words-charon-long.ass"
    cfg["ass_final"] = "out/kucing-words-charon-long-final.ass"
    cfg["video"] = "out/video-long5min.mp4"
    (DST / "build-config.json").write_text(
        json.dumps(cfg, indent=1, ensure_ascii=False), encoding="utf-8")
    print("SELESAI prep long5min:", DST, f"total {total:.2f} dtk")


if __name__ == "__main__":
    main()
