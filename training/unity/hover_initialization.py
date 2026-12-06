"""Conservative exploration for fresh V3/V4 actors; checkpoint loading follows this."""

import math

import torch
from mlagents.trainers.torch_entities.distributions import GaussianDistribution

V3_BEHAVIOR = "F450RecoveryV3"
INITIAL_ACTION_STD = 0.35


def initialize_hover_policy(policy, behavior_name):
    """Keep the full action range, but start near balanced thrust with smaller noise.

    This runs immediately after policy construction, BEFORE ML-Agents loads any
    checkpoint. Resuming therefore restores learned means, variance and normalization.
    The pinned trainer scales raw Gaussian samples by 1/3 before sending to Unity.
    """
    if behavior_name not in (V3_BEHAVIOR, "F450RecoveryV4"):
        return
    distributions = [m for m in policy.actor.modules() if isinstance(m, GaussianDistribution)]
    if len(distributions) != 1 or distributions[0].conditional_sigma:
        raise RuntimeError("Hover initialization requires the pinned independent Gaussian actor")
    distribution = distributions[0]
    if tuple(distribution.log_sigma.shape) != (1, 4):
        raise RuntimeError("Hover initialization requires four continuous motor outputs")
    with torch.no_grad():
        distribution.mu.weight.zero_()
        distribution.mu.bias.zero_()
        distribution.log_sigma.fill_(
            math.log(0.15 if behavior_name == "F450RecoveryV4" else INITIAL_ACTION_STD)
        )
