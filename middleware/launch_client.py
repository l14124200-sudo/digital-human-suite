#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
按客户启动桥接（自研中间层 MVP · 步骤 11）

按客户 ID 找到 clients/<客户ID>/config.json，把环境变量 VIDU_CONF 指向它，
再在小雅桥接代码目录里拉起桥接服务（src/config.py 正是读 VIDU_CONF 选配置文件，
见小雅源码 config.py 第 17–19 行）。

选型说明：本脚本用 Python 写，不用 .bat / PowerShell——理由见 README.md「启动脚本选型」。

用法：
    python launch_client.py demo-a
    python launch_client.py demo-a --bridge-dir D:\\xiaoya-digital-human
    python launch_client.py demo-a --dry-run        # 只打印将要执行的命令，不真启动
    python launch_client.py demo-a --check          # 只做启动前检查（配置/密钥文件/占位符）

桥接目录定位顺序：--bridge-dir 参数 > 环境变量 XIAOYA_BRIDGE_DIR > 与 middleware 同级的
xiaoya-digital-human / xiaoya-source 目录（找到哪个用哪个）。
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CLIENTS_DIR = BASE_DIR / "clients"

PLACEHOLDER_MARKERS = ("<在这里填", "YOUR_", "PLACEHOLDER", "占位")


def client_dir(client_id: str) -> Path:
    return CLIENTS_DIR / client_id


def find_bridge_dir(explicit: str | None) -> Path | None:
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    env_dir = os.environ.get("XIAOYA_BRIDGE_DIR")
    if env_dir:
        candidates.append(Path(env_dir))
    workspace = BASE_DIR.parent
    candidates += [workspace / "xiaoya-digital-human", workspace / "xiaoya-source"]
    for c in candidates:
        if (c / "src" / "bridge.py").exists():
            return c
    return None


def check_client(client_id: str) -> list[str]:
    """启动前检查，返回问题清单（空 = 通过）。只检查、不修改任何文件。"""
    problems: list[str] = []
    cdir = client_dir(client_id)
    if not cdir.is_dir():
        return [f"客户目录不存在: {cdir}"]
    cfg_path = cdir / "config.json"
    if not cfg_path.exists():
        problems.append(f"缺少 config.json: {cfg_path}")
        return problems
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        problems.append(f"config.json 不是合法 JSON: {e}")
        return problems

    vidu = cfg.get("vidu") or {}
    for field in ("api_key", "avatar_id"):
        value = str(vidu.get(field) or "")
        if not value:
            problems.append(f"config.json 的 vidu.{field} 为空")
        elif any(m in value for m in PLACEHOLDER_MARKERS):
            problems.append(f"config.json 的 vidu.{field} 还是占位符，未填真实值（演示预置阶段正常，正式开播前必须替换）")

    llm = cfg.get("llm") or {}
    key_file = str(llm.get("key_file") or "key.txt")
    key_path = Path(key_file)
    if not key_path.is_absolute():
        key_path = cdir / key_path
    if not key_path.exists():
        problems.append(f"DeepSeek 密钥文件不存在: {key_path}（把 key.txt.example 复制为 key.txt 并填入该客户自己的 Key；只存本机，禁入仓库）")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="按客户 ID 切换 VIDU_CONF 并拉起小雅桥接")
    parser.add_argument("client", help="客户 ID，如 demo-a")
    parser.add_argument("--bridge-dir", default=None, help="小雅桥接代码目录（含 src/bridge.py）")
    parser.add_argument("--dry-run", action="store_true", help="只打印命令，不真启动")
    parser.add_argument("--check", action="store_true", help="只做启动前检查，不启动")
    args = parser.parse_args(argv)

    problems = check_client(args.client)
    hard = [p for p in problems if "占位符" not in p]
    for p in problems:
        mark = "⚠️ " if "占位符" in p else "❌ "
        print(mark + p)
    if args.check:
        return 1 if hard else 0
    if hard:
        print("存在硬问题，先修复再启动。", file=sys.stderr)
        return 1

    bridge_dir = find_bridge_dir(args.bridge_dir)
    if bridge_dir is None:
        print("❌ 找不到桥接代码目录：请用 --bridge-dir 指定含 src/bridge.py 的目录，或设置环境变量 XIAOYA_BRIDGE_DIR。", file=sys.stderr)
        return 1

    cfg_abs = (client_dir(args.client) / "config.json").resolve()
    env = dict(os.environ)
    env["VIDU_CONF"] = str(cfg_abs)
    cmd = [sys.executable, "-m", "uvicorn", "src.bridge:app", "--host", "127.0.0.1", "--port", "8795"]
    print(f"客户: {args.client}")
    print(f"VIDU_CONF={cfg_abs}")
    print(f"工作目录: {bridge_dir}")
    print(f"命令: {' '.join(cmd)}")
    if args.dry_run:
        print("（--dry-run，未真正启动）")
        return 0
    print("正在启动桥接……舞台页 http://127.0.0.1:8795/stage （Ctrl+C 停止）")
    try:
        return subprocess.call(cmd, cwd=str(bridge_dir), env=env)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
