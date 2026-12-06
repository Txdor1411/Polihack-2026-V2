"""Cronometrul bratului ridicat din drone_node.py.  python -m unittest test_drone_arm"""
import unittest

import config as C
from drone_node import ArmSignal


class ArmSignalTest(unittest.TestCase):
    def run_frames(self, frames, step):
        arms, fired, t = ArmSignal(), [], 100.0
        for up in frames:
            fired += [(round(t - 100.0, 2), tid) for tid in arms.update(t, {7: up})]
            t += step
        return arms, fired

    def test_fires_once_after_hold_at_pi_frame_rate(self):
        _, fired = self.run_frames([True] * 12, 0.25)            # ~4 cadre/s, ca pe Raspberry
        self.assertEqual(fired, [(1.0, 7)])

    def test_two_frames_far_apart_do_not_fire(self):
        _, fired = self.run_frames([True, False, False, False, False, True], 0.25)
        self.assertEqual(fired, [])

    def test_one_missed_frame_keeps_the_hold(self):
        _, fired = self.run_frames([True, True, False, True, True, True], 0.25)
        self.assertEqual(len(fired), 1)

    def test_needs_three_frames_even_when_slow(self):
        _, fired = self.run_frames([True, True], 0.6)            # 2 cadre, peste o secunda intre ele
        self.assertEqual(fired, [])

    def test_lowering_the_arm_allows_a_second_alert(self):
        frames = [True] * 6 + [False] * (int(C.ARM_GAP_S / 0.25) + 2) + [True] * 6
        _, fired = self.run_frames(frames, 0.25)
        self.assertEqual(len(fired), 2)

    def test_state_for_the_label(self):
        arms = ArmSignal()
        self.assertEqual(arms.state(7), "")
        arms.update(1.0, {7: True})
        self.assertEqual(arms.state(7), "hold")


if __name__ == "__main__":
    unittest.main()
