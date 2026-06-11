"""Guided calibration for an SO-101 arm (leader or follower).

Robust, terminal-friendly replacement for `lerobot-calibrate`:
  * no cursor redraw (plain scrolling output),
  * timed sweep windows (no fiddly keypress timing),
  * a sanity check right after homing so a stuck/unmoved joint is obvious,
  * re-sweeps only the joints that still need it.

You still move the arm BY HAND (it can't move itself). Uses lerobot's own
homing + save, so the resulting calibration file is standard.

Usage:
  python tools/guided_calibrate.py leader
  python tools/guided_calibrate.py follower
"""

import sys
import time

from lerobot.motors import MotorCalibration
from lerobot.motors.feetech import OperatingMode

ARMS = {
    "leader": ("/dev/cu.usbmodem5A460838981", "my_awesome_leader_arm"),
    "follower": ("/dev/cu.usbmodem5A460828931", "my_awesome_follower_arm"),
}
MIN_SPAN = 500  # encoder counts a joint must sweep to count as calibrated

arm = sys.argv[1] if len(sys.argv) > 1 else "leader"
port, cal_id = ARMS[arm]

if arm == "leader":
    from lerobot.teleoperators.so101_leader import SO101Leader, SO101LeaderConfig
    dev = SO101Leader(SO101LeaderConfig(port=port, id=cal_id))
else:
    from lerobot.robots.so101_follower import SO101Follower, SO101FollowerConfig
    dev = SO101Follower(SO101FollowerConfig(port=port, id=cal_id))

bus = dev.bus
bus.connect()
bus.disable_torque()
for m in bus.motors:
    bus.write("Operating_Mode", m, OperatingMode.POSITION.value)
motors = list(bus.motors)
print(f"\nConnected to {arm} ({cal_id}). Torque is OFF — the arm moves freely.\n")


def read():
    return bus.sync_read("Present_Position", motors, normalize=False)


# --- Step 1: homing ---
input("STEP 1: move EVERY joint to the MIDDLE of its travel, then press ENTER... ")
homing_offsets = bus.set_half_turn_homings()
print("Homing set. Center positions:", read())

# --- Sanity: confirm reads change when you move ---
print("\nSANITY CHECK: gently wiggle any joint for 4 seconds...")
a = read()
time.sleep(4)
b = read()
moved = [m for m in motors if abs(a[m] - b[m]) > 20]
if not moved:
    print("\n⚠️  No joint reading changed while you moved it. Position reads look stuck.")
    print("   Aborting so we don't save a bad calibration. Tell Claude this happened.")
    bus.disconnect()
    sys.exit(1)
print(f"OK — reads respond (saw movement on: {', '.join(moved)}).")


# --- Step 2: timed range sweep ---
def sweep(seconds, watch, mins, maxes):
    t0 = time.time()
    last = 0
    while time.time() - t0 < seconds:
        pos = read()
        for m in watch:
            mins[m] = min(mins[m], pos[m])
            maxes[m] = max(maxes[m], pos[m])
        if time.time() - last >= 3:
            last = time.time()
            status = "  ".join(
                f"{m.split('_')[0]}:{maxes[m]-mins[m]}{'✓' if maxes[m]-mins[m]>=MIN_SPAN else ''}"
                for m in watch
            )
            print(f"  [{int(seconds-(time.time()-t0)):2d}s left] spans  {status}")
        time.sleep(0.02)
    return mins, maxes


start = read()
mins, maxes = dict(start), dict(start)
print(f"\nSTEP 2: sweep ALL joints to BOTH extremes. Recording for 40s — GO!\n")
mins, maxes = sweep(40, motors, mins, maxes)

for _ in range(4):
    need = [m for m in motors if maxes[m] - mins[m] < MIN_SPAN]
    if not need:
        break
    print(f"\nThese joints still need a full sweep: {', '.join(need)}")
    print("Recording those for 20 more seconds — GO!\n")
    mins, maxes = sweep(20, need, mins, maxes)

need = [m for m in motors if maxes[m] - mins[m] < MIN_SPAN]
if need:
    print(f"\n⚠️  Still under-swept: {need}. Saving anyway with what we have.")

# --- Save ---
dev.calibration = {
    m: MotorCalibration(id=bus.motors[m].id, drive_mode=0,
                        homing_offset=homing_offsets[m],
                        range_min=mins[m], range_max=maxes[m])
    for m in motors
}
bus.write_calibration(dev.calibration)
dev._save_calibration()
bus.disconnect()
print(f"\n✅ Calibration saved to {dev.calibration_fpath}\n")
for m in motors:
    print(f"  {m:<15} homing {homing_offsets[m]:>6}  range {mins[m]}–{maxes[m]}  span {maxes[m]-mins[m]}")
