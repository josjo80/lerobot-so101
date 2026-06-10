"""Inference smoke-test for SmolVLA on this Mac (CPU).

Loads lerobot/smolvla_base, builds an observation from the REAL follower arm's
joint state + placeholder camera images + a task prompt, and runs select_action.
Proves the VLA produces correctly-shaped actions on this hardware. (Actions are
NOT executed on the arm -- the base model isn't finetuned for this setup.)
"""

import time
import warnings
import logging

warnings.filterwarnings("ignore")
logging.disable(logging.WARNING)

import torch

from lerobot.configs.policies import PreTrainedConfig
from lerobot.policies.factory import make_pre_post_processors
from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy
from lerobot.robots.so101_follower import SO101Follower, SO101FollowerConfig

FOLLOWER_PORT = "/dev/cu.usbmodem5A460828931"
TASK = "pick up the cube and place it in the box"


def main():
    print("loading smolvla_base on CPU...")
    cfg = PreTrainedConfig.from_pretrained("lerobot/smolvla_base")
    cfg.device = "cpu"
    policy = SmolVLAPolicy.from_pretrained("lerobot/smolvla_base", config=cfg)
    policy.eval()
    preprocessor, postprocessor = make_pre_post_processors(
        cfg,
        pretrained_path="lerobot/smolvla_base",
        preprocessor_overrides={"device_processor": {"device": "cpu"}},
    )

    # real robot state
    robot = SO101Follower(SO101FollowerConfig(port=FOLLOWER_PORT, id="my_awesome_follower_arm"))
    robot.connect(calibrate=False)
    pos = robot.bus.sync_read("Present_Position", normalize=False)
    robot.disconnect()
    state = torch.tensor([float(pos[m]) for m in pos], dtype=torch.float32).unsqueeze(0)
    print("follower state:", state.tolist())

    img = torch.rand(1, 3, 256, 256)  # placeholder (no real cameras wired for this test)
    batch = {
        "observation.state": state,
        "observation.images.camera1": img,
        "observation.images.camera2": img.clone(),
        "observation.images.camera3": img.clone(),
        "task": [TASK],
    }

    print(f"running inference (task: {TASK!r})...")
    with torch.no_grad():
        t0 = time.time()
        processed = preprocessor(batch)
        raw_action = policy.select_action(processed)
        action = postprocessor(raw_action)
        dt = time.time() - t0
    print(f"action shape: {tuple(action.shape)}  dtype {action.dtype}")
    print(f"predicted action (6 joints): {[round(x, 2) for x in action.squeeze().tolist()]}")
    print(f"inference time: {dt:.1f}s on CPU")
    print("\nSmolVLA inference WORKS on this Mac.")


if __name__ == "__main__":
    main()
