"""Unit tests for core config, math, arena map, physics, and ragdoll simulation."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from core.config import GameSettings, PLAYER_CLASSES, PLAYER_HEIGHT, PLAYER_RADIUS, WEAPONS, load_settings, save_settings
from core.map_data import ARENA
from core.math_utils import AABB, has_line_of_sight, ray_aabb_intersect, yaw_pitch_to_dir
from core.physics import BodyState, RagdollBody, apply_knockback, step_character_physics


class TestCoreAndPhysics(unittest.TestCase):
    def test_settings_roundtrip_and_clamp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            cfg = GameSettings(
                player_name="  NathanEPITA  ",
                selected_class="invalid_cls",
                music_volume=2.5,
                sfx_volume=-1.0,
                mouse_sensitivity=9.0,
                fov=150.0,
            )
            save_settings(cfg, path)
            loaded = load_settings(path)
            self.assertEqual(loaded.player_name, "NathanEPITA")
            self.assertEqual(loaded.selected_class, "avant_garde")
            self.assertEqual(loaded.music_volume, 1.0)
            self.assertEqual(loaded.sfx_volume, 0.0)
            self.assertEqual(loaded.mouse_sensitivity, 3.0)
            self.assertEqual(loaded.fov, 110.0)

    def test_classes_and_weapons_integrity(self) -> None:
        for cid, spec in PLAYER_CLASSES.items():
            self.assertIn(spec.ranged_weapon, WEAPONS, msg=f"Missing ranged weapon for {cid}")
            self.assertIn(spec.melee_weapon, WEAPONS, msg=f"Missing melee weapon for {cid}")
            self.assertEqual(WEAPONS[spec.ranged_weapon].kind, "ranged")
            self.assertEqual(WEAPONS[spec.melee_weapon].kind, "melee")

    def test_ray_aabb_and_los(self) -> None:
        box = AABB.from_center(0.0, 1.0, 5.0, 2.0, 2.0, 2.0)
        d = yaw_pitch_to_dir(0.0, 0.0)
        t = ray_aabb_intersect((0.0, 1.0, 0.0), d, box, 20.0)
        self.assertIsNotNone(t)
        self.assertAlmostEqual(t, 4.0, places=4)
        self.assertFalse(has_line_of_sight((0.0, 1.0, 0.0), (0.0, 1.0, 10.0), [box]))
        self.assertTrue(has_line_of_sight((3.0, 1.0, 0.0), (3.0, 1.0, 10.0), [box]))

    def test_character_gravity_jump_and_step_ramp(self) -> None:
        body = BodyState(x=-26.0, y=1.5, z=-26.0)
        for _ in range(40):
            step_character_physics(body, 0.0, 0.0, False, 7.0, 8.5, PLAYER_RADIUS, PLAYER_HEIGHT, ARENA.colliders, 0.02)
        self.assertTrue(body.grounded)
        self.assertAlmostEqual(body.y, 0.0, places=3)

        # Jump
        step_character_physics(body, 0.0, 0.0, True, 7.0, 8.5, PLAYER_RADIUS, PLAYER_HEIGHT, ARENA.colliders, 0.02)
        self.assertFalse(body.grounded)
        self.assertGreater(body.vy, 7.0)

        # Walk up the south central stepped ramp (from z=-12 toward z=0 at x=0)
        ramp_body = BodyState(x=0.0, y=0.0, z=-12.5, grounded=True)
        for _ in range(120):
            step_character_physics(ramp_body, 0.0, 1.0, False, 7.4, 8.5, PLAYER_RADIUS, PLAYER_HEIGHT, ARENA.colliders, 0.02)
        self.assertGreater(ramp_body.y, 1.8)

    def test_knockback_and_ragdoll_lifecycle(self) -> None:
        body = BodyState(x=-26.0, y=0.0, z=-26.0, grounded=True)
        apply_knockback(body, 1.0, 0.0, 0.0, 12.0)
        step_character_physics(body, 0.0, 0.0, False, 0.0, 8.0, PLAYER_RADIUS, PLAYER_HEIGHT, ARENA.colliders, 0.03)
        self.assertGreater(body.x, -25.9)

        rag = RagdollBody.spawn(
            x=0.0, y=0.0, z=0.0, yaw=0.0,
            impulse_dir=(1.0, 0.2, 0.0), impulse_force=10.0,
            primary_rgb=(50, 120, 200), accent_rgb=(0, 220, 255), seed=42,
        )
        self.assertEqual(len(rag.parts), 6)
        for _ in range(100):
            rag.step(0.04, ARENA.colliders)
        self.assertTrue(rag.expired)
        for part in rag.parts:
            self.assertGreaterEqual(part.y, part.half_extent - 1e-4)


if __name__ == "__main__":
    unittest.main()
