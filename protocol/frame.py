from protocol.crc import crc16

VERSION = 0

LAYOUT = [
    ("version", 2),
    ("device", 10),
    ("seq", 8),
    ("hops", 4),
    ("priority", 2),
    ("confidence", 4),
    ("injury", 4),
    ("mobility", 2),
    ("people", 3),
    ("hazard", 3),
    ("needs", 3),
    ("time", 11),
    ("lat", 24),
    ("lon", 25),
    ("reserved", 7),
]
DATA_BYTES = 14
FRAME_BYTES = 16

LAT_BITS, LON_BITS = 24, 25


class FrameError(ValueError):
    pass


def lat_to_steps(lat: float) -> int:
    return round((lat + 90) / 180 * (2**LAT_BITS - 1))


def steps_to_lat(steps: int) -> float:
    return steps / (2**LAT_BITS - 1) * 180 - 90


def lon_to_steps(lon: float) -> int:
    return round((lon + 180) / 360 * (2**LON_BITS - 1))


def steps_to_lon(steps: int) -> float:
    return steps / (2**LON_BITS - 1) * 360 - 180


def encode(msg: dict) -> bytes:
    fields = dict(msg)
    fields.setdefault("version", VERSION)
    fields.setdefault("reserved", 0)
    fields["lat"] = lat_to_steps(msg["lat"])
    fields["lon"] = lon_to_steps(msg["lon"])

    value = 0
    for name, width in LAYOUT:
        number = fields[name]
        if not 0 <= number < 2**width:
            raise ValueError(f"{name}={number} does not fit in {width} bits")
        value = value << width
        value = value | number

    data = value.to_bytes(DATA_BYTES, "big")
    return data + crc16(data).to_bytes(2, "big")


def decode(frame: bytes) -> dict:
    if len(frame) != FRAME_BYTES:
        raise FrameError(f"expected {FRAME_BYTES} bytes, got {len(frame)}")
    data, received_crc = frame[:DATA_BYTES], int.from_bytes(frame[DATA_BYTES:], "big")
    if crc16(data) != received_crc:
        raise FrameError("checksum mismatch - frame damaged in transit")

    value = int.from_bytes(data, "big")
    fields = {}
    for name, width in reversed(LAYOUT):
        fields[name] = value & (2**width - 1)
        value = value >> width

    fields["lat"] = steps_to_lat(fields["lat"])
    fields["lon"] = steps_to_lon(fields["lon"])
    del fields["reserved"]
    return fields


def bump_hops(frame: bytes) -> bytes:
    fields = decode(frame)
    fields["hops"] = min(fields["hops"] + 1, 15)
    return encode(fields)
