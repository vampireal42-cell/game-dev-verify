"""A UDP relay that makes a network worse on purpose, for co-op smoke runs on one machine: a client connects to the
relay's port instead of the host's, and each packet, both ways, is held for latency_ms (+- jitter_ms, so some
arrive out of order) or dropped (loss, 0..1). One relay per client. Engine-neutral: Unity's coop uses it (Godot's
smoke has its own, in GDScript; Unreal's uses the engine's net emulation)."""
import heapq
import random
import socket
import threading
import time


class Relay:
    def __init__(self, host_port, latency_ms=0, jitter_ms=0, loss=0.0, seed=1):
        self.host = ("127.0.0.1", host_port)
        self.latency, self.jitter, self.loss = latency_ms / 1000.0, jitter_ms / 1000.0, float(loss)
        self.rng = random.Random(seed)
        self.front = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.front.bind(("127.0.0.1", 0))
        self.port = self.front.getsockname()[1]
        self.back = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.back.bind(("127.0.0.1", 0))
        for s in (self.front, self.back):
            s.settimeout(0.05)
        self.client = None
        self.queue, self.lock, self.stopped = [], threading.Lock(), False
        self.sent = self.dropped = 0
        self.threads = [threading.Thread(target=self.read, args=(s,), daemon=True) for s in (self.front, self.back)]
        self.threads.append(threading.Thread(target=self.deliver, daemon=True))

    def start(self):
        for t in self.threads:
            t.start()
        return self

    def read(self, sock):
        while not self.stopped:
            try:
                data, addr = sock.recvfrom(65536)
            except (socket.timeout, OSError):
                continue
            if sock is self.front:
                self.client = addr
                out, to = self.back, self.host
            else:
                if self.client is None:
                    continue
                out, to = self.front, self.client
            if self.rng.random() < self.loss:
                self.dropped += 1
                continue
            due = time.time() + max(0.0, self.latency + self.rng.uniform(-self.jitter, self.jitter))
            with self.lock:
                heapq.heappush(self.queue, (due, self.sent, out, to, data))
                self.sent += 1

    def deliver(self):
        while not self.stopped:
            now = time.time()
            with self.lock:
                ready = []
                while self.queue and self.queue[0][0] <= now:
                    ready.append(heapq.heappop(self.queue))
            for _, _, out, to, data in ready:
                try:
                    out.sendto(data, to)
                except OSError:
                    pass
            time.sleep(0.001)

    def stop(self):
        self.stopped = True
        for s in (self.front, self.back):
            try:
                s.close()
            except OSError:
                pass
