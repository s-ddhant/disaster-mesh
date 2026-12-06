import math

BANDWIDTH_HZ = 125_000
CODING_RATE = 1
PREAMBLE_SYMBOLS = 8
TX_POWER_DBM = 14.0
NOISE_FIGURE_DB = 6.0
SNR_LIMIT_DB = {7: -7.5, 8: -10.0, 9: -12.5, 10: -15.0, 11: -17.5, 12: -20.0}
CAPTURE_DB = 6.0

PL_D0_DB = 127.41
D0_M = 40.0
GAMMA = 2.08


def airtime(payload_bytes: int, sf: int = 10, bw: int = BANDWIDTH_HZ, cr: int = CODING_RATE,
            preamble: int = PREAMBLE_SYMBOLS, explicit_header: bool = True, crc: bool = True) -> float:
    tsym = 2**sf / bw
    de = 1 if sf >= 11 and bw <= 125_000 else 0
    ih = 0 if explicit_header else 1
    num = 8 * payload_bytes - 4 * sf + 28 + 16 * int(crc) - 20 * ih
    payload_symbols = 8 + max(math.ceil(num / (4 * (sf - 2 * de))) * (cr + 4), 0)
    return (preamble + 4.25) * tsym + payload_symbols * tsym


def sensitivity_dbm(sf: int = 10, bw: int = BANDWIDTH_HZ) -> float:
    return -174 + 10 * math.log10(bw) + NOISE_FIGURE_DB + SNR_LIMIT_DB[sf]


def path_loss_db(distance_m: float) -> float:
    return PL_D0_DB + 10 * GAMMA * math.log10(max(distance_m, 1.0) / D0_M)


def rssi_dbm(distance_m: float, tx_power_dbm: float = TX_POWER_DBM, shadowing_db: float = 0.0) -> float:
    return tx_power_dbm - path_loss_db(distance_m) - shadowing_db


def max_range_m(sf: int = 10, tx_power_dbm: float = TX_POWER_DBM) -> float:
    budget = tx_power_dbm - sensitivity_dbm(sf)
    return D0_M * 10 ** ((budget - PL_D0_DB) / (10 * GAMMA))
