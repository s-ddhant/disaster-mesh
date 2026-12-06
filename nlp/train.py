import json
import statistics
import time
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.model_selection import cross_val_predict

from nlp.corpus import FIELDS, splits
from nlp.features import analyze
from nlp.model import MODEL_PATH, Understander
from protocol.triage import triage as rule_triage

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
N_CLASSES = {"injury": 16, "mobility": 4, "people": 8, "hazard": 8, "needs": 8, "cue": 3}
MAX_UNDER_TRIAGE = 0.02
PRUNE = 0.05


def fit(train: list[dict]):
    texts = [r["text"] for r in train]
    vectorizer = TfidfVectorizer(analyzer=analyze, sublinear_tf=True, min_df=2, max_features=6000)
    X = vectorizer.fit_transform(texts)
    heads, stacked = {}, []
    for name in FIELDS:
        y = np.array([r[name] for r in train])
        clf = LogisticRegression(C=10.0, max_iter=4000)
        stacked.append(cross_val_predict(clf, X, y, cv=5, method="predict_proba"))
        heads[name] = clf.fit(X, y)
    forest = RandomForestClassifier(n_estimators=40, max_depth=10, min_samples_leaf=3,
                                    class_weight="balanced", random_state=0, n_jobs=-1)
    forest.fit(np.hstack(stacked), np.array([r["triage"] for r in train]))
    return vectorizer, heads, forest


