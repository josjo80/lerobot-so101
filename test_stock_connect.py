"""Verify stock lerobot (workaround reverted) connects to both arms and sync-reads.

This exercises the code paths that the workaround patched: _assert_same_firmware
(now passes -- uniform 3.10) and sync_read (now works -- no sequential fallback).
"""

from lerobot.robots.so101_follower import SO101Follower, SO101FollowerConfig
from lerobot.teleoperators.so101_leader import SO101Leader, SO101LeaderConfig

FOLLOWER_PORT = "/dev/cu.usbmodem5A460828931"
LEADER_PORT = "/dev/cu.usbmodem5A460838981"


def check_follower():
    robot = SO101Follower(SO101FollowerConfig(port=FOLLOWER_PORT, id="my_awesome_follower_arm"))
    robot.connect(calibrate=False)  # runs handshake + _assert_same_firmware + configure
    pos = robot.bus.sync_read("Present_Position", normalize=False)
    print("FOLLOWER connected OK; Present_Position:", pos)
    robot.disconnect()


def check_leader():
    teleop = SO101Leader(SO101LeaderConfig(port=LEADER_PORT, id="my_awesome_leader_arm"))
    teleop.connect(calibrate=False)
    pos = teleop.bus.sync_read("Present_Position", normalize=False)
    print("LEADER connected OK; Present_Position:", pos)
    teleop.disconnect()


if __name__ == "__main__":
    check_follower()
    check_leader()
    print("\nSTOCK LEROBOT OK on both arms (no firmware-mismatch error, sync_read works).")
