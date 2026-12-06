import re
import unicodedata

WORD = re.compile(r"[a-z0-9ऀ-ॿ]+")
CHAR_N = (3, 4)


def words(text: str) -> list[str]:
    return WORD.findall(unicodedata.normalize("NFC", text).lower())


def analyze(text: str) -> list[str]:
    ws = words(text)
    tokens = ["w:" + w for w in ws]
    tokens += ["b:" + a + " " + b for a, b in zip(ws, ws[1:])]
    for w in ws:
        padded = " " + w + " "
        for n in CHAR_N:
            tokens += ["c:" + padded[i:i + n] for i in range(len(padded) - n + 1)]
    return tokens
