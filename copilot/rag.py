"""Hybrid retrieval: BM25-style keywords + pluggable vectors."""
import math, re, zlib
import numpy as np

STOP = set("a an the is are was do does did my me i this that it of to in on for and or with what when which how much many can will".split())
SYN = {"covered":"cover","coverage":"cover","covers":"cover","damaged":"damage","payment":"pay"}

def terms(s):
    return [SYN.get(w, w[:-1] if len(w) > 3 and w.endswith("s") else w)
            for w in re.findall(r"[a-z0-9\-]+", s.lower()) if w not in STOP]

class HashEmbedder:
    """Offline character-trigram vectors. Fuzzy lexical, NOT semantic."""
    def __call__(self, texts):
        m = np.zeros((len(texts), 2048))
        for i, t in enumerate(texts):
            for w in terms(t):
                for j in range(max(1, len(w)-2)):
                    m[i, zlib.crc32(w[j:j+3].encode()) % 2048] += 1
        return m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9)

class Index:
    def __init__(self, chunks, embedder=None):
        self.chunks, self.embed = chunks, embedder or HashEmbedder()
        self.tok = [terms(f"{c['text']} {c.get('provider') or ''}") for c in chunks]
        self.vec = self.embed([c["text"] for c in chunks]) if chunks else None

    def search(self, q, k=4, min_cover=0.5):
        qt = set(terms(q))
        if not self.chunks or not qt: return []
        n = len(self.chunks); avg = sum(map(len, self.tok)) / n or 1
        def bm25(tok):
            s = 0
            for t in qt:
                df = sum(t in d for d in self.tok); f = tok.count(t)
                s += math.log(1+(n-df+.5)/(df+.5)) * f*2.2/(f+1.2*(.25+.75*len(tok)/avg))
            return s
        kw = [bm25(t) for t in self.tok]
        vs = self.vec @ self.embed([q])[0]
        ranks = [list(np.argsort(-np.array(x))) for x in (kw, vs)]
        order = sorted(range(n), key=lambda i: -sum(1/(60+r.index(i)) for r in ranks))
        # evidence gate: enough of the question must appear in the passage
        return [self.chunks[i] for i in order if len(qt & set(self.tok[i]))/len(qt) >= min_cover][:k]
