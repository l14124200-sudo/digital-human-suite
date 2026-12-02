#!/usr/bin/env python3
"""Deterministic assembler: cut clips to exact time windows from a plan,
concat in plan order, mux narration, burn subtitles. Use when clip order
must match narration steps exactly (MPT does not preserve material order).
Plan JSON: {"audio": path, "srt": path, "out": path,
  "segments": [{"clip": path, "start": 0.0, "end": 2.5, "src_off": 1.0}]}
"""
import argparse, json, os, subprocess, sys, tempfile

def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("cmd failed: " + " ".join(cmd[:4]) + " ... " + r.stderr[-400:])

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    a = ap.parse_args()
    plan = json.load(open(a.plan, encoding="utf-8"))
    tmp = tempfile.mkdtemp(prefix="assemble-")
    parts = []
    for i, seg in enumerate(plan["segments"]):
        dur = round(seg["end"] - seg["start"], 3)
        part = os.path.join(tmp, "part%02d.mp4" % i)
        run(["ffmpeg", "-v", "error", "-ss", str(seg.get("src_off", 0)), "-i", seg["clip"],
             "-t", str(dur), "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30",
             "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", part, "-y"])
        parts.append(part)
    lst = os.path.join(tmp, "list.txt")
    open(lst, "w").write("".join("file '%s'\n" % p for p in parts))
    silent = os.path.join(tmp, "silent.mp4")
    run(["ffmpeg", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", silent, "-y"])
    style = ("FontName=STHeiti Medium,FontSize=20,Bold=1,PrimaryColour=&HFFFFFF,"
             "OutlineColour=&H000000,BorderStyle=1,Outline=2,Alignment=2,MarginV=36")
    fonts = os.path.expanduser("~/workspace/video-pipeline/mpt/resource/fonts")
    vf = "subtitles=%s:fontsdir=%s:force_style='%s'" % (plan["srt"], fonts, style)
    run(["ffmpeg", "-v", "error", "-i", silent, "-i", plan["audio"], "-vf", vf,
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-shortest",
         plan["out"], "-y"])
    print("FINAL " + plan["out"])

if __name__ == "__main__":
    main()
