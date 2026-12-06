import json
import math
import struct
from collections import Counter
from pathlib import Path

from nlp.features import analyze

MODEL_PATH = Path(__file__).resolve().parent.parent / "phone" / "model.json"
FRAME_FIELDS = ["injury", "mobility", "people", "hazard", "needs"]
RED = 0


def float32(x: float) -> float:
    return struct.unpack("f", struct.pack("f", x))[0]


def softmax(z: list[float]) -> list[float]:
    top = max(z)
    e = [math.exp(v - top) for v in z]
    total = sum(e)
    return [v / total for v in e]


class Understander:
    def __init__(self, path: Path = MODEL_PATH):
        m = json.loads(Path(path).read_text(encoding="utf-8"))
        self.vocab = m["vocab"]
        self.idf = m["idf"]
        self.fields = m["fields"]
        self.order = m["field_order"]
        self.forest = m["forest"]
        self.threshold = m["threshold"]

    def vectorize(self, text: str) -> dict:
        counts = Counter(t for t in analyze(text) if t in self.vocab)
        vec = {self.vocab[t]: (1 + math.log(c)) * self.idf[self.vocab[t]] for t, c in counts.items()}
        norm = math.sqrt(sum(v * v for v in vec.values()))
        return {i: v / norm for i, v in vec.items()} if norm else {}

    def field_probs(self, name: str, vec: dict) -> list[float]:
        f = self.fields[name]
        z = []
        for row, bias in zip(f["rows"], f["intercept"]):
            weights = dict(zip(row["idx"], row["w"]))
            z.append(bias + sum(v * weights.get(i, 0.0) for i, v in vec.items()))
        return softmax(z)

    def tree_probs(self, tree: dict, x: list[float]) -> list[float]:
        node = 0
        while tree["left"][node] != -1:
            if float32(x[tree["feature"][node]]) <= tree["threshold"][node]:
                node = tree["left"][node]
            else:
                node = tree["right"][node]
        return tree["value"][node]

    def triage(self, x: list[float]) -> list[float]:
        total = [0.0, 0.0, 0.0]
        for tree in self.forest:
            for k, p in enumerate(self.tree_probs(tree, x)):
                total[k] += p
        return [p / len(self.forest) for p in total]

    def understand(self, text: str) -> dict:
        vec = self.vectorize(text)
        out, stacked = {}, []
        for name in self.order:
            probs = self.field_probs(name, vec)
            stacked += probs
            out[name] = max(range(len(probs)), key=probs.__getitem__)
        probs = self.triage(stacked)
        predicted = max(range(3), key=probs.__getitem__)
        confidence = math.floor(probs[predicted] * 15 + 0.5)
        promoted = predicted != RED and confidence < self.threshold
        out.update({
            "model_priority": predicted,
            "priority": predicted - 1 if promoted else predicted,
            "confidence": confidence,
            "promoted": promoted,
            "triage_probs": probs,
            "known_words": len(vec),
        })
        return out
