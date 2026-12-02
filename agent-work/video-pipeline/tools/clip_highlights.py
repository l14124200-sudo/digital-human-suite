#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
长视频自动切片脚本：
1. 使用 auto-editor 去静音（margin 0.3s）
2. 使用 PySceneDetect ContentDetector 对去静音版切镜头
3. 按时长筛选最长的 N 段
4. ffmpeg 重编码为独立 mp4（yuv420p）
5. 输出 manifest.json
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

# 第三方库
try:
    from scenedetect import open_video, SceneManager, ContentDetector
except ImportError as e:
    sys.stderr.write(f"[错误] 无法导入 scenedetect: {e}\n")
    sys.exit(1)


def run_cmd(cmd, desc):
    """执行子进程；失败时报错退出。"""
    print(f"[执行] {desc}: {' '.join(str(c) for c in cmd)}")
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
    except FileNotFoundError as e:
        sys.stderr.write(f"[错误] 命令不存在: {cmd[0]} ({e})\n")
        sys.exit(1)
    if proc.returncode != 0:
        sys.stderr.write(
            f"[错误] {desc} 失败，返回码 {proc.returncode}\n"
            f"--- stdout ---\n{proc.stdout.decode(errors='replace')}\n"
            f"--- stderr ---\n{proc.stderr.decode(errors='replace')}\n"
        )
        sys.exit(1)
    return proc


def check_input(path: Path) -> None:
    """检查输入文件是否存在且可读。"""
    if not path.exists():
        sys.stderr.write(f"[错误] 输入文件不存在: {path}\n")
        sys.exit(1)
    if not path.is_file():
        sys.stderr.write(f"[错误] 输入路径不是文件: {path}\n")
        sys.exit(1)
    if not os.access(path, os.R_OK):
        sys.stderr.write(f"[错误] 输入文件不可读: {path}\n")
        sys.exit(1)


def strip_silence(input_path: Path, out_path: Path) -> None:
    """使用 auto-editor 去静音，margin 0.3 秒。"""
    print("[步骤 1/4] 使用 auto-editor 去静音 ...")
    cmd = [
        "auto-editor",
        str(input_path),
        "--output", str(out_path),
        "--margin", "0.3sec",
        "--no-open",
    ]
    run_cmd(cmd, "auto-editor 去静音")
    if not out_path.exists() or out_path.stat().st_size == 0:
        sys.stderr.write(f"[错误] auto-editor 未生成有效输出: {out_path}\n")
        sys.exit(1)
    print(f"[完成] 去静音版: {out_path}")


def detect_scenes(video_path: Path):
    """使用 ContentDetector 检测镜头，返回 [(start_sec, end_sec), ...]。"""
    print("[步骤 2/4] 使用 ContentDetector 切镜头 ...")
    try:
        video = open_video(str(video_path))
        manager = SceneManager()
        manager.add_detector(ContentDetector())
        manager.detect_scenes(video=video, show_progress=True)
        scene_list = manager.get_scene_list()
    except Exception as e:
        sys.stderr.write(f"[错误] 镜头检测失败: {e}\n")
        sys.exit(1)

    scenes = []
    for start, end in scene_list:
        s = start.get_seconds()
        e = end.get_seconds()
        scenes.append((s, e))
    print(f"[完成] 共检测到 {len(scenes)} 个镜头")
    return scenes


def pick_longest(scenes, min_scene: float, max_clips: int):
    """按时长筛选最长的 N 个镜头段，同时满足最小时长。"""
    print("[步骤 3/4] 筛选最长的镜头段 ...")
    filtered = [
        (s, e) for (s, e) in scenes
        if (e - s) >= min_scene
    ]
    # 按持续时间降序排序
    filtered.sort(key=lambda x: (x[1] - x[0]), reverse=True)
    picked = filtered[:max_clips]
    # 按起始时间排序，便于阅读
    picked.sort(key=lambda x: x[0])
    print(
        f"[完成] 满足最小时长 {min_scene}s 的段: {len(filtered)}，"
        f"最终选出: {len(picked)}"
    )
    return picked


