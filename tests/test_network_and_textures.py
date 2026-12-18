"""Integration tests for UDP LAN server/clients, LAN discovery, and in-memory procedural textures."""

from __future__ import annotations

import time
import unittest

from core.config import SCORE_PVP_KILL
from core.map_data import ARENA
from game.textures import build_arena_images
from network.client import GameClient, LanDiscoveryClient
from network.server import GameServer


class TestNetworkAndTextures(unittest.TestCase):
    def test_procedural_in_memory_textures(self) -> None:
        imgs = build_arena_images(size=64)
        expected = {
            "floor_grid",
            "wall_panel",
            "platform_hex",
            "ramp_chevron",
            "cover_armor",
            "pillar_tech",
        }
        self.assertEqual(set(imgs.keys()), expected)
        for name, img in imgs.items():
            self.assertEqual(img.getXSize(), 64, msg=f"Bad width for {name}")
            self.assertEqual(img.getYSize(), 64, msg=f"Bad height for {name}")

    def test_lan_server_multiplayer_combat_and_discovery(self) -> None:
        srv = GameServer(
            room_name="Test EPITA LAN",
            host="127.0.0.1",
            port=0,  # ephemeral port
            match_duration=120.0,
            score_limit=500,
            arena=ARENA,
            enable_discovery=True,
        )
        srv.start()
        c1 = GameClient()
        c2 = GameClient()
        try:
            port = srv.bound_port
            # Test LAN discovery if discovery port bound
            if srv._disc_sock is not None:
                disc = LanDiscoveryClient()
                found = disc.scan(timeout=0.3)
                self.assertTrue(any(s.port == port and s.room == "Test EPITA LAN" for s in found))

            self.assertTrue(c1.connect("127.0.0.1", port, "Alice", "avant_garde"))
            self.assertTrue(c2.connect("127.0.0.1", port, "Bob", "eclaireur"))
            self.assertIsNotNone(c1.player_id)
            self.assertIsNotNone(c2.player_id)

            # Position Bob right in front of Alice on open arena lane for deterministic shot test
            with srv._lock:
                p1 = srv.players[c1.player_id]
                p2 = srv.players[c2.player_id]
                p1.body.x, p1.body.y, p1.body.z = -20.0, 0.0, -26.0
                p1.body.yaw, p1.body.pitch = 0.0, 0.0
                p2.body.x, p2.body.y, p2.body.z = -20.0, 0.0, -21.0
                p2.hp = 20.0  # One shot kill

            # Alice fires
            c1.send_input(0.0, 0.0, 0.0, 0.0, False, False, True, False, False, slot=0)
            time.sleep(0.18)

            events = c1.drain_events() + c2.drain_events()
            kinds = {e.get("k") for e in events}
            self.assertIn("fire", kinds)
            self.assertIn("kill", kinds)

            _, snap, _ = c1.get_snapshots()
            self.assertIsNotNone(snap)
            assert snap is not None
            self.assertGreaterEqual(len(snap["en"]), 5)  # AI enemies synced
            alice_state = next(p for p in snap["pl"] if p["id"] == c1.player_id)
            self.assertGreaterEqual(alice_state["sc"], SCORE_PVP_KILL)

            # Verify crystal pickup emits 'pickup' event and awards points
            with srv._lock:
                p1 = srv.players[c1.player_id]
                p1.body.x, p1.body.y, p1.body.z = 0.0, 2.1, 4.2  # crystal_mid location
            time.sleep(0.15)
            pk_events = c1.drain_events()
            self.assertTrue(any(e.get("k") == "pickup" and e.get("kind") == "crystal" for e in pk_events))

            # Verify melee attack and match_end trigger when score_limit reached
            with srv._lock:
                p1 = srv.players[c1.player_id]
                p2 = srv.players[c2.player_id]
                p1.score = 450
                p1.body.x, p1.body.y, p1.body.z = -20.0, 0.0, -26.0
                p1.body.yaw, p1.body.pitch = 0.0, 0.0
                p2.alive = True
                p2.hp = 25.0
                p2.body.x, p2.body.y, p2.body.z = -20.0, 0.0, -24.2
            c1.send_input(0.0, 0.0, 0.0, 0.0, False, False, False, True, False, slot=1)
            time.sleep(0.18)
            end_events = c1.drain_events() + c2.drain_events()
            end_kinds = {e.get("k") for e in end_events}
            self.assertIn("melee", end_kinds)
            self.assertIn("match_end", end_kinds)
        finally:
            c1.disconnect()
            c2.disconnect()
            srv.stop()


if __name__ == "__main__":
    unittest.main()
