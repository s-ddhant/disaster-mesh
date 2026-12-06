import heapq
import itertools
import math
import random
from collections import deque
from dataclasses import dataclass

from gateway.store import Store
from protocol.frame import FRAME_BYTES, bump_hops, decode, encode
from sim import lora

HEADER_BYTES = 4
ACK_BYTES = HEADER_BYTES + 3
ADV_BYTES = HEADER_BYTES + 4
QUERY_BYTES = HEADER_BYTES
MAX_LORA_PAYLOAD = 255

DATA, ACK, ADV, QUERY = "DATA", "ACK", "ADV", "QUERY"

WINDOW_S = 3600.0
BURST_SHARE = 0.1
ACK_RESERVE = 2
CONGESTED_WAIT_S = 30.0
CONGESTED_QUEUE = 16
CONGESTION_PENALTY = 8.0
MAX_ATTEMPTS = 4
MAX_HOPS = 15
ACK_GUARD_S = 3.0
DEFER_S = (0.5, 3.0)
ACK_DEFER_S = (0.05, 0.4)
QUERY_WAIT_S = 6.0
QUERY_BACKOFF_S = (30.0, 60.0, 120.0, 240.0, 600.0)
CONTACT_GAP_S = 20.0
ADV_REPLY_GAP_S = 10.0
SWITCH_HYSTERESIS = 0.5
MIN_LINK_SUCCESS = 0.05
MIN_RANK_STEP = 1.0
INF = math.inf


@dataclass
class Packet:
    kind: str
    src: int
    dst: int | None
    size: int
    frame: bytes | None = None
    key: tuple | None = None
    hops: int = 0
    rank: float = 0.0
    epoch: int = -1
    via: int | None = None
    battery: int = 15
    queue_len: int = 0
    has_route: bool = False
    congested: bool = False


@dataclass
class Transmission:
    packet: Packet
    sender: int
    start: float
    end: float


@dataclass
class Candidate:
    hops: int
    rank: float
    battery: int
    queue_len: int
    congested: bool
    rssi: float


