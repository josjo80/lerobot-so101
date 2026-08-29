"""Disable torque on the leader, then sample positions while the user moves it."""
import time
import scservo_sdk as scs

DEV = "/dev/cu.usbmodem5A460838981"
ADDR_TORQUE = 40
ADDR_POS = 56
NAMES = {1: "shoulder_pan", 2: "shoulder_lift", 3: "elbow_flex",
         4: "wrist_flex", 5: "wrist_roll", 6: "gripper"}

port = scs.PortHandler(DEV); port.openPort(); port.setBaudRate(1000000)
pk = scs.PacketHandler(0)

print("torque state before:")
for i in NAMES:
    v, c, e = pk.read1ByteTxRx(port, i, ADDR_TORQUE)
    print(f"  id{i} {NAMES[i]:13s} torque={v if c == scs.COMM_SUCCESS else '?'}")

for i in NAMES:
    pk.write1ByteTxRx(port, i, ADDR_TORQUE, 0)  # disable torque
print("\ntorque disabled -> arm should be hand-movable. MOVE EVERY JOINT NOW (20s)...")

span = {i: [None, None] for i in NAMES}
t0 = time.time()
while time.time() - t0 < 20:
    for i in NAMES:
        v, c, e = pk.read2ByteTxRx(port, i, ADDR_POS)
        if c == scs.COMM_SUCCESS and e == 0:
            lo, hi = span[i]
            span[i] = [v if lo is None else min(lo, v), v if hi is None else max(hi, v)]
    time.sleep(0.02)
port.closePort()

print("\nraw encoder span per joint:")
for i in NAMES:
    lo, hi = span[i]
    rng = (hi - lo) if lo is not None else 0
    flag = "  <-- STILL STUCK" if rng < 100 else "  ok (moves)"
    print(f"  id{i} {NAMES[i]:13s} min{lo} max{hi} span{rng}{flag}")
