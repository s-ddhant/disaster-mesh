import time

DEDUP_WINDOW_S = 30 * 60


class Store:
    def __init__(self):
        self.messages = []
        self._seen = {}

    def add(self, fields: dict, frame: bytes, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        self._seen = {k: t for k, t in self._seen.items() if now - t < DEDUP_WINDOW_S}

        key = (fields["device"], fields["seq"])
        if key in self._seen:
            return False
        self._seen[key] = now
        self.messages.append({**fields, "received_at": now, "frame_hex": frame.hex(" ")})
        return True

    def queue(self) -> list[dict]:
        return sorted(self.messages, key=lambda m: (m["priority"], m["received_at"], m["hops"]))
