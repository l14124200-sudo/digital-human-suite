#!/usr/bin/env python3
"""Short-video producer: script -> narration -> compose -> subtitles -> final mp4.
Verified recipe (2026-12-01): MPT with --video-script + --custom-audio-file
(EdgeTTS is unreachable from this VM), whisper-aligned subtitles burned by ffmpeg.
"""
import argparse, glob, json, os, re, subprocess, sys

BASE = os.path.expanduser("~/workspace/video-pipeline")
MPT = os.path.join(BASE, "mpt")
VENV_PY = os.path.join(MPT, ".venv", "bin", "python")
TMP = os.path.join(BASE, ".tmp")
os.makedirs(TMP, exist_ok=True)
ENV = dict(os.environ, TMPDIR=TMP)

ALIGN = r'''
import re, sys
from faster_whisper import WhisperModel
narration, script_path, srt_path = sys.argv[1], sys.argv[2], sys.argv[3]
script = open(script_path, encoding="utf-8").read().strip()
sentences = [s for s in re.split(r"(?<=[。？！])", script) if s.strip()]
model = WhisperModel("base", device="cpu", compute_type="int8")
segments, info = model.transcribe(narration, language="zh", word_timestamps=True)
char_times = []
for seg in segments:
    for w in (seg.words or []):
        n = max(len(w.word), 1)
        for i, ch in enumerate(w.word):
            char_times.append((w.start + (w.end - w.start) * i / n, ch))
if not char_times:
    sys.exit("no speech detected")
def fmt(t):
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return ("%02d:%02d:%06.3f" % (h, m, s)).replace(".", ",")
out, pos = [], 0
for i, sent in enumerate(sentences):
    start = char_times[min(pos, len(char_times) - 1)][0]
    pos += len(sent.replace(" ", ""))
    end = char_times[min(pos, len(char_times) - 1)][0] if pos < len(char_times) else char_times[-1][0] + 0.8
    out.append("%d\n%s --> %s\n%s\n" % (i + 1, fmt(start), fmt(max(end, start + 0.5)), sent.strip()))
open(srt_path, "w", encoding="utf-8").write("\n".join(out))
print("srt ok")
'''

def main():
    ap = argparse.ArgumentParser(description="Produce a finished short video from a script and materials.")
    ap.add_argument("--name", required=True, help="job/output name, ascii")
    ap.add_argument("--script-file", help="path to script text file")
    ap.add_argument("--script", help="script text (alternative to --script-file)")
    ap.add_argument("--materials", required=True, help="folder of mp4s or comma-separated mp4 paths")
    ap.add_argument("--voice", default="", help="tts voice id, empty = default")
    ap.add_argument("--speed", default="100", help="tts speed 1-200, default 100")
    ap.add_argument("--language", default="zh")
    a = ap.parse_args()

    script = a.script or open(a.script_file, encoding="utf-8").read().strip()
    if os.path.isdir(a.materials):
        mats = sorted(glob.glob(os.path.join(a.materials, "*.mp4")))
    else:
        mats = [p.strip() for p in a.materials.split(",") if p.strip()]
    mats = [os.path.abspath(p) for p in mats]
    if not mats:
        sys.exit("no materials found")

    work = os.path.join(BASE, "jobs", a.name)
    os.makedirs(work, exist_ok=True)
    script_path = os.path.join(work, "script.txt")
    open(script_path, "w", encoding="utf-8").write(script)

    narration = os.path.join(work, "narration.mp3")
    cmd = ["/opt/hatch/bin/tts", "speak", "--output", narration, "--language", a.language, "--text-stdin"]
    if a.voice:
        cmd += ["--voice", a.voice]
    cmd += ["--speed", str(a.speed)]
    r = subprocess.run(cmd, input=script.encode(), env=ENV, capture_output=True)
    if r.returncode != 0:
        sys.exit("tts failed: " + r.stderr.decode(errors="ignore")[-300:])
    print("narration ok", flush=True)

    r = subprocess.run([VENV_PY, "cli.py", "--video-script", script,
                        "--custom-audio-file", narration, "--video-source", "local",
                        "--video-materials", ",".join(mats), "--video-aspect", "9:16"],
                       cwd=MPT, env=ENV, capture_output=True, text=True)
    m = re.search(r'\{"task_id".*\}', r.stdout, re.S)
    if not m:
        sys.exit("compose failed: " + (r.stdout[-400:] + r.stderr[-400:]))
    composed = json.loads(m.group(0))["result"]["videos"][0]
    print("composed ok", flush=True)

    align_path = os.path.join(work, "align.py")
    open(align_path, "w", encoding="utf-8").write(ALIGN)
    srt = os.path.join(work, "subs.srt")
    r = subprocess.run([VENV_PY, align_path, narration, script_path, srt], env=ENV, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("align failed: " + r.stderr[-400:])
    print("subtitles ok", flush=True)

    outdir = os.path.join(BASE, "output")
    os.makedirs(outdir, exist_ok=True)
    final = os.path.join(outdir, a.name + ".mp4")
    style = ("FontName=STHeiti Medium,FontSize=20,Bold=1,PrimaryColour=&HFFFFFF,"
             "OutlineColour=&H000000,BorderStyle=1,Outline=2,Alignment=2,MarginV=36")
    vf = "subtitles=%s:fontsdir=%s:force_style='%s'" % (srt, os.path.join(MPT, "resource", "fonts"), style)
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", composed, "-vf", vf,
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                        "-c:a", "copy", final, "-y"], env=ENV, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("burn failed: " + r.stderr[-400:])
    print("FINAL " + final)

if __name__ == "__main__":
    main()
