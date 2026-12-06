import json
import shutil
import subprocess
from pathlib import Path

import pytest

from nlp.corpus import MILD, SEVERE, generate, load_handwritten, triage_label
from nlp.features import analyze
from nlp.model import MODEL_PATH, Understander
from protocol.codebook import GREEN, RED, YELLOW

NODE = shutil.which("node")
NLP_JS = Path(__file__).resolve().parent.parent / "phone" / "nlp.js"
needs_model = pytest.mark.skipif(not MODEL_PATH.exists(), reason="run python -m nlp.train first")


def test_labelling_function_follows_the_documented_rules():
    assert triage_label(injury=9, mobility=0, cue=0) == YELLOW
    assert triage_label(injury=9, mobility=2, cue=0) == RED
    assert triage_label(injury=14, mobility=0, cue=SEVERE) == RED
    assert triage_label(injury=3, mobility=0, cue=MILD) == YELLOW
    assert triage_label(injury=11, mobility=0, cue=MILD) == RED
    assert triage_label(injury=0, mobility=0, cue=MILD) == GREEN


def test_corpus_is_deterministic_and_test_phrasings_are_held_out():
    assert generate(50, "train", 9) == generate(50, "train", 9)
    train_text = " ".join(r["text"].lower() for r in generate(3000, "train", 1))
    assert "pinned under concrete" not in train_text


def test_analyzer_handles_hindi_and_typos():
    tokens = analyze("Saans NAHI aa rahi, बचाओ!!")
    assert "w:saans" in tokens and "w:बचाओ" in tokens and "b:nahi aa" in tokens
    assert "c: sa" in tokens


@needs_model
def test_model_reads_a_typical_message():
    out = Understander().understand("help my leg is broken and i cant move, we are 3 people, gas leak here")
    assert out["injury"] == 9 and out["mobility"] == 2 and out["hazard"] == 2 and out["people"] == 3
    assert out["priority"] == RED
    assert 0 <= out["confidence"] <= 15


@needs_model
def test_failsafe_never_lowers_priority():
    model = Understander()
    for row in load_handwritten():
        out = model.understand(row["text"])
        assert out["priority"] <= out["model_priority"]


@needs_model
@pytest.mark.skipif(NODE is None, reason="Node.js not installed")
def test_phone_javascript_gives_identical_answers():
    rows = generate(300, "all", 21) + load_handwritten()
    texts = [r["text"] for r in rows]
    script = (
        f"const m = require({json.dumps(str(NLP_JS))});"
        f"const model = m.nlpPrepare(JSON.parse(require('fs').readFileSync({json.dumps(str(MODEL_PATH))}, 'utf8')));"
        "const texts = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        "const t0 = process.hrtime.bigint();"
        "const outs = texts.map(t => m.nlpUnderstand(model, t));"
        "const ms = Number(process.hrtime.bigint() - t0) / 1e6 / texts.length;"
        "console.log(JSON.stringify({outs, ms}));"
    )
    result = subprocess.run([NODE, "-e", script], input=json.dumps(texts, ensure_ascii=False),
                            capture_output=True, text=True, encoding="utf-8", check=True)
    js = json.loads(result.stdout)
    model = Understander()
    for text, js_out in zip(texts, js["outs"]):
        py_out = model.understand(text)
        for key in ("injury", "mobility", "people", "hazard", "needs", "cue", "priority", "confidence"):
            assert js_out[key] == py_out[key], (text, key)
        for a, b in zip(js_out["triage_probs"], py_out["triage_probs"]):
            assert abs(a - b) < 1e-9
    assert js["ms"] < 200
