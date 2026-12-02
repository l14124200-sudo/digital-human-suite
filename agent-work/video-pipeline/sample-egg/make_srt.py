import re, sys
from faster_whisper import WhisperModel

SCRIPT = open('sample-egg/script.txt', encoding='utf-8').read().strip()
sentences = [s for s in re.split(r'(?<=[。？！])', SCRIPT) if s.strip()]
model = WhisperModel('base', device='cpu', compute_type='int8')
segments, info = model.transcribe('sample-egg/narration.mp3', language='zh', word_timestamps=True)
words = []
for seg in segments:
    for w in (seg.words or []):
        words.append((w.start, w.end, w.word))
if not words:
    sys.exit('no words')
full = ''.join(w[2] for w in words)
# char-level timeline
char_times = []
for st, en, wd in words:
    n = len(wd)
    for i, ch in enumerate(wd):
        char_times.append((st + (en - st) * i / max(n, 1), ch))
def fmt(t):
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f'{h:02d}:{m:02d}:{s:06.3f}'.replace('.', ',')
out = []
pos = 0
for i, sent in enumerate(sentences):
    L = len(sent.replace(' ', ''))
    start = char_times[min(pos, len(char_times) - 1)][0]
    pos += L
    end = char_times[min(pos, len(char_times) - 1)][0] if pos < len(char_times) else char_times[-1][0] + 0.8
    out.append(f'{i+1}\n{fmt(start)} --> {fmt(max(end, start + 0.5))}\n{sent.strip()}\n')
open('sample-egg/subs.srt', 'w', encoding='utf-8').write('\n'.join(out))
print('srt ok, words:', len(words), 'chars:', len(char_times), 'script chars:', len(SCRIPT))
