"""LAN discovery scanner and UDP client for Aether Arena."""

from __future__ import annotations

import socket
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Any, Deque, Dict, List, Optional, Tuple

from core.config import DISCOVERY_PORT
from network.protocol import decode_packet, encode_packet


@dataclass
class DiscoveredServer:
    room: str
    ip: str
    port: int
    players: int
    max_players: int
    map_name: str
    last_seen: float


class LanDiscoveryClient:
    """Scans the local network via UDP broadcast for active Aether Arena servers."""

    def __init__(self) -> None:
        self.servers: Dict[Tuple[str, int], DiscoveredServer] = {}

    def scan(self, timeout: float = 0.45) -> List[DiscoveredServer]:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.settimeout(0.08)
            probe = encode_packet({"t": "DISCOVER"})
            for target in ("255.255.255.255", "127.0.0.1"):
                try:
                    sock.sendto(probe, (target, DISCOVERY_PORT))
                except OSError:
                    pass

            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                try:
                    data, addr = sock.recvfrom(1024)
                except socket.timeout:
                    continue
                except OSError:
                    break
                pkt = decode_packet(data)
                if pkt and pkt.get("t") == "OFFER":
                    ip = str(pkt.get("ip") or addr[0])
                    if addr[0] == "127.0.0.1":
                        ip = "127.0.0.1"
                    port = int(pkt.get("port", 7777))
                    self.servers[(ip, port)] = DiscoveredServer(
                        room=str(pkt.get("room", "Serveur LAN")),
                        ip=ip,
                        port=port,
                        players=int(pkt.get("players", 0)),
                        max_players=int(pkt.get("max_players", 8)),
                        map_name=str(pkt.get("map", "Citadelle Aether")),
                        last_seen=time.monotonic(),
                    )
        finally:
            sock.close()

        now = time.monotonic()
        stale = [k for k, v in self.servers.items() if now - v.last_seen > 12.0]
        for k in stale:
            del self.servers[k]
        return sorted(self.servers.values(), key=lambda s: (s.ip != "127.0.0.1", s.room))


class GameClient:
    """Thread-safe UDP game client with snapshot buffering and reliable event deduplication."""

    def __init__(self) -> None:
        self._sock: Optional[socket.socket] = None
        self._server_addr: Optional[Tuple[str, int]] = None
        self._running = False
        self._recv_thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        self.connected = False
        self.player_id: Optional[str] = None
        self.room_name: str = ""
        self.score_limit: int = 1000
        self.reject_reason: Optional[str] = None
        self.last_packet_time: float = 0.0

        self._input_seq = 0
        self._highest_eid = 0
        self._events: Deque[Dict[str, Any]] = deque(maxlen=256)
        self._latest_snapshot: Optional[Dict[str, Any]] = None
        self._prev_snapshot: Optional[Dict[str, Any]] = None
        self._snap_time: float = 0.0
        self._prev_snap_time: float = 0.0

    def connect(self, ip: str, port: int, name: str, class_id: str, timeout: float = 2.5) -> bool:
        self.disconnect()
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.settimeout(0.05)
        self._server_addr = (ip, port)
        self.reject_reason = None
        self.connected = False
        self.player_id = None
        self._highest_eid = 0
        self._events.clear()
        self._latest_snapshot = None
        self._prev_snapshot = None

        self._running = True
        self._recv_thread = threading.Thread(target=self._recv_loop, name="ClientRecv", daemon=True)
        self._recv_thread.start()

        hello = encode_packet({"t": "HELLO", "name": name, "class_id": class_id})
        deadline = time.monotonic() + timeout
        next_send = 0.0
        while time.monotonic() < deadline:
            if self.connected:
                return True
            if self.reject_reason is not None:
                self.disconnect()
                return False
            now = time.monotonic()
            if now >= next_send:
                try:
                    self._sock.sendto(hello, self._server_addr)
                except OSError:
                    break
                next_send = now + 0.25
            time.sleep(0.02)

        self.disconnect()
        return False

    def disconnect(self) -> None:
        if self._sock is not None and self._server_addr is not None and self.connected:
            try:
                self._sock.sendto(encode_packet({"t": "BYE"}), self._server_addr)
            except OSError:
                pass
        self._running = False
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        if self._recv_thread is not None:
            self._recv_thread.join(timeout=0.4)
        self._sock = None
        self._recv_thread = None
        self.connected = False
        self.player_id = None

    def _recv_loop(self) -> None:
        assert self._sock is not None
        while self._running:
            try:
                data, _ = self._sock.recvfrom(16384)
            except socket.timeout:
                continue
            except OSError:
                break
            pkt = decode_packet(data)
            if not pkt:
                continue
            now = time.monotonic()
            ptype = pkt.get("t")
            with self._lock:
                self.last_packet_time = now
                if ptype == "WELCOME":
                    self.player_id = str(pkt.get("pid"))
                    self.room_name = str(pkt.get("room", "Citadelle Aether"))
                    self.score_limit = int(pkt.get("score_limit", 1000))
                    self.connected = True
                elif ptype == "REJECT":
                    self.reject_reason = str(pkt.get("reason", "Connexion refusée"))
                elif ptype == "SNAPSHOT":
                    self._prev_snapshot = self._latest_snapshot
                    self._prev_snap_time = self._snap_time
                    self._latest_snapshot = pkt
                    self._snap_time = now
                    for evt in pkt.get("ev", []):
                        eid = int(evt.get("eid", 0))
                        if eid > self._highest_eid:
                            self._highest_eid = eid
                            self._events.append(evt)

    def send_input(
        self,
        mx: float,
        mz: float,
        yaw: float,
        pitch: float,
        jump: bool,
        sprint: bool,
        fire: bool,
        melee: bool,
        reload_req: bool,
        slot: int = -1,
    ) -> None:
        if not self.connected or self._sock is None or self._server_addr is None:
            return
        self._input_seq += 1
        pkt = {
            "t": "INPUT",
            "seq": self._input_seq,
            "ack": self._highest_eid,
            "mx": round(mx, 2),
            "mz": round(mz, 2),
            "yaw": round(yaw, 1),
            "pitch": round(pitch, 1),
            "jmp": 1 if jump else 0,
            "spr": 1 if sprint else 0,
            "fir": 1 if fire else 0,
            "mel": 1 if melee else 0,
            "rel": 1 if reload_req else 0,
            "slt": slot,
        }
        try:
            self._sock.sendto(encode_packet(pkt), self._server_addr)
        except OSError:
            pass

    def request_restart(self) -> None:
        if self._sock is not None and self._server_addr is not None:
            try:
                self._sock.sendto(encode_packet({"t": "RESTART"}), self._server_addr)
            except OSError:
                pass

    def get_snapshots(self) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]], float]:
        """Return (prev_snapshot, latest_snapshot, interpolation_alpha)."""
        with self._lock:
            if self._latest_snapshot is None:
                return (None, None, 1.0)
            span = max(0.016, self._snap_time - self._prev_snap_time)
            alpha = min(1.0, max(0.0, (time.monotonic() - self._snap_time) / span))
            return (self._prev_snapshot, self._latest_snapshot, alpha)

    def drain_events(self) -> List[Dict[str, Any]]:
        with self._lock:
            items = list(self._events)
            self._events.clear()
            return items

    def is_timed_out(self, max_silence: float = 5.0) -> bool:
        if not self.connected or self.last_packet_time <= 0.0:
            return False
        return (time.monotonic() - self.last_packet_time) > max_silence
