# -*- coding: utf-8 -*-
"""豆包网页版「视频生成」(Seedance 2.0 Mini) 自动化：提示词 -> 带对白视频 mp4 + 抽出的音轨 wav

用法:
  python doubao_gen.py --prompt-file prompt.txt --out out/clip.mp4 [--tab <tab_id>] [--timeout 480]
  python doubao_gen.py --prompt "机场出发大厅，一个三十多岁的东北大哥…" --out out/clip.mp4

依赖: 浏览器自动化 CLI（cxb browser 命令格式；用户 Chrome 已登录 https://www.doubao.com/chat/ ）、ffmpeg/ffprobe。
流程: 打开豆包聊天 -> 点「视频生成」技能 -> JS 写入提示词 -> Enter 发送 -> 等确认卡 ->
      发「开始生成」-> 等「你的视频已生成」-> 点视频卡片 -> 读 video.currentSrc 下载 -> ffmpeg 抽音轨。
注意: 豆包这类重 SPA 不要用 cxb browser screenshot（会挂住阻塞），全程只用 cxb browser js 读文字。
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request

CHAT_URL = "https://www.doubao.com/chat/"


def _cxb_cmd():
    """cxb CLI 的启动命令。优先直接用 bun + cli.js（避免 .cmd 经 cmd.exe 时的引号/特殊字符转义问题）。"""
    bun = os.environ.get("BROWSER_CLI_BUN")
    entry = os.environ.get("BROWSER_CLI_ENTRY")
    if bun and entry and os.path.exists(bun) and os.path.exists(entry):
        return [bun, entry, "browser"]
    w = shutil.which("cxb")
    if w and w.lower().endswith((".cmd", ".bat")):
        return ["cmd", "/c", w, "browser"]
    return [w or "cxb", "browser"]


CXB_CMD = _cxb_cmd()


def cxb(*args, timeout=150):
    r = subprocess.run([*CXB_CMD, *args], capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=timeout)
    return (r.stdout or "") + (r.stderr or "")


def js(tab, code, timeout=90):
    return cxb("js", "--tab", tab, code, timeout=timeout).strip()


def js_value(tab, code, timeout=90):
    """执行 JS 并取回返回值（cxb 输出里返回值是最后一行、JSON 字符串编码，这里解码）。"""
    out = js(tab, code, timeout=timeout)
    lines = [l for l in out.splitlines() if l.strip()]
    last = lines[-1].strip() if lines else ""
    try:
        v = json.loads(last)
        if isinstance(v, str):
            return v
    except Exception:
        pass
    return last


def esc_js(s):
    """把任意字符串转成 JS 单引号字面量内容（非 ASCII 用 \\uXXXX，避免 Windows 参数编码问题）。"""
    out = []
    for ch in s:
        o = ord(ch)
        if ch in "'\\":
            out.append("\\" + ch)
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            continue
        elif o > 127:
            out.append("\\u%04x" % o)
        else:
            out.append(ch)
    return "".join(out)


def body_text(tab):
    code = "return (document.body.innerText||'').replace(/\\s+/g,' ')"
    return js_value(tab, code)


def wait_text(tab, needle, timeout, poll=3.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if needle in body_text(tab):
            return True
        time.sleep(poll)
    return False


def fill_composer(tab, text):
    """往可见的 .ProseMirror 输入框写入文本（先清空）。返回回读到的前 40 字。"""
    code = (
        "const eds=[...document.querySelectorAll('.ProseMirror,[contenteditable=true]')]"
        ".filter(e=>{const r=e.getBoundingClientRect(); const cs=getComputedStyle(e);"
        "return r.width>0&&r.height>0&&cs.visibility==='visible';});"
        "if(!eds.length) return 'NO_EDITABLE'; const el=eds[eds.length-1]; el.focus();"
        "document.execCommand('selectAll',false,null); document.execCommand('delete',false,null);"
        "document.execCommand('insertText',false,'" + esc_js(text) + "');"
        "return (el.textContent||'').slice(0,40);"
    )
    return js_value(tab, code)


def has_visible_editable(tab):
    """视频生成模式下输入框是可见的 .ProseMirror（普通聊天模式是 textarea）。"""
    code = ("const eds=[...document.querySelectorAll('.ProseMirror,[contenteditable=true]')]"
            ".filter(e=>{const r=e.getBoundingClientRect(); const cs=getComputedStyle(e);"
            "return r.width>0&&r.height>0&&cs.visibility==='visible';});"
            "return eds.length>0 ? '1' : '0';")
    return js_value(tab, code).strip() == "1"


def ensure_video_skill(tab):
    """点输入区的「视频生成」技能。必须用 CLI 的 --ref 真实点击（JS 的 element.click() 切不过去）。"""
    if has_visible_editable(tab):
        return True, "already"
    out = cxb("read", "--tab", tab, "--filter", "interactive")
    ref = None
    for line in out.splitlines():
        if "视频生成" in line and "<button>" in line:
            m = re.search(r"\[(e\d+)\]", line)
            if m:
                ref = m.group(1)
                break
    if not ref:
        return False, "NO_BUTTON"
    cxb("click", "--tab", tab, "--ref", ref)
    for _ in range(10):
        time.sleep(1.0)
        if has_visible_editable(tab):
            return True, "CLICKED:" + ref
    return False, "CLICKED_BUT_NO_EDITABLE:" + ref


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--prompt")
    g.add_argument("--prompt-file")
    ap.add_argument("--out", required=True, help="输出 mp4 路径；同目录同名 .wav 为抽出的音轨")
    ap.add_argument("--tab", default=None, help="已有豆包标签页 tab_id；不给就新开一个")
    ap.add_argument("--timeout", type=int, default=480, help="等视频生成的秒数")
    ap.add_argument("--keep-tab", action="store_true")
    args = ap.parse_args()

    prompt = args.prompt if args.prompt is not None else open(args.prompt_file, encoding="utf-8").read().strip()
    assert prompt, "prompt 为空"
    out_mp4 = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out_mp4), exist_ok=True)
    out_wav = os.path.splitext(out_mp4)[0] + ".wav"

    tab = args.tab
    if not tab:
        r = cxb("open", CHAT_URL, "--in", "extension")
        m = re.search(r"tab_id=([A-Za-z0-9_-]+)", r)
        if not m:
            print(r)
            sys.exit("打不开豆包标签页（检查 Chrome extension 是否连接）")
        tab = m.group(1)
    print("[1] tab:", tab)

    # 等页面就绪
    ok = False
    for _ in range(30):
        if len(body_text(tab)) > 150:
            ok = True
            break
        time.sleep(2)
    if not ok:
        sys.exit("豆包页面没加载出来（确认 Chrome 已登录 doubao.com）")

    # 选「视频生成」技能
    r = ensure_video_skill(tab)
    print("[2] 视频生成技能:", r, flush=True)
    time.sleep(2.5)

    # 写提示词并发送（填完用 body 文本回读校验，不行重试）
    probe = prompt[:8]
    ok_fill = False
    echo = ""
    for _ in range(4):
        echo = fill_composer(tab, prompt)
        time.sleep(1.2)
        if probe in body_text(tab):
            ok_fill = True
            break
        time.sleep(1.5)
    print("[3] 填入:", echo.replace("\n", " "), "ok=", ok_fill, flush=True)
    if not ok_fill:
        sys.exit("提示词没填进输入框")
    cxb("press", "--tab", tab, "--key", "Enter")
    time.sleep(3)

    # 等确认卡
    if wait_text(tab, "开始生成视频", 90):
        print("[4] 收到参数确认卡 -> 回复「开始生成」", flush=True)
        fill_composer(tab, "开始生成")
        time.sleep(1.0)
        cxb("press", "--tab", tab, "--key", "Enter")
    else:
        print("[4] 没看到确认卡（可能直接开始生成），继续等结果", flush=True)

    # 等生成完成
    if not wait_text(tab, "你的视频已生成", args.timeout, poll=5):
        print("超时：页面文本尾部 ->", body_text(tab)[-300:])
        sys.exit("等不到「你的视频已生成」")

    # 点视频卡片让 <video> 加载
    click_code = (
        "const bs=[...document.querySelectorAll('[class*=block-video]')];"
        "if(!bs.length) return 'NO_CARD'; const b=bs[bs.length-1]; b.click();"
        "const p=b.querySelector('[class*=play-icon]'); if(p) p.click(); return 'OK';"
    )
    print("[5] 点视频卡片:", js_value(tab, click_code))

    src = ""
    for _ in range(20):
        src = js_value(tab, "const v=document.querySelector('video'); return v?(v.currentSrc||v.src||''):''")
        if src.startswith("http"):
            break
        time.sleep(1.5)
    if not src.startswith("http"):
        sys.exit("拿不到视频地址（video.currentSrc 为空）")
    print("[6] 视频地址:", src[:110], "...")

    req = urllib.request.Request(src, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/122.0 Safari/537.36",
        "Referer": "https://www.doubao.com/",
    })
    with urllib.request.urlopen(req, timeout=180) as r, open(out_mp4, "wb") as f:
        while True:
            ch = r.read(1 << 20)
            if not ch:
                break
            f.write(ch)
    print("[7] 下载:", out_mp4, os.path.getsize(out_mp4), "bytes")

    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", out_mp4, "-vn", "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", out_wav], check=True)
    print("[8] 抽出音轨:", out_wav, os.path.getsize(out_wav), "bytes")

    if not args.keep_tab and not args.tab:
        cxb("close", tab)
    print("DONE", out_mp4, out_wav)


if __name__ == "__main__":
    main()
