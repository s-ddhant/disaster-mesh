from protocol.codebook import CANNOT_MOVE, INJURY, RED

MAX_CONFIDENCE = 15


def triage(injury: int, mobility: int) -> tuple[int, int]:
    priority = INJURY[injury][1]
    if mobility == CANNOT_MOVE:
        priority = max(RED, priority - 1)
    return priority, MAX_CONFIDENCE
