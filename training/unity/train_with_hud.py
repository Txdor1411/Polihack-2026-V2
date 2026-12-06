"""Run the pinned ML-Agents PPO trainer and publish its progress to the Unity HUD."""

import json
import logging
import os
import time
from pathlib import Path

from mlagents.plugins import all_trainer_types
from mlagents.trainers.buffer import AgentBuffer
from mlagents.trainers.learn import parse_command_line, run_cli
from mlagents.trainers.ppo.trainer import PPOTrainer

from hover_initialization import initialize_hover_policy
from recovery_curriculum import BEHAVIOR as V4_BEHAVIOR
from recovery_curriculum import RecoveryParameterManager, tracker

logger = logging.getLogger(__name__)


class EpochBuffer(AgentBuffer):
    """ML-Agents 1.1.0 shuffles the rollout once at the start of each PPO epoch."""

    def __init__(self, on_epoch):
        super().__init__()
        self.on_epoch = on_epoch

    def shuffle(self, sequence_length, key_list=None):
        super().shuffle(sequence_length, key_list)
        self.on_epoch()


class VisiblePPO(PPOTrainer):
    def create_policy(self, parsed_behavior_id, behavior_spec):
        policy = super().create_policy(parsed_behavior_id, behavior_spec)
        initialize_hover_policy(policy, parsed_behavior_id.brain_name)
        return policy

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.updates = 0
        self.epoch = 0
        self.snapshot = Path(os.environ["HOVER_TRAINING_STATUS"])
        self.write_failed = False
        self.v4 = self.brain_name == V4_BEHAVIOR
        self.update_buffer = EpochBuffer(self.begin_epoch)

    def add_policy(self, parsed_behavior_id, policy):
        super().add_policy(parsed_behavior_id, policy)
        self.publish()

    def publish(self, optimizing=False):
        status = {
            "step": int(self.get_step),
            "goal": int(self.get_max_steps),
            "updates": self.updates,
            "epoch": self.epoch,
            "epochsPerUpdate": self.hyperparameters.num_epoch,
            "optimizing": optimizing,
        }
        if self.v4:
            status.update(tracker.status())
        temp = self.snapshot.with_suffix(".tmp")
        try:
            temp.write_text(json.dumps(status), encoding="utf-8")
            # Windows readers can briefly hold the shared progress file open.
            for attempt in range(5):
                try:
                    temp.replace(self.snapshot)
                    break
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(0.005 * (attempt + 1))
            self.write_failed = False
        except OSError as error:
            if not self.write_failed:
                logger.warning("Could not publish Unity HUD progress: %s", error)
            self.write_failed = True

    def begin_epoch(self):
        self.epoch += 1
        self.publish(optimizing=True)

    def _process_trajectory(self, trajectory):
        if self.v4:
            passed = tracker.observe(trajectory)
            if passed is not None:
                self.stats_reporter.add_stat("V4/Skill episode passed", float(passed))
                self.stats_reporter.add_stat("V4/Recent skill pass rate", tracker.rate)
        super()._process_trajectory(trajectory)
        self.publish()

    def _update_policy(self):
        self.epoch = 0
        updated = super()._update_policy()
        if updated:
            self.updates += 1
        self.publish()
        return updated


if __name__ == "__main__":
    options = parse_command_line()
    status_dir = Path(options.checkpoint_settings.results_dir) / options.checkpoint_settings.run_id
    # ML-Agents owns creation of the run directory and rejects existing runs.
    status_dir.parent.mkdir(parents=True, exist_ok=True)
    snapshot = status_dir.resolve() / "hud.json"
    if options.env_settings.env_path is None:
        # A running Editor cannot inherit the trainer's environment.
        snapshot = Path(__file__).resolve().parents[2] / "artifacts/unity/editor-hud.json"
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        snapshot.unlink(missing_ok=True)
    os.environ["HOVER_TRAINING_STATUS"] = str(snapshot)
    all_trainer_types["ppo"] = VisiblePPO
    if V4_BEHAVIOR in options.behaviors:
        from mlagents.trainers import learn

        learn.EnvironmentParameterManager = RecoveryParameterManager
    run_cli(options)
    if V4_BEHAVIOR in options.behaviors and tracker.stage < 5:
        logger.warning(
            "V4 stopped in lesson %d/6 (%s). Recovery curriculum is NOT complete.",
            tracker.stage + 1,
            tracker.status()["lesson"],
        )
