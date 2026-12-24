# MXFP4 f16 reference (llama-perplexity --kl-divergence-base file) against ncx `golden` output on the same ids, over the reference's top-64 tokens.
import json, sys, numpy as np
mode, base, out = sys.argv[1:4]
f = open(base, "rb"); assert f.read(8) == b"_logits_"
n_ctx, n_vocab, n_chunk = np.fromfile(f, np.int32, 3)
toks = np.fromfile(f, np.int32, n_ctx * n_chunk).reshape(n_chunk, n_ctx)
nv = 2 * ((n_vocab + 1) // 2) + 4; first = n_ctx // 2; npos = n_ctx - 1 - first
data = np.memmap(base, np.uint16, "r", offset=f.tell(), shape=(n_chunk, npos, nv))
def ref(c, i):
    r = np.array(data[c, i]); s, m = np.frombuffer(r[:4].tobytes(), np.float32); return r[4:4 + n_vocab].astype(np.float32) * s + m
if mode == "prep":
    P = []
    for c in range(n_chunk):
        ids = toks[c].copy(); ids[0] = 1; t = np.zeros((n_ctx, 64), np.int32)
        for i in range(npos):
            lp = ref(c, i); k = np.argpartition(-lp, 64)[:64]; t[first + i] = k[np.argsort(-lp[k])]
        with open(f"{out}/c{c}.tids.bin", "wb") as g: np.int32(n_ctx).tofile(g); ids.tofile(g); t.tofile(g)
        P.append(dict(id=f"c{c}", ids=ids.tolist()))
    json.dump(P, open(f"{out}/prompts.json", "w")); print("reference", n_ctx, n_vocab, n_chunk, "scored", n_chunk * npos)
else:
    kl, top, nr, nq = [], [], [], []
    for c in range(n_chunk):
        try: raw = np.fromfile(f"{sys.argv[4]}/c{c}.bin", np.int32)
        except FileNotFoundError: continue
        r = raw[1:].reshape(raw[0], 193); T = np.fromfile(f"{out}/c{c}.tids.bin", np.int32)[1 + n_ctx:].reshape(n_ctx, 64)
        for i in range(npos):
            lp = ref(c, i); p = first + i; lse = r[p, :1].view(np.float32)[0]; q = r[p, 129:].view(np.float32) - lse; lr = lp[T[p]]; pr = np.exp(lr)
            kl.append(float((pr * (lr - q)).sum())); top.append(r[p, 1] == T[p, 0]); nx = toks[c][p + 1]; nr.append(-lp[nx])
            h = np.nonzero(r[p, 1:65] == nx)[0]; nq.append(-(r[p, 65 + h[0]:66 + h[0]].view(np.float32)[0] - lse) if len(h) else np.nan)
    kl, nr, nq = map(np.array, (kl, nr, nq)); ok = ~np.isnan(nq)
    print(f"{sys.argv[4].rsplit('/', 1)[-1]}: n={len(kl)} KLD(top64) {kl.mean():.6f} +- {kl.std() / len(kl) ** .5:.6f} median {np.median(kl):.6f} | same top-1 {100 * np.mean(top):.2f}% | PPL ref {np.exp(nr[ok].mean()):.4f} candidate {np.exp(nq[ok].mean()):.4f} (next token in top-64: {100 * ok.mean():.1f}%)")
