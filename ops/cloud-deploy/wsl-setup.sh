#!/usr/bin/env bash
# ============================================================================
#  wsl-setup.sh - One-shot OmniVoice environment setup inside WSL2 Ubuntu.
#
#  What it does (idempotent - safe to re-run; finished steps are skipped):
#    1. Install uv (Python package manager) if missing
#    2. apt install ffmpeg + git
#    3. git clone k2-fsa/OmniVoice -> ~/omnivoice-wsl (skip if already cloned)
#    4. uv venv .venv --python 3.12 (skip if .venv exists)
#    5. Install torch from the cu130 index (REQUIRED - cu129 breaks with
#       "requires GPUs with sm75"), then flashinfer, then requirements.txt
#       (same order as tools/omnivoice/README.md in the xiaoya repo)
#    6. Copy demo_flashinfer.py + start_server.sh from the Xiaoya repo on
#       the Windows side (/mnt/c/xiaoya by default) into ~/omnivoice-wsl
#    7. Point HuggingFace downloads at the China mirror (hf-mirror.com)
#
#  Usage (inside Ubuntu):
#    bash wsl-setup.sh [/mnt/c/path/to/xiaoya-repo]
#
#  If bash complains about '\r' (file was copied/edited on Windows), run once:
#    sed -i 's/\r$//' wsl-setup.sh
# ============================================================================
set -euo pipefail

trap 'echo "" >&2; echo "[FAIL] stopped at line $LINENO: $BASH_COMMAND" >&2; echo "Fix the cause shown above, then re-run this script - finished steps are skipped." >&2' ERR

step() { echo ""; echo "==> [$1] $2"; }
note() { echo "    $1"; }

XIAOYA_DIR="${1:-${XIAOYA_DIR:-/mnt/c/xiaoya}}"
OV_DIR="$HOME/omnivoice-wsl"
VENV_PY="$OV_DIR/.venv/bin/python"

export HF_ENDPOINT="https://hf-mirror.com"

# ---------------------------------------------------------------- uv
step 1 "uv package manager"
if ! command -v uv >/dev/null 2>&1; then
  if [ -x "$HOME/.local/bin/uv" ]; then
    export PATH="$HOME/.local/bin:$PATH"
  else
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
  fi
fi
# Persist the HF mirror for future shells (start_server model download uses it)
if ! grep -qs 'HF_ENDPOINT' "$HOME/.bashrc"; then
  echo 'export HF_ENDPOINT=https://hf-mirror.com' >> "$HOME/.bashrc"
fi
note "uv: $(uv --version)"

# ---------------------------------------------------------------- apt
step 2 "system packages: ffmpeg, git (sudo may ask for your Ubuntu password once)"
sudo apt-get update
sudo apt-get install -y ffmpeg git

# ---------------------------------------------------------------- clone
step 3 "OmniVoice upstream repo -> $OV_DIR"
if [ -d "$OV_DIR/.git" ]; then
  note "already cloned, skip"
elif [ -e "$OV_DIR" ]; then
  echo "[FAIL] $OV_DIR exists but is not a git clone. Move it away and re-run." >&2
  exit 1
else
  git clone https://github.com/k2-fsa/OmniVoice "$OV_DIR"
fi

# ---------------------------------------------------------------- venv
step 4 "python venv (.venv, python 3.12)"
if [ -x "$VENV_PY" ]; then
  note "venv exists, skip"
else
  (cd "$OV_DIR" && uv venv .venv --python 3.12)
fi

# ---------------------------------------------------------------- deps
step 5 "python packages: torch(cu130) + flashinfer + requirements.txt"
if "$VENV_PY" -c "import torch" >/dev/null 2>&1; then
  note "torch already installed, skip"
else
  uv pip install --python "$VENV_PY" torch --index-url https://download.pytorch.org/whl/cu130
fi
if "$VENV_PY" -c "import flashinfer" >/dev/null 2>&1; then
  note "flashinfer already installed, skip"
else
  uv pip install --python "$VENV_PY" flashinfer-python flashinfer-jit-cache
fi
# Cheap to re-run: uv no-ops when everything is already satisfied.
uv pip install --python "$VENV_PY" -r "$OV_DIR/requirements.txt"

# ---------------------------------------------------------------- service files
step 6 "xiaoya service files (demo_flashinfer.py, start_server.sh)"
SRC="$XIAOYA_DIR/tools/omnivoice"
if [ ! -f "$SRC/demo_flashinfer.py" ]; then
  echo "[FAIL] cannot find $SRC/demo_flashinfer.py - pass the xiaoya repo path as argument 1." >&2
  exit 1
fi
cp -f "$SRC/demo_flashinfer.py" "$SRC/start_server.sh" "$OV_DIR/"
chmod +x "$OV_DIR/start_server.sh"
sed -i 's/\r$//' "$OV_DIR/start_server.sh"   # guard against Windows CRLF (the 'bash\r' error)

# ---------------------------------------------------------------- gpu check
step 7 "GPU visibility inside WSL"
if command -v nvidia-smi >/dev/null 2>&1; then
  nvidia-smi --query-gpu=name,memory.total --format=csv,noheader || true
else
  note "[WARN] nvidia-smi not found inside WSL - GPU passthrough may be broken;"
  note "       check the Windows NVIDIA driver and that this distro is WSL2 (wsl -l -v)."
fi
"$VENV_PY" -c "import torch; print('    torch', torch.__version__, '| cuda available:', torch.cuda.is_available())" || true

echo ""
echo "=============================================================="
echo " wsl-setup DONE."
echo " Next: back in Windows PowerShell run start-all.ps1, or start"
echo " the voice engine manually:  bash ~/omnivoice-wsl/start_server.sh"
echo " (the first start downloads the ~10GB model via hf-mirror)"
echo "=============================================================="