def export(vectorizer, heads, forest, threshold: int, path: Path = MODEL_PATH) -> dict:
    vocab = {t: int(i) for t, i in vectorizer.vocabulary_.items()}
    fields = {}
    for name, clf in heads.items():
        assert list(clf.classes_) == list(range(N_CLASSES[name])), name
        rows = []
        for coef in clf.coef_:
            keep = np.flatnonzero(np.abs(coef) >= PRUNE)
            rows.append({"idx": keep.tolist(), "w": [round(float(coef[i]), 4) for i in keep]})
        fields[name] = {"rows": rows, "intercept": [round(float(b), 6) for b in clf.intercept_]}
    trees = []
    for est in forest.estimators_:
        t = est.tree_
        value = t.value[:, 0, :]
        value = value / value.sum(axis=1, keepdims=True)
        trees.append({
            "feature": [int(f) if f >= 0 else -1 for f in t.feature],
            "threshold": [float(v) for v in t.threshold],
            "left": [int(v) for v in t.children_left],
            "right": [int(v) for v in t.children_right],
            "value": [[round(float(p), 5) for p in row] for row in value],
        })
    model = {"version": 1, "vocab": vocab, "idf": [round(float(v), 6) for v in vectorizer.idf_],
             "field_order": FIELDS, "fields": fields, "forest": trees, "threshold": threshold}
    path.write_text(json.dumps(model, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return model


def triage_rates(y_true, y_pred) -> dict:
    y_true, y_pred = np.array(y_true), np.array(y_pred)
    red = y_true == 0
    non_red = ~red
    return {
        "accuracy": float((y_true == y_pred).mean()),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro")),
        "under_triage_red": float((y_pred[red] != 0).mean()) if red.any() else 0.0,
        "under_triage_any": float((y_pred > y_true).mean()),
        "over_triage_any": float((y_pred < y_true).mean()),
        "over_triage_nonred": float((y_pred[non_red] < y_true[non_red]).mean()) if non_red.any() else 0.0,
        "confusion": confusion_matrix(y_true, y_pred, labels=[0, 1, 2]).tolist(),
    }


def ece(confidences, correct, bins=10) -> float:
    confidences, correct = np.array(confidences), np.array(correct, dtype=float)
    total = 0.0
    for lo in np.linspace(0, 1, bins, endpoint=False):
        mask = (confidences > lo) & (confidences <= lo + 1 / bins)
        if mask.any():
            total += mask.mean() * abs(confidences[mask].mean() - correct[mask].mean())
    return float(total)


def evaluate(model: Understander, rows: list[dict], threshold: int) -> dict:
    model.threshold = threshold
    outs = [model.understand(r["text"]) for r in rows]
    report = {"n": len(rows)}
    for name in FIELDS:
        y = [r[name] for r in rows]
        p = [o[name] for o in outs]
        majority = max(set(y), key=y.count)
        report[f"{name}_macro_f1"] = float(f1_score(y, p, average="macro"))
        report[f"{name}_accuracy"] = float(np.mean(np.array(y) == np.array(p)))
        report[f"{name}_majority_accuracy"] = float(np.mean(np.array(y) == majority))
    frame_fields = ["injury", "mobility", "people", "hazard", "needs"]
    report["slot_accuracy"] = float(np.mean([r[f] == o[f] for r, o in zip(rows, outs) for f in frame_fields]))
    report["exact_match"] = float(np.mean([all(r[f] == o[f] for f in frame_fields) for r, o in zip(rows, outs)]))
    y = [r["triage"] for r in rows]
    report["triage_model"] = triage_rates(y, [o["model_priority"] for o in outs])
    report["triage_failsafe"] = triage_rates(y, [o["priority"] for o in outs])
    report["triage_rule_on_extracted"] = triage_rates(y, [rule_triage(o["injury"], o["mobility"])[0] for o in outs])
    report["triage_rule_on_true_fields"] = triage_rates(y, [rule_triage(r["injury"], r["mobility"])[0] for r in rows])
    report["promoted"] = float(np.mean([o["promoted"] for o in outs]))
    top = [max(o["triage_probs"]) for o in outs]
    report["ece"] = ece(top, [o["model_priority"] == t for o, t in zip(outs, y)])
    return report


def tune_threshold(model: Understander, rows: list[dict]) -> int:
    for threshold in range(0, 17):
        if evaluate(model, rows, threshold)["triage_failsafe"]["under_triage_red"] <= MAX_UNDER_TRIAGE:
            return threshold
    return 16


def train_and_score(train, val, path):
    t0 = time.time()
    vectorizer, heads, forest = fit(train)
    seconds = time.time() - t0
    export(vectorizer, heads, forest, threshold=0, path=path)
    threshold = tune_threshold(Understander(path), val)
    export(vectorizer, heads, forest, threshold=threshold, path=path)
    return Understander(path), threshold, seconds, len(vectorizer.vocabulary_)


def main():
    RESULTS.mkdir(exist_ok=True)
    data = splits()
    stress_path = RESULTS / "stress_model.json"
    stress, stress_threshold, _, _ = train_and_score(data["train"], data["val"], stress_path)
    stress_report = {"threshold": stress_threshold,
                     "seen_phrasings": evaluate(stress, data["val"], stress_threshold),
                     "unseen_phrasings": evaluate(stress, data["test"], stress_threshold)}
    stress_path.unlink()
    model, threshold, seconds, vocab = train_and_score(data["final_train"], data["final_val"], MODEL_PATH)
    t0 = time.perf_counter()
    for r in data["final_val"][:500]:
        model.understand(r["text"])
    per_message_ms = (time.perf_counter() - t0) / 500 * 1000
    metrics = {
        "threshold": threshold,
        "train_seconds": round(seconds, 1),
        "model_kb": round(MODEL_PATH.stat().st_size / 1024, 1),
        "vocab_size": vocab,
        "python_ms_per_message": round(per_message_ms, 2),
        "median_text_bytes": statistics.median(len(r["text"].encode("utf-8")) for r in data["final_train"]),
        "median_handwritten_bytes": statistics.median(len(r["text"].encode("utf-8")) for r in data["handwritten"]),
        "sizes": {k: len(v) for k, v in data.items()},
        "stress": stress_report,
        "final_val": evaluate(model, data["final_val"], threshold),
        "handwritten": evaluate(model, data["handwritten"], threshold),
    }
    (RESULTS / "nlp_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


if __name__ == "__main__":
    m = main()
    for split, r in (("seen", m["stress"]["seen_phrasings"]), ("unseen", m["stress"]["unseen_phrasings"]),
                     ("final_val", m["final_val"]), ("handwritten", m["handwritten"])):
        print(split, "slot acc %.3f" % r["slot_accuracy"],
              " ".join("%s=%.2f" % (f, r[f + "_macro_f1"]) for f in FIELDS),
              "| triage acc %.3f under-RED %.3f (model %.3f) over %.3f | rule-on-extracted acc %.3f under-RED %.3f"
              % (r["triage_failsafe"]["accuracy"], r["triage_failsafe"]["under_triage_red"],
                 r["triage_model"]["under_triage_red"], r["triage_failsafe"]["over_triage_any"],
                 r["triage_rule_on_extracted"]["accuracy"], r["triage_rule_on_extracted"]["under_triage_red"]))
    print({k: m[k] for k in ("threshold", "train_seconds", "model_kb", "vocab_size", "python_ms_per_message",
                             "median_text_bytes", "median_handwritten_bytes")})
