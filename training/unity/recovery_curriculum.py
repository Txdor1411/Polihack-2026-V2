"""V4 advances on measured flight quality, independently of PPO reward scale."""

import logging
from collections import deque

import numpy as np
from mlagents.trainers.environment_parameter_manager import EnvironmentParameterManager
from mlagents.trainers.settings import ConstantSettings

BEHAVIOR = "F450RecoveryV4"
PARAMETER = "recovery_stage"
LESSONS = [
    "Quiet hover",
    "Brake vertical motion",
    "Small pushes",
    "Tilt and position recovery",
    "Large attitude recovery",
    "Full orientation drops",
]
logger = logging.getLogger(__name__)


def episode_quality(observations, survived, sample_count, stage):
    """Last five seconds must be quiet after surviving the complete challenge."""
    minimum = (20 if stage < 2 else 30) * 25 - 3
    if not survived or sample_count < minimum or len(observations) < 125:
        return False
    obs = np.asarray(observations)[-125:]
    if not np.isfinite(obs).all():
        return False
    error, velocity, up, omega = obs[:, :3] * 5, obs[:, 3:6] * 5, obs[:, 6:9], obs[:, 9:12] * 10
    distance, speed = np.linalg.norm(error, axis=1), np.linalg.norm(velocity, axis=1)
    altitude_error = np.sum(error * up, axis=1)
    heading = np.degrees(
        np.arccos(np.clip(obs[:, 18] / np.sqrt(np.maximum(1e-8, 1 - up[:, 2] ** 2)), -1, 1))
    )
    return bool(
        np.max(distance) <= 0.35
        and np.mean((distance <= 0.25) & (speed <= 0.25)) >= 0.8
        and np.sqrt(np.mean(speed**2)) <= 0.20
        and np.ptp(altitude_error) <= 0.25
        and np.min(up[:, 1]) >= np.cos(np.radians(12))
        and np.mean(heading) <= 10
        and np.sqrt(np.mean(np.sum(omega**2, axis=1))) <= 0.35
    )


class SkillTracker:
    def __init__(self):
        self.stage = 0
        self.recent = deque(maxlen=40)
        self.pending = {}
        self.stage_start = None
        self.last_warning = -1
        self.stalled = False

    def reset(self, stage, step=None):
        self.stage = stage
        self.recent.clear()
        self.pending.clear()
        self.stage_start = step
        self.last_warning = -1
        self.stalled = False

    def observe(self, trajectory):
        tail, count = self.pending.get(trajectory.agent_id, (deque(maxlen=125), 0))
        for experience in trajectory.steps:
            obs = experience.obs[0]
            if obs.shape != (23,):
                raise RuntimeError("V4 requires exactly 23 observations")
            tail.append(obs.copy())
            count += 1
        if trajectory.done_reached:
            tail.append(trajectory.next_obs[0].copy())
            result = episode_quality(tail, trajectory.interrupted, count, self.stage)
            self.recent.append(float(result))
            self.pending.pop(trajectory.agent_id, None)
            return result
        self.pending[trajectory.agent_id] = (tail, count)
        return None

    def progress(self, step):
        if self.stage_start is None:
            self.stage_start = step
        self.stalled = step - self.stage_start >= 200_000 and self.stage < len(LESSONS) - 1
        if self.stalled and (self.last_warning < 0 or step - self.last_warning >= 50_000):
            logger.warning(
                "V4 curriculum stalled in '%s': %d/40 recent trials, %.0f%% pass. "
                "Inspect flight metrics; step count is not skill completion.",
                LESSONS[self.stage],
                len(self.recent),
                100 * self.rate,
            )
            self.last_warning = step

    @property
    def rate(self):
        return float(np.mean(self.recent)) if self.recent else 0.0

    def status(self):
        return {
            "lesson": LESSONS[self.stage],
            "lessonIndex": self.stage,
            "lessonCount": len(LESSONS),
            "skillPassRate": self.rate,
            "skillEpisodes": len(self.recent),
            "curriculumStalled": self.stalled,
        }


tracker = SkillTracker()


class RecoveryParameterManager(EnvironmentParameterManager):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if PARAMETER in self._dict_settings:
            tracker.reset(self.get_current_lesson_number()[PARAMETER])

    def get_current_samplers(self):
        samplers = super().get_current_samplers()
        if PARAMETER in self._dict_settings:
            samplers["v4_wrapper"] = ConstantSettings(value=4.0)
        return samplers

    def update_lessons(self, trainer_steps, trainer_max_steps, trainer_reward_buffer):
        if PARAMETER not in self._dict_settings:
            return super().update_lessons(trainer_steps, trainer_max_steps, trainer_reward_buffer)
        step = trainer_steps.get(BEHAVIOR, 0)
        tracker.progress(step)
        metrics = dict(trainer_reward_buffer)
        metrics[BEHAVIOR] = list(tracker.recent)
        # The built-in manager persists the lesson in ML-Agents' training_status.json.
        # Only its advancement input changes; PPO still receives the actual task reward.
        updated, reset = super().update_lessons(trainer_steps, trainer_max_steps, metrics)
        if updated:
            tracker.reset(self.get_current_lesson_number()[PARAMETER], step)
        return updated, reset
