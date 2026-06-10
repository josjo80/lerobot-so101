"""Hammer the bootloader handshake to catch a motor's power-up listen window.

Run this, then power-cycle the arm. If the bootloader answers the handshake
during its boot window, we print it and hold the connection so we can flash.
"""

import sys
import time

import serial

DEV = sys.argv[1] if len(sys.argv) > 1 else "/dev/cu.usbmodem5A460838981"
BAUD = int(sys.argv[2]) if len(sys.argv) > 2 else 500000
SECONDS = int(sys.argv[3]) if len(sys.argv) > 3 else 30
HS = bytes.fromhex("3166425641")  # "1fBVA"

ser = serial.Serial(DEV, BAUD, timeout=0, write_timeout=1)
time.sleep(0.2)
ser.reset_input_buffer()
ser.read(64)  # discard any port-open noise
print(f"hammering '1fBVA' @ {BAUD} on {DEV} for {SECONDS}s -- POWER-CYCLE THE ARM NOW")
sys.stdout.flush()

t0 = time.time()
n = 0
hit = False
seen = {}
while time.time() - t0 < SECONDS:
    ser.write(HS)
    n += 1
    time.sleep(0.003)
    d = ser.read(64)
    if d:
        for b in d:
            seen[b] = seen.get(b, 0) + 1
        if 0x06 in d:  # real ACK
            print(f"\n*** ACK 06 after {n} tries (t={time.time()-t0:.1f}s): {d.hex()} ***")
            ser.write(b"\x01")
            time.sleep(0.01)
            d2 = ser.read(64)
            print(f"    after 0x01: {d2.hex() if d2 else '(none)'}  (expect 0d)")
            if d2 and 0x0d in d2:
                hit = True
                break

if hit:
    print("HANDSHAKE CONFIRMED (06 then 0d) -- bootloader is listening.")
else:
    print(f"\nno valid handshake in {SECONDS}s ({n} sent). bytes seen: "
          + ", ".join(f"{k:02x}:{v}" for k, v in sorted(seen.items())))
ser.close()