def cut_clip(src: Path, out_file: Path, start: float, end: float) -> None:
    """使用 ffmpeg 重编码切出一段（yuv420p）。"""
    duration = max(0.0, end - start)
    if duration <= 0:
        sys.stderr.write(f"[错误] 无效片段时长: {duration}\n")
        sys.exit(1)
    cmd = [
        "ffmpeg",
        "-y",
        "-ss", f"{start:.3f}",
        "-i", str(src),
        "-t", f"{duration:.3f}",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "160k",
        "-movflags", "+faststart",
        str(out_file),
    ]
    run_cmd(cmd, f"ffmpeg 切片 {out_file.name}")


def main():
    parser = argparse.ArgumentParser(
        description="长视频自动切片（去静音 + 镜头检测 + 提取高光）"
    )
    parser.add_argument("--input", required=True, help="长视频路径")
    parser.add_argument("--out", required=True, help="输出目录")
    parser.add_argument("--min-scene", type=float, default=3.0,
                        help="镜头最小时长（秒），默认 3")
    parser.add_argument("--max-clips", type=int, default=5,
                        help="最多输出片段数，默认 5")
    args = parser.parse_args()

    input_path = Path(args.input).resolve()
    out_dir = Path(args.out).resolve()

    check_input(input_path)
    if args.min_scene <= 0:
        sys.stderr.write("[错误] --min-scene 必须大于 0\n")
        sys.exit(1)
    if args.max_clips <= 0:
        sys.stderr.write("[错误] --max-clips 必须大于 0\n")
        sys.exit(1)

    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"[信息] 输入: {input_path}")
    print(f"[信息] 输出目录: {out_dir}")

    # 使用临时目录存放中间件，避免污染输出目录
    with tempfile.TemporaryDirectory(prefix="clip_hl_") as tmpdir:
        tmpdir = Path(tmpdir)
        stripped = tmpdir / "stripped.mp4"

        # 1. 去静音
        strip_silence(input_path, stripped)

        # 2. 切镜头
        scenes = detect_scenes(stripped)
        if not scenes:
            sys.stderr.write("[错误] 未检测到任何镜头\n")
            sys.exit(1)

        # 3. 挑选
        picked = pick_longest(scenes, args.min_scene, args.max_clips)
        if not picked:
            sys.stderr.write(
                f"[错误] 没有满足最小时长 {args.min_scene}s 的镜头\n"
            )
            sys.exit(1)

        # 注意：切镜头是在"去静音版"上进行的，
        # 所以时间戳是去静音版的时间轴。
        # 因此切片也从去静音版切，保证时间一致。
        print("[步骤 4/4] 使用 ffmpeg 切片 ...")
        manifest = []
        for i, (start, end) in enumerate(picked, 1):
            duration = end - start
            out_file = out_dir / f"clip_{i:02d}_{start:.2f}-{end:.2f}.mp4"
            if out_file.exists():
                out_file.unlink()
            cut_clip(stripped, out_file, start, end)
            if not out_file.exists() or out_file.stat().st_size == 0:
                sys.stderr.write(f"[错误] 切片失败: {out_file}\n")
                sys.exit(1)
            manifest.append({
                "index": i,
                "file": out_file.name,
                "source": "stripped",
                "start": round(start, 3),
                "end": round(end, 3),
                "duration": round(duration, 3),
            })
            print(f"[进度] {i}/{len(picked)} -> {out_file.name} "
                  f"({duration:.2f}s)")

    # 5. 写 manifest
    manifest_path = out_dir / "manifest.json"
    try:
        with manifest_path.open("w", encoding="utf-8") as f:
            json.dump(
                {
                    "input": str(input_path),
                    "out_dir": str(out_dir),
                    "min_scene": args.min_scene,
                    "max_clips": args.max_clips,
                    "count": len(manifest),
                    "clips": manifest,
                },
                f,
                ensure_ascii=False,
                indent=2,
            )
    except OSError as e:
        sys.stderr.write(f"[错误] 写 manifest 失败: {e}\n")
        sys.exit(1)

    print(f"[完成] 已生成 {len(manifest)} 个片段，清单: {manifest_path}")


if __name__ == "__main__":
    main()