class Node:
    def __init__(self, nid: int, sim: "Sim", is_gateway: bool, battery: int):
        self.id = nid
        self.sim = sim
        self.is_gateway = is_gateway
        self.battery = battery
        self.alive = True
        budget = (sim.gateway_duty if is_gateway else sim.duty) * WINDOW_S
        self.capacity = BURST_SHARE * budget
        self.rate = (budget - self.capacity) / WINDOW_S
        self.tokens = self.capacity
        self.refilled_at = 0.0
        self.history = []
        self.busy_until = 0.0
        self.recent_tx = deque(maxlen=16)
        self.queue = []
        self.ctrl = deque()
        self.seen = set()
        self.waiting = None
        self.parent = None
        self.hops = 0 if is_gateway else INF
        self.rank = 0.0 if is_gateway else INF
        self.lost_rank = INF
        self.candidates = {}
        self.adv_epoch_sent = -1
        self.last_adv_reply = -INF
        self.querying = False
        self.query_round = 0
        self.last_query_at = -INF
        self.hold_until = 0.0
        self.wake_at = INF

    @property
    def has_route(self) -> bool:
        return self.is_gateway or self.parent is not None

    @property
    def congested(self) -> bool:
        data_airtime = lora.airtime(HEADER_BYTES + self.sim.payload_bytes, self.sim.sf)
        return (len(self.queue) >= CONGESTED_QUEUE
                or self.budget_delay(data_airtime, True) > CONGESTED_WAIT_S)

    def header(self, kind, dst, size, **extra) -> Packet:
        return Packet(kind, self.id, dst, size, battery=self.battery, queue_len=min(len(self.queue), 15),
                      has_route=self.has_route, congested=self.congested, **extra)

    def refill(self):
        now = self.sim.now
        self.tokens = min(self.capacity, self.tokens + (now - self.refilled_at) * self.rate)
        self.refilled_at = now

    def budget_delay(self, airtime: float, is_data: bool) -> float:
        self.refill()
        need = airtime + (self.sim.ack_reserve if is_data else 0.0)
        if self.tokens >= need - 1e-12:
            return 0.0
        return (need - self.tokens) / self.rate + 1e-6

    def wake(self, delay: float = 0.0):
        at = self.sim.now + delay
        if at < self.wake_at - 1e-9 or self.wake_at < self.sim.now:
            self.wake_at = at
            self.sim.schedule(delay, self.try_send)

    def sort_key(self, frame: bytes, arrival: int):
        if not self.sim.priority:
            return (arrival,)
        f = decode(frame)
        return (f["priority"], f["time"], f["hops"], arrival)

    def enqueue(self, frame: bytes, key: tuple, attempts: int = 0):
        item = (self.sort_key(frame, next(self.sim.counter)), frame, key, attempts)
        if len(self.queue) >= self.sim.queue_cap:
            worst = max(self.queue) if self.sim.priority else None
            if worst is None or item[0] >= worst[0]:
                self.sim.dropped.append((key, "queue full"))
                return
            self.queue.remove(worst)
            heapq.heapify(self.queue)
            self.sim.dropped.append((worst[2], "queue full"))
        heapq.heappush(self.queue, item)
        self.wake()

    def transmit(self, packet: Packet) -> bool:
        airtime = lora.airtime(packet.size, self.sim.sf)
        delay = self.budget_delay(airtime, packet.kind == DATA)
        if delay > 0:
            self.wake(delay)
            return False
        if self.sim.lbt and self.sim.channel_busy(self.id):
            self.sim.deferrals += 1
            self.wake(self.sim.rng.uniform(*(ACK_DEFER_S if packet.kind == ACK else DEFER_S)))
            return False
        now = self.sim.now
        self.tokens -= airtime
        self.history.append((now, airtime))
        self.busy_until = now + airtime
        self.recent_tx.append((now, now + airtime))
        tx = Transmission(packet, self.id, now, now + airtime)
        self.sim.on_air(tx)
        self.sim.schedule(airtime, self.sim.finish, tx)
        return True

    def try_send(self):
        self.wake_at = INF
        now = self.sim.now
        if not self.alive:
            return
        if now < self.busy_until - 1e-9:
            self.wake(self.busy_until - now)
            return
        if self.ctrl:
            if self.transmit(self.ctrl[0]):
                self.ctrl.popleft()
            return
        if self.waiting is not None or not self.queue or self.is_gateway:
            return
        if now < self.hold_until:
            self.wake(self.hold_until - now)
            return
        if self.parent is None:
            self.start_query()
            return
        _, frame, key, attempts = self.queue[0]
        size = HEADER_BYTES + self.sim.payload_bytes
        if not self.transmit(self.header(DATA, self.parent, size, frame=frame, key=key)):
            return
        heapq.heappop(self.queue)
        if not self.sim.ack:
            self.wake()
            return
        token = next(self.sim.counter)
        self.waiting = (frame, key, attempts, self.parent, token)
        timeout = lora.airtime(size, self.sim.sf) + lora.airtime(ACK_BYTES, self.sim.sf) + ACK_GUARD_S
        self.sim.schedule(timeout, self.ack_timeout, token)

    def ack_timeout(self, token):
        if self.waiting is None or self.waiting[4] != token:
            return
        frame, key, attempts, parent, _ = self.waiting
        self.waiting = None
        if not self.alive:
            return
        attempts += 1
        if attempts >= MAX_ATTEMPTS:
            self.sim.link_failures += 1
            self.candidates.pop(parent, None)
            if self.parent == parent:
                self.reselect_after_failure()
            attempts = 0
        self.hold_until = self.sim.now + self.sim.rng.uniform(1.0, 5.0) * 2 ** min(attempts, 3)
        self.enqueue(frame, key, attempts)

    def link_cost(self, c: Candidate) -> float:
        p = self.sim.link_success(c.rssi)
        cost = 1.0 / (p * p) + (15 - c.battery) / 15 + min(c.queue_len, 15) / 15
        return cost + (CONGESTION_PENALTY if c.congested else 0.0)

    def path_cost(self, nid) -> float:
        c = self.candidates[nid]
        return c.rank + self.link_cost(c)

    def best_candidate(self, below_rank):
        best, best_cost = None, INF
        for nid, c in self.candidates.items():
            if c.rank <= below_rank - MIN_RANK_STEP:
                total = self.path_cost(nid)
                if total < best_cost:
                    best, best_cost = nid, total
        return best, best_cost

    def adopt(self, nid, total):
        had_route = self.parent is not None
        self.parent = nid
        self.hops = self.candidates[nid].hops + 1
        self.rank = min(self.rank, total) if had_route else total
        self.query_round = 0
        if not had_route:
            self.wake()

    def reconsider(self):
        if self.parent is None or self.parent not in self.candidates:
            return
        best, total = self.best_candidate(self.rank)
        if best is not None and best != self.parent and total < self.path_cost(self.parent) - SWITCH_HYSTERESIS:
            self.sim.switches += 1
            self.adopt(best, total)

    def reselect_after_failure(self):
        best, total = self.best_candidate(self.rank)
        if best is not None:
            self.adopt(best, total)
        else:
            self.lose_route()

    def lose_route(self):
        if self.rank < INF:
            self.lost_rank = self.rank
        self.parent = None
        self.hops = INF
        self.rank = INF
        self.candidates.clear()
        self.start_query()

    def start_query(self):
        now = self.sim.now
        if self.querying or not self.alive or self.is_gateway or now - self.last_query_at < CONTACT_GAP_S:
            return
        self.querying = True
        self.last_query_at = now
        self.ctrl.append(self.header(QUERY, None, QUERY_BYTES))
        self.wake()
        self.sim.schedule(QUERY_WAIT_S, self.query_done)

    def query_done(self):
        self.querying = False
        if not self.alive or self.parent is not None:
            return
        backoff = QUERY_BACKOFF_S[min(self.query_round, len(QUERY_BACKOFF_S) - 1)]
        self.query_round += 1
        self.sim.schedule(backoff * self.sim.rng.uniform(0.8, 1.2), self.retry_query)

    def retry_query(self):
        if self.alive and self.parent is None:
            self.start_query()

    def send_adv(self, epoch: int):
        if not self.has_route or not self.alive:
            return
        self.ctrl.append(self.header(ADV, None, ADV_BYTES, hops=self.hops, rank=self.rank, epoch=epoch,
                                     via=self.parent))
        self.wake()

    def receive(self, p: Packet, rssi: float):
        c = self.candidates.get(p.src)
        if c is not None and not p.has_route:
            del self.candidates[p.src]
            if p.src == self.parent:
                self.reselect_after_failure()
        elif c is not None:
            c.battery, c.queue_len, c.congested, c.rssi = p.battery, p.queue_len, p.congested, rssi
            self.reconsider()
        if p.kind == ADV:
            self.on_adv(p, rssi)
        elif p.kind == QUERY:
            self.on_query(p)
        elif p.kind == DATA and p.dst == self.id:
            self.on_data(p)
        elif p.kind == ACK and p.dst == self.id:
            self.on_ack(p)
        if not self.is_gateway and self.parent is None and p.has_route and not self.querying:
            self.sim.contacts += 1
            self.start_query()

    def on_adv(self, p: Packet, rssi: float):
        if self.is_gateway:
            return
        if p.via == self.id:
            self.candidates.pop(p.src, None)
            return
        self.candidates[p.src] = Candidate(p.hops, p.rank, p.battery, p.queue_len, p.congested, rssi)
        if p.src == self.parent:
            self.hops = p.hops + 1
            self.rank = min(self.rank, self.path_cost(p.src))
        if self.parent is None:
            best, total = self.best_candidate(self.lost_rank if self.query_round < 2 else INF)
            if best is not None:
                self.adopt(best, total)
        else:
            self.reconsider()
        if p.epoch >= 0 and self.parent is not None and self.adv_epoch_sent < p.epoch:
            self.adv_epoch_sent = p.epoch
            delay = self.sim.rng.uniform(0.0, 2.0) + 1.5 * self.link_cost(self.candidates[self.parent])
            self.sim.schedule(delay, self.send_adv, p.epoch)

    def on_query(self, p: Packet):
        if self.parent == p.src:
            self.lose_route()
            return
        if self.has_route and self.sim.now - self.last_adv_reply >= ADV_REPLY_GAP_S:
            self.last_adv_reply = self.sim.now
            self.sim.schedule(self.sim.rng.uniform(0.2, 2.0), self.send_adv, -1)

    def on_data(self, p: Packet):
        can_ack = not self.sim.ack or self.budget_delay(lora.airtime(ACK_BYTES, self.sim.sf), False) == 0
        duplicate = p.key in self.seen
        has_room = self.is_gateway or len(self.queue) < self.sim.queue_cap
        if not can_ack or (not duplicate and not has_room):
            self.sim.refused += 1
            return
        if self.sim.ack:
            self.ctrl.appendleft(self.header(ACK, p.src, ACK_BYTES, key=p.key))
            self.wake()
        if duplicate:
            self.sim.duplicates += 1
            return
        self.seen.add(p.key)
        frame = bump_hops(p.frame)
        if self.is_gateway:
            self.sim.deliver(frame, p.key)
        elif decode(frame)["hops"] >= MAX_HOPS:
            self.sim.dropped.append((p.key, "hop limit"))
        else:
            self.enqueue(frame, p.key)

    def on_ack(self, p: Packet):
        if self.waiting is not None and self.waiting[1] == p.key:
            self.waiting = None
            self.wake()

    def fail(self):
        self.alive = False
        lost = [item[2] for item in self.queue] + ([self.waiting[1]] if self.waiting else [])
        self.sim.dropped.extend((key, "node failed") for key in lost)
        self.queue.clear()
        self.ctrl.clear()
        self.waiting = None

    def boot(self):
        self.alive = True
        self.refilled_at = self.sim.now
        self.start_query()


