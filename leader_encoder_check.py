"""Reset leader homing offsets to 0, then sample raw encoder positions while the
user moves each joint. Reports the span per joint to confirm encoder health."""

import time
import scservo_sdk as scs

DEV = "/dev/cu.usbmodem5A460838981"
ADDR_HOMING = 31
ADDR_LOCK = 55
ADDR_POS = 56
NAMES = {1: "shoulder_pan", 2: "shoulder_lift", 3: "elbow_flex",
         4: "wrist_flex", 5: "wrist_roll", 6: "gripper"}

port = scs.PortHandler(DEV); port.openPort(); port.setBaudRate(1000000)
pk = scs.PacketHandler(0)

# reset homing offsets to 0 (EEPROM: unlock, write, leave unlocked for recal)
for i in NAMES:
    pk.write1ByteTxRx(port, i, ADDR_LOCK, 0)
    pk.write2ByteTxRx(port, i, ADDR_HOMING, 0)
print("homing offsets reset to 0. Now MOVE EVERY JOINT through its full range...")

span = {i: [None, None] for i in NAMES}
t0 = time.time()
while time.time() - t0 < 25:
    for i in NAMES:
        v, comm, e = pk.read2ByteTxRx(port, i, ADDR_POS)
        if comm == scs.COMM_SUCCESS and e == 0:
            lo, hi = span[i]
            span[i] = [v if lo is None else min(lo, v), v if hi is None else max(hi, v)]
    time.sleep(0.02)
port.closePort()

print("\nraw encoder span per joint over 25s:")
for i in NAMES:
    lo, hi = span[i]
    rng = (hi - lo) if lo is not None else 0
    flag = "  <-- DID NOT MOVE / stuck" if rng < 100 else "  ok"
    print(f"  id{i} {NAMES[i]:13s} min{lo} max{hi} span{rng}{flag}")
