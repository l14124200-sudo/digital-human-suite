# VoxCPM2 voice-design test: generate 3 candidate female voices x 2 lines.
# Run with the venv python created by run.bat. All output goes to ./samples/
import os, sys, time

BASE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE, "pretrained_models", "VoxCPM2")
OUT = os.path.join(BASE, "samples")
os.makedirs(OUT, exist_ok=True)

print("[stage] python:", sys.version.split()[0])

# 1) download model from ModelScope (fast inside China)
if not os.path.isdir(MODEL_DIR) or not os.listdir(MODEL_DIR):
    print("[stage] downloading model from ModelScope (about 4-5 GB, be patient)...")
    from modelscope import snapshot_download
    snapshot_download("OpenBMB/VoxCPM2", local_dir=MODEL_DIR)
print("[stage] model dir ready:", MODEL_DIR)

# 2) load model
import torch
print("[stage] torch:", torch.__version__, "| cuda:", torch.cuda.is_available(),
      "| gpu:", torch.cuda.get_device_name(0) if torch.cuda.is_available() else "NONE")
from voxcpm import VoxCPM
import soundfile as sf

t0 = time.time()
model = VoxCPM.from_pretrained(MODEL_DIR, load_denoiser=False)
print("[stage] model loaded in %.1fs, sample_rate=%s" % (time.time() - t0, model.tts_model.sample_rate))

# 3) three designed voices, two lines each. Same description + same seed = same voice.
DESIGNS = {
    "A_sweet":  ("（年轻女性，声音清亮甜美，语气带一点笑意，语速自然）", 42),
    "B_warm":   ("（年轻女性，声音温柔亲和，像邻家姐姐，语气轻快）", 7),
    "C_bright": ("（年轻女性，声音明亮自信，略带活力，吐字清晰）", 123),
}
LINES = {
    "line1": "奶茶很好喝。",
    "line2": "这是新出的奶茶，超级好喝，希望大家来品尝！",
}

for name, (desc, seed) in DESIGNS.items():
    for lname, line in LINES.items():
        text = desc + line
        wav = model.generate(text=text, cfg_value=2.0, inference_timesteps=10, seed=seed)
        path = os.path.join(OUT, "%s_%s.wav" % (name, lname))
        sf.write(path, wav, model.tts_model.sample_rate)
        print("[done]", path)

print("ALL DONE - send the whole samples folder back to Muse.")
