#!/usr/bin/env python3
"""Rakit Shorts 9:16 via ffmpeg (generik, dari config JSON).

Port dari ~/workspace/shorts-ep3-bawang/build_shorts_generic.py, dibuat
repo-relative agar bisa jalan di GitHub Actions (ubuntu-latest) maupun lokal.

 1. Batas adegan = tengah jeda napas VO (dari .words.json Whisper + scene_lens).
 2. Post-process .ass kalimat: MarginV Word/CTA -> 380.
 3. Gambar webp -> jpg 1080x1920 (cover crop, tanpa stretch).
 4. Data chip PNG (PIL) + thumbnail PNG dari gambar hook + judul.
 5. ffmpeg: 5 segmen gambar (zoompan Ken Burns) + xfade 0.5 dtk + chip overlay
    + kartu BABAK/ACT (drawtext) + caption per kalimat (.ass) + audio VO
    + BGM 0.1 + whoosh di 4 batas adegan.

Penggunaan: python3 build_shorts.py --config test/<job>/build-config.json
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

FPS = 30
FADE = 0.5
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd[:6]), "..." if len(cmd) > 6 else "")
    r = subprocess.run(cmd, **kw)
    if r.returncode != 0:
        sys.exit(f"GAGAL: {cmd[0]} (kode {r.returncode})")


def ffprobe_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    ROOT = Path(args.config).resolve().parent
    OUT = ROOT / cfg["out_dir"]
    OUT.mkdir(parents=True, exist_ok=True)

    words = json.loads(Path(ROOT / cfg["words"]).read_text(encoding="utf-8"))
    # Batas adegan dari scene_lens (jumlah kata per adegan).
    bounds = []
    idx = 0
    for n in cfg["scene_lens"][:-1]:
        idx += n
        bounds.append(round((words[idx - 1]["end"] + words[idx]["start"]) / 2, 2))
    total = ffprobe_duration(ROOT / cfg["audio"])
    print(f"durasi VO: {total:.2f} dtk | batas adegan: {bounds}")
    starts = [0.0] + bounds
    ends = bounds + [round(total, 2)]
    segs = []
    for seg, s, e in zip(cfg["segments"], starts, ends):
        segs.append({**seg, "start": s, "end": e})
    for s in segs:
        print(f"  {s['id']}: {s['start']:.2f}-{s['end']:.2f} ({s['end']-s['start']:.2f} dtk) {s['img']}")

    # 1. post-process .ass (hanya MarginV Word/CTA -> 380)
    src = ROOT / cfg["ass"]
    dst = ROOT / cfg["ass_final"]
    lines = src.read_text(encoding="utf-8").splitlines()
    out = []
    for ln in lines:
        if ln.startswith("Style: Word,") or ln.startswith("Style: CTA,"):
            parts = ln.split(",")
            parts[21] = "380"
            ln = ",".join(parts)
        out.append(ln)
    dst.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("ass final:", dst)

    # 2. gambar webp -> jpg 1080x1920
    for seg in segs:
        src_img = ROOT / cfg["img_dir"] / seg["img"]
        dst_img = OUT / f"img-{seg['id']}.jpg"
        if dst_img.exists():
            continue
        run(["ffmpeg", "-y", "-v", "error", "-i", str(src_img),
             "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
             "-q:v", "2", str(dst_img)])
        print("img:", dst_img)

    # 3. chip + thumbnail (PIL)
    from PIL import Image, ImageDraw, ImageFont
    chip_path = None
    if cfg.get("chip"):
        chip_path = OUT / cfg.get("chip_file", "chip.png")
        if not chip_path.exists():
            f_big = ImageFont.truetype(FONT, 54)
            f_small = ImageFont.truetype(FONT, 34)
            im = Image.new("RGBA", (940, 170), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.rounded_rectangle([4, 4, 936, 166], radius=28, fill=(5, 10, 25, 205),
                                outline=(250, 204, 21, 255), width=5)
            d.text((470, 48), cfg["chip"]["line1"], font=f_big,
                   fill=(250, 204, 21, 255), anchor="ma")
            d.text((470, 112), cfg["chip"]["line2"], font=f_small,
                   fill=(248, 250, 252, 255), anchor="ma")
            im.save(chip_path)
            print("chip:", chip_path)
    thumb = ROOT / cfg["thumb"]
    if not thumb.exists():
        im = Image.open(OUT / "img-hook.jpg").convert("RGB")
        d = ImageDraw.Draw(im)
        f_title = ImageFont.truetype(FONT, 118)
        for j, line in enumerate(cfg["thumb_lines"]):
            y = 110 + j * 150
            d.text((540, y), line, font=f_title, fill=(255, 255, 255, 255),
                   anchor="ma", stroke_width=8, stroke_fill=(0, 0, 0, 255))
        im.save(thumb)
        print("thumb:", thumb)

    # 4. ffmpeg
    durs = []
    for i, seg in enumerate(segs):
        d = seg["end"] - seg["start"]
        if i < len(segs) - 1:
            d += FADE
        durs.append(d)
    offsets = [segs[i + 1]["start"] for i in range(len(segs) - 1)]

    inputs = []
    for seg in segs:
        inputs += ["-i", str(OUT / f"img-{seg['id']}.jpg")]
    inputs += ["-i", str(ROOT / cfg["audio"])]
    inputs += ["-stream_loop", "-1", "-i", str(ROOT / cfg["bgm"])]
    inputs += ["-i", str(ROOT / cfg["whoosh"])]
    n_img = len(segs)
    idx_vo, idx_bgm, idx_whoosh = n_img, n_img + 1, n_img + 2
    idx_chip = n_img + 3
    if chip_path:
        inputs += ["-i", str(chip_path)]

    fc = []
    for i, (seg, dur) in enumerate(zip(segs, durs)):
        frames = round(dur * FPS)
        fc.append(f"[{i}:v]zoompan=z='min(1+0.08*on/{frames},1.08)':d={frames}:"
                  f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={FPS},"
                  f"format=yuv420p[z{i}]")
    prev = "z0"
    for k, off in enumerate(offsets):
        nxt = f"x{k}"
        fc.append(f"[{prev}][z{k+1}]xfade=transition=fade:duration={FADE}:offset={off}[{nxt}]")
        prev = nxt
    if chip_path:
        cs = cfg["chip"]["scene"]  # indeks adegan (0=hook)
        fc.append(f"[{prev}][{idx_chip}:v]overlay=(W-w)/2:150:enable='between(t,{segs[cs]['start']},{segs[cs]['end']})'[chip]")
        prev = "chip"
    for k, card in enumerate(cfg["cards"]):
        cs = card["scene"]
        t0, t1 = segs[cs]["start"], segs[cs]["start"] + 1.6
        fc.append(f"[{prev}]drawtext=fontfile={FONT}:text='{card['text']}':fontsize=64:"
                  f"fontcolor=#FACC15:borderw=4:bordercolor=black:box=1:boxcolor=black@0.55:"
                  f"boxborderw=20:x=(w-text_w)/2:y=h*0.10:enable='between(t,{t0},{t1})'[card{k}]")
        prev = f"card{k}"
    fc.append(f"[{prev}]subtitles={ROOT}/{cfg['ass_final']}:fontsdir=/usr/share/fonts[vout]")

    a = []
    a.append(f"[{idx_vo}:a]anull[vo]")
    a.append(f"[{idx_bgm}:a]volume=0.1[bgm]")
    for k, off in enumerate(offsets):
        ms = int(off * 1000)
        a.append(f"[{idx_whoosh}:a]adelay={ms}:all=1,volume=0.3[w{k}]")
    mix_inputs = "[vo][bgm]" + "".join(f"[w{k}]" for k in range(len(offsets)))
    n_mix = 2 + len(offsets)
    a.append(f"{mix_inputs}amix=inputs={n_mix}:normalize=0,alimiter=limit=0.89[aout]")
    fc.extend(a)

    cmd = (["ffmpeg", "-y"] + inputs +
           ["-filter_complex", ";".join(fc),
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            "-t", str(round(total, 2)), str(ROOT / cfg["video"])])
    print("menjalankan ffmpeg...")
    run(cmd)
    print("SELESAI:", ROOT / cfg["video"])


if __name__ == "__main__":
    main()
