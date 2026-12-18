"""Unit tests for PvPvE ranged/melee combat hit detection and AI behaviors."""

from __future__ import annotations

import unittest

from ai.enemy_ai import AIManager, PlayerSnapshotForAI
from core.map_data import ARENA
from core.math_utils import AABB, vec_normalize
from core.physics import CombatTarget, melee_arc_hits, raycast_combat


class TestCombatAndAI(unittest.TestCase):
    def test_raycast_combat_headshot_and_occlusion(self) -> None:
        targets = [CombatTarget("p2", "player", -20.0, 0.0, -18.0, 0.45, 1.85)]
        # Aim at head height (~1.62m) along open outer lane
        hit = raycast_combat((-20.0, 1.62, -26.0), (0.0, 0.0, 1.0), 50.0, "p1", ARENA.colliders, targets)
        self.assertEqual(hit.target_kind, "player")
        self.assertEqual(hit.target_id, "p2")
        self.assertTrue(hit.headshot)

        # Put wall in between
        wall = [AABB.from_center(-20.0, 1.0, -22.0, 4.0, 3.0, 1.0)]
        blocked = raycast_combat((-20.0, 1.62, -26.0), (0.0, 0.0, 1.0), 50.0, "p1", wall, targets)
        self.assertEqual(blocked.target_kind, "world")
        self.assertIsNone(blocked.target_id)

    def test_melee_arc_cone(self) -> None:
        targets = [
            CombatTarget("front", "enemy", -20.0, 0.0, -24.0, 0.45, 1.5),
            CombatTarget("behind", "enemy", -20.0, 0.0, -28.0, 0.45, 1.5),
        ]
        hits = melee_arc_hits((-20.0, 1.0, -26.0), (0.0, 0.0, 1.0), 3.0, "p1", ARENA.colliders, targets)
        hit_ids = {h.target_id for h in hits}
        self.assertEqual(hit_ids, {"front"})

    def test_ai_manager_wave_attacks_and_aggro(self) -> None:
        ai = AIManager(arena=ARENA, seed=123)
        self.assertGreaterEqual(len(ai.enemies), 7)

        # Find a drone and place a player right next to it
        drone = next(e for e in ai.enemies.values() if e.archetype_id == "drone")
        drone.attack_cooldown = 0.0
        player = PlayerSnapshotForAI(
            player_id="p1",
            x=drone.body.x + 1.4,
            y=drone.body.y,
            z=drone.body.z,
            vx=0.0,
            vz=0.0,
            alive=True,
        )
        events = ai.step(0.03, [player])
        self.assertTrue(any(ev.kind == "melee_strike" and ev.enemy_id == drone.enemy_id for ev in events))

        # Kill a sentinel and verify reward + respawn timer queued
        sent = next(e for e in ai.enemies.values() if e.archetype_id == "sentinelle")
        killed, reward = ai.register_damage(sent.enemy_id, "p1", 500.0, vec_normalize(1.0, 0.0, 0.0), 5.0)
        self.assertTrue(killed)
        self.assertGreater(reward, 0)
        self.assertNotIn(sent.enemy_id, ai.enemies)

        # Advance 13s to verify sentinel respawns automatically
        for _ in range(260):
            ai.step(0.05, [])
        sentinels_alive = [e for e in ai.enemies.values() if e.archetype_id == "sentinelle"]
        self.assertEqual(len(sentinels_alive), ai.target_sentinels)


if __name__ == "__main__":
    unittest.main()
