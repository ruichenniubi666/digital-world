# -*- coding: utf-8 -*-
"""把一段口播 wav 对齐成句级 timings（silencedetect 切语音段 + DP 按字数比例把段分给各句）

用法:
  python align_timings.py --wav clip.wav --lines lines.json --out-dir work/voice [--tail 0.6] [--noise -35dB] [--min-sil 0.18]

lines.json 两种写法都行:
  ["第一句口播", "第二句口播", ...]
  [{"display": "字幕显示文本", "spoken": "口播文本（算字数用，可省略=用 display）"}, ...]

输出:
  <out-dir>/voice.wav     48k 立体声 + 尾部补 tail 秒静音（给成片淡出留空）
  <out-dir>/timings.json  {"total": 29.6, "lines": [{"start": 0.1, "end": 3.2, "display": "..."}]}
"""
import argparse
import json
import os
import re
import subprocess


def nchar(t):
    return len(re.sub(r"[^\u4e00-\u9fff]", "", t))


def probe_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nk=1:nw=1", path],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    return float(r.stdout.strip())


def segs_of(wav, noise="-35dB", min_sil=0.18):
    total = probe_duration(wav)
    err = subprocess.run(["ffmpeg", "-hide_banner", "-i", wav, "-af", f"silencedetect=noise={noise}:d={min_sil}", "-f", "null", "-"],
                         capture_output=True, text=True, encoding="utf-8", errors="ignore").stderr
    gaps, ss = [], None
    for l in err.splitlines():
        m = re.search(r"silence_start: ([\d.]+)", l)
        if m:
            ss = float(m.group(1)); continue
        m = re.search(r"silence_end: ([\d.]+) \| silence_duration: ([\d.]+)", l)
        if m and ss is not None:
            gaps.append((ss, float(m.group(1)))); ss = None
    segs, cur = [], 0.0
    for a, b in gaps:
        if a - cur > 0.05:
            segs.append((cur, a))
        cur = b
    if total - cur > 0.05:
        segs.append((cur, total))
    return total, segs


def align(segs, chars):
    """DP: 把 segs 顺序分成 len(chars) 组，每组 >=1 段，使 时长/字数 与整体均值最接近"""
    n, L = len(segs), len(chars)
    dur = sum(b - a for a, b in segs); rate0 = dur / max(1, sum(chars))
    INF = 1e18
    dp = [[INF] * (n + 1) for _ in range(L + 1)]
    bk = [[-1] * (n + 1) for _ in range(L + 1)]
    dp[0][0] = 0.0
    for i in range(1, L + 1):
        for j in range(i, n - (L - i) + 1):
            for k in range(i - 1, j + 1):
                if dp[i - 1][k] >= INF:
                    continue
                d = sum(b - a for a, b in segs[k:j])
                r = d / max(1, chars[i - 1])
                c = dp[i - 1][k] + (r / rate0 - 1) ** 2 * max(1, chars[i - 1])
                if c < dp[i][j]:
                    dp[i][j] = c; bk[i][j] = k
    out = [None] * L; j = n
    for i in range(L, 0, -1):
        k = bk[i][j]; out[i - 1] = (k, j); j = k
    return out, rate0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav", required=True)
    ap.add_argument("--lines", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--tail", type=float, default=0.6)
    ap.add_argument("--noise", default="-35dB")
    ap.add_argument("--min-sil", type=float, default=0.18)
    args = ap.parse_args()

    raw = json.load(open(args.lines, encoding="utf-8"))
    items = []
    for x in raw:
        if isinstance(x, str):
            items.append(dict(display=x, spoken=x))
        else:
            items.append(dict(display=x.get("display", x.get("spoken", "")), spoken=x.get("spoken") or x.get("display", "")))
    chars = [nchar(it["spoken"]) for it in items]
    os.makedirs(args.out_dir, exist_ok=True)
    voice = os.path.join(args.out_dir, "voice.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", args.wav, "-af", f"aresample=48000,apad=pad_dur={args.tail}",
                    "-ac", "2", "-c:a", "pcm_s16le", voice], check=True)
    total, segs = segs_of(args.wav, args.noise, args.min_sil)
    if len(segs) < len(items):
        # 语音段比句子少（背景音/停顿太少/口播没读全）：按字数比例把总时长切成虚拟段，保证每句都有时间戳
        print(f"[warn] 语音段 {len(segs)} < 句数 {len(items)}（口播可能没读全/停顿太少）→ 按字数比例切总时长兜底")
        tot = sum(max(1, c) for c in chars); acc = 0.0
        segs = []
        for c in chars:
            a = total * acc / tot; acc += max(1, c)
            segs.append((a, total * acc / tot))
    groups, rate0 = align(segs, chars)
    lines = []
    print(f"== {os.path.basename(args.wav)}: dur={total:.2f}s segs={len(segs)} lines={len(items)} rate0={rate0:.3f}s/char")
    for i, (it, (k, j)) in enumerate(zip(items, groups)):
        st, en = segs[k][0], segs[j - 1][1]
        lines.append(dict(start=round(st, 3), end=round(en, 3), display=it["display"]))
        print(f"   L{i + 1} {st:6.2f}-{en:6.2f} ({en - st:4.2f}s, {chars[i]:2d}字) {it['display'][:24]}")
    out_total = round(total + args.tail, 3)
    json.dump(dict(total=out_total, lines=lines), open(os.path.join(args.out_dir, "timings.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("   total=", out_total, "->", args.out_dir)


if __name__ == "__main__":
    main()
