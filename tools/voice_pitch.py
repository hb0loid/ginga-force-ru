"""Median fundamental frequency per character folder.

Rough male/female separator used to sanity-check the cue-code -> character
mapping. Autocorrelation F0 over voiced frames only.
"""
import os, sys, struct, wave, numpy as np

def f0_of(path, fmin=70, fmax=400):
    with wave.open(path, 'rb') as w:
        sr, n = w.getframerate(), w.getnframes()
        if w.getsampwidth() != 2 or n == 0:
            return []
        x = np.frombuffer(w.readframes(n), dtype='<i2').astype(np.float64)
        if w.getnchannels() > 1:
            x = x.reshape(-1, w.getnchannels()).mean(axis=1)
    if len(x) < sr // 20:
        return []
    win, hop = int(0.04 * sr), int(0.02 * sr)
    lo, hi = int(sr / fmax), int(sr / fmin)
    thr = np.sqrt((x ** 2).mean()) * 0.6
    out = []
    for s in range(0, len(x) - win, hop):
        fr = x[s:s + win]
        if np.sqrt((fr ** 2).mean()) < thr:
            continue
        fr = fr - fr.mean()
        ac = np.correlate(fr, fr, 'full')[win - 1:]
        if ac[0] <= 0:
            continue
        seg = ac[lo:hi]
        if len(seg) == 0:
            continue
        lag = lo + int(np.argmax(seg))
        if ac[lag] / ac[0] < 0.3:      # weakly periodic -> unvoiced
            continue
        out.append(sr / lag)
    return out

root = sys.argv[1]
per_file_limit = int(sys.argv[2]) if len(sys.argv) > 2 else 40
print('%-5s %6s %8s %8s %8s' % ('CHAR', 'FILES', 'MED_F0', 'P25', 'P75'))
for d in sorted(os.listdir(root)):
    p = os.path.join(root, d)
    if not os.path.isdir(p):
        continue
    files = sorted(f for f in os.listdir(p) if f.endswith('.wav'))
    step = max(1, len(files) // per_file_limit)
    vals = []
    used = 0
    for f in files[::step]:
        v = f0_of(os.path.join(p, f))
        if v:
            vals += v
            used += 1
    if not vals:
        print('%-5s %6d %8s' % (d, used, 'n/a'))
        continue
    a = np.array(vals)
    print('%-5s %6d %8.0f %8.0f %8.0f' % (d, used, np.median(a),
                                          np.percentile(a, 25), np.percentile(a, 75)))