class Sim:
    def __init__(self, positions, seed=1, sf=10, priority=True, payload_bytes=FRAME_BYTES, duty=0.01,
                 gateway_duty=0.10, ack=True, capture=True, fading_db=2.0, queue_cap=32,
                 batteries=None, anchor=(30.4165, 77.968), routing=True, offline=(), lbt=True):
        if HEADER_BYTES + payload_bytes > MAX_LORA_PAYLOAD:
            raise ValueError(f"{payload_bytes} B does not fit one LoRa packet")
        self.rng = random.Random(seed)
        self.now = 0.0
        self.events = []
        self.counter = itertools.count()
        self.sf = sf
        self.priority = priority
        self.payload_bytes = payload_bytes
        self.duty = duty
        self.gateway_duty = gateway_duty
        self.ack = ack
        self.ack_reserve = ACK_RESERVE * lora.airtime(ACK_BYTES, sf) if ack else 0.0
        self.capture = capture
        self.fading_db = fading_db
        self.lbt = lbt
        self.queue_cap = queue_cap
        self.anchor = anchor
        self.positions = positions
        self.sensitivity = lora.sensitivity_dbm(sf)
        n = len(positions)
        batteries = batteries or [15] + [self.rng.randint(4, 15) for _ in range(n - 1)]
        self.nodes = [Node(i, self, i == 0, batteries[i]) for i in range(n)]
        self.mean_rssi = {}
        self.neighbours = [[] for _ in range(n)]
        floor = self.sensitivity - 2 * fading_db
        for a in range(n):
            for b in range(a + 1, n):
                rssi = lora.rssi_dbm(math.dist(positions[a], positions[b]))
                if rssi >= floor:
                    self.mean_rssi[(a, b)] = self.mean_rssi[(b, a)] = rssi
                    self.neighbours[a].append(b)
                    self.neighbours[b].append(a)
        self.active = []
        self.store = Store()
        self.created = {}
        self.delivered = {}
        self.dropped = []
        self.tx_count = {DATA: 0, ACK: 0, ADV: 0, QUERY: 0}
        self.airtime_by_kind = {DATA: 0.0, ACK: 0.0, ADV: 0.0, QUERY: 0.0}
        self.collisions = 0
        self.duplicates = 0
        self.link_failures = 0
        self.contacts = 0
        self.deferrals = 0
        self.refused = 0
        self.switches = 0
        for nid in offline:
            self.nodes[nid].alive = False
        if routing:
            self.schedule(0.0, self.nodes[0].send_adv, 0)
        else:
            for nid in self.neighbours[0]:
                node = self.nodes[nid]
                node.candidates[0] = Candidate(0, 0.0, 15, 0, False, self.mean_rssi[(nid, 0)])
                node.parent, node.hops, node.rank = 0, 1, 1.0

    def schedule(self, delay, fn, *args):
        heapq.heappush(self.events, (self.now + delay, next(self.counter), fn, args))

    def at(self, time, fn, *args):
        self.schedule(max(0.0, time - self.now), fn, *args)

    def run(self, until: float):
        while self.events and self.events[0][0] <= until:
            t, _, fn, args = heapq.heappop(self.events)
            self.now = t
            fn(*args)
        self.now = until

    def on_air(self, tx: Transmission):
        self.tx_count[tx.packet.kind] += 1
        self.airtime_by_kind[tx.packet.kind] += tx.end - tx.start
        self.active = [t for t in self.active if t.end > self.now - 5.0]
        self.active.append(tx)

    def link_success(self, rssi: float) -> float:
        margin = rssi - self.sensitivity
        if not self.fading_db:
            return 1.0 if margin >= 0 else MIN_LINK_SUCCESS
        p = 0.5 * (1 + math.erf(margin / (self.fading_db * math.sqrt(2))))
        return max(p, MIN_LINK_SUCCESS)

    def channel_busy(self, nid: int) -> bool:
        for t in self.active:
            if t.start <= self.now < t.end and t.sender != nid:
                rssi = self.mean_rssi.get((t.sender, nid))
                if rssi is not None and rssi >= self.sensitivity:
                    return True
        return False

    def finish(self, tx: Transmission):
        sender = self.nodes[tx.sender]
        if sender.alive:
            for r in self.neighbours[tx.sender]:
                if self.nodes[r].alive and self.heard(tx, r):
                    self.nodes[r].receive(tx.packet, self.mean_rssi[(tx.sender, r)])
        sender.wake()

    def heard(self, tx: Transmission, r: int) -> bool:
        node = self.nodes[r]
        if any(s < tx.end and e > tx.start for s, e in node.recent_tx):
            return False
        power = self.mean_rssi[(tx.sender, r)]
        if self.fading_db:
            power += self.rng.gauss(0, self.fading_db)
        if power < self.sensitivity:
            return False
        for other in self.active:
            if other is tx or other.sender == r or other.start >= tx.end or other.end <= tx.start:
                continue
            interferer = self.mean_rssi.get((other.sender, r))
            if interferer is None:
                continue
            if not self.capture or power - interferer < lora.CAPTURE_DB:
                self.collisions += 1
                return False
        return True

    def originate(self, nid: int, msg: dict):
        node = self.nodes[nid]
        if not node.alive:
            return
        lat, lon = self.to_latlon(self.positions[nid])
        fields = {"hops": 0, "confidence": 15, "time": int(self.now // 60) % 1440,
                  "lat": lat, "lon": lon, **msg, "device": nid % 1024}
        frame = encode(fields)
        key = (fields["device"], fields["seq"])
        self.created[key] = (self.now, fields["priority"], nid)
        node.seen.add(key)
        node.enqueue(frame, key)

    def deliver(self, frame: bytes, key):
        fields = decode(frame)
        self.store.add(fields, frame, now=self.now)
        self.delivered[key] = (self.now, fields["hops"])

    def to_latlon(self, pos):
        lat0, lon0 = self.anchor
        return (lat0 + pos[1] / 111_320, lon0 + pos[0] / (111_320 * math.cos(math.radians(lat0))))

    def hop_distance(self) -> list:
        dist = [INF] * len(self.nodes)
        dist[0] = 0
        frontier = deque([0])
        while frontier:
            a = frontier.popleft()
            for b in self.neighbours[a]:
                if dist[b] == INF and self.mean_rssi[(a, b)] >= self.sensitivity:
                    dist[b] = dist[a] + 1
                    frontier.append(b)
        return dist

    def worst_duty(self) -> float:
        worst = 0.0
        for node in self.nodes[1:]:
            h = node.history
            j, total = 0, 0.0
            for i in range(len(h)):
                while j < len(h) and h[j][0] < h[i][0] + WINDOW_S:
                    total += h[j][1]
                    j += 1
                worst = max(worst, total / WINDOW_S)
                total -= h[i][1]
        return worst
