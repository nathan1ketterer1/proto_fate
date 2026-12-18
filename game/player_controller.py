"""First-person local player controller with AZERTY+QWERTY support, recoil, and prediction."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from ursina import camera, held_keys, mouse

from core.config import PLAYER_CLASSES, PLAYER_EYE_HEIGHT, PLAYER_HEIGHT, PLAYER_RADIUS, WEAPONS
from core.map_data import ARENA
from core.math_utils import clamp, lerp
from core.physics import BodyState, step_character_physics


@dataclass
class LocalInputPacket:
    mx: float
    mz: float
    yaw: float
    pitch: float
    jump: bool
    sprint: bool
    fire: bool
    melee: bool
    reload_req: bool
    slot: int


class LocalPlayerController:
    """Manages local FPS camera, AZERTY/QWERTY controls, recoil, and client prediction."""

    def __init__(self, class_id: str = "avant_garde", sensitivity: float = 1.0, fov: float = 85.0) -> None:
        self.class_id = class_id if class_id in PLAYER_CLASSES else "avant_garde"
        self.sensitivity = sensitivity
        self.fov = fov

        self.body = BodyState(x=0.0, y=0.5, z=-24.0, yaw=0.0, pitch=0.0, grounded=True)
        self.active_slot = 0
        self.recoil_pitch = 0.0
        self.recoil_yaw = 0.0
        self.crosshair_spread = 0.0
        self._step_timer = 0.0
        self._was_grounded = True
        self.controls_enabled = False
        self._has_server_pose = False

    def set_controls_enabled(self, enabled: bool) -> None:
        self.controls_enabled = enabled
        mouse.locked = enabled
        mouse.visible = not enabled

    def apply_settings(self, sensitivity: float, fov: float) -> None:
        self.sensitivity = sensitivity
        self.fov = fov
        camera.fov = fov

    def add_recoil(self, pitch_kick: float, yaw_kick: float) -> None:
        self.recoil_pitch = clamp(self.recoil_pitch + pitch_kick, 0.0, 14.0)
        self.recoil_yaw = clamp(
            self.recoil_yaw + random.uniform(-yaw_kick, yaw_kick),
            -6.0,
            6.0,
        )
        self.crosshair_spread = min(1.0, self.crosshair_spread + 0.35)

    def handle_scroll_or_key(self, key: str) -> None:
        if not self.controls_enabled:
            return
        if key == "1":
            self.active_slot = 0
        elif key == "2":
            self.active_slot = 1
        elif key in ("scroll up", "scroll down"):
            self.active_slot = 1 - self.active_slot

    def reconcile_with_server(
        self,
        sx: float,
        sy: float,
        sz: float,
        svx: float,
        svz: float,
        alive: bool,
    ) -> None:
        if not alive:
            self._has_server_pose = False
            self.body.x, self.body.y, self.body.z = sx, sy, sz
            return
        if not self._has_server_pose:
            self._has_server_pose = True
            self.body.x, self.body.y, self.body.z = sx, sy, sz
            return
        err = math.sqrt((sx - self.body.x) ** 2 + (sy - self.body.y) ** 2 + (sz - self.body.z) ** 2)
        if err > 2.6:
            self.body.x, self.body.y, self.body.z = sx, sy, sz
        elif err > 0.14:
            self.body.x = lerp(self.body.x, sx, 0.28)
            self.body.y = lerp(self.body.y, sy, 0.28)
            self.body.z = lerp(self.body.z, sz, 0.28)

    def update(self, alive: bool, dt: float, audio=None) -> LocalInputPacket:
        dt = clamp(dt, 0.0, 0.05)

        # Recover recoil smoothly
        self.recoil_pitch = lerp(self.recoil_pitch, 0.0, 10.5 * dt)
        self.recoil_yaw = lerp(self.recoil_yaw, 0.0, 10.5 * dt)
        self.crosshair_spread = max(0.0, self.crosshair_spread - 2.4 * dt)

        mx = 0.0
        mz = 0.0
        jump = False
        sprint = False
        fire = False
        melee = False
        reload_req = False

        if self.controls_enabled and alive:
            # Mouse look
            sens = 44.0 * self.sensitivity
            self.body.yaw += mouse.velocity[0] * sens
            self.body.pitch = clamp(self.body.pitch - mouse.velocity[1] * sens, -84.0, 84.0)

            # Support both AZERTY (Z/Q/S/D) and QWERTY (W/A/S/D) + arrow keys
            fwd = bool(held_keys["w"] or held_keys["z"] or held_keys["up arrow"])
            back = bool(held_keys["s"] or held_keys["down arrow"])
            left = bool(held_keys["a"] or held_keys["q"] or held_keys["left arrow"])
            right = bool(held_keys["d"] or held_keys["right arrow"])

            mz = (1.0 if fwd else 0.0) - (1.0 if back else 0.0)
            mx = (1.0 if right else 0.0) - (1.0 if left else 0.0)
            sprint = bool(held_keys["shift"] or held_keys["left shift"]) and mz > 0.1
            jump = bool(held_keys["space"])
            fire = bool(held_keys["left mouse"])
            melee = bool(held_keys["right mouse"] or held_keys["f"] or held_keys["v"])
            reload_req = bool(held_keys["r"])

            cls_spec = PLAYER_CLASSES[self.class_id]
            yaw_rad = math.radians(self.body.yaw)
            fwd_x, fwd_z = math.sin(yaw_rad), math.cos(yaw_rad)
            right_x, right_z = math.cos(yaw_rad), -math.sin(yaw_rad)
            wish_dx = fwd_x * mz + right_x * mx
            wish_dz = fwd_z * mz + right_z * mx
            speed = cls_spec.move_speed * (cls_spec.sprint_mult if sprint else 1.0)

            was_grounded = self.body.grounded
            step_character_physics(
                body=self.body,
                wish_dx=wish_dx,
                wish_dz=wish_dz,
                jump_pressed=jump,
                speed=speed,
                jump_speed=cls_spec.jump_speed,
                radius=PLAYER_RADIUS,
                height=PLAYER_HEIGHT,
                colliders=ARENA.colliders,
                dt=dt,
            )

            if audio is not None:
                if was_grounded and not self.body.grounded and jump:
                    audio.play_sfx("jump", volume_scale=0.65)
                horiz = math.hypot(self.body.vx, self.body.vz)
                if self.body.grounded and horiz > 1.2:
                    self._step_timer -= dt * (1.35 if sprint else 1.0)
                    if self._step_timer <= 0.0:
                        audio.play_sfx("step", volume_scale=0.35, min_interval=0.22)
                        self._step_timer = 0.36

        # Update camera transform
        camera.fov = self.fov
        if alive:
            camera.position = (self.body.x, self.body.y + PLAYER_EYE_HEIGHT, self.body.z)
            camera.rotation_y = self.body.yaw + self.recoil_yaw
            camera.rotation_x = clamp(self.body.pitch - self.recoil_pitch, -88.0, 88.0)
            camera.rotation_z = 0.0
        else:
            # Elevated death camera looking down at ragdoll
            camera.position = (self.body.x, self.body.y + 4.2, self.body.z - 3.8)
            camera.rotation_x = 34.0
            camera.rotation_y = 0.0
            camera.rotation_z = 0.0

        return LocalInputPacket(
            mx=mx,
            mz=mz,
            yaw=self.body.yaw + self.recoil_yaw,
            pitch=clamp(self.body.pitch - self.recoil_pitch, -86.0, 86.0),
            jump=jump,
            sprint=sprint,
            fire=fire,
            melee=melee,
            reload_req=reload_req,
            slot=self.active_slot,
        )
