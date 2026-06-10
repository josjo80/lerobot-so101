"""Try to wake motor 4's bootloader via DTR/RTS reset pulses + handshake hammer."""

import sys
import time

import serial

DEV = "/dev/cu.usbmodem5A460838981"
HS = bytes.fromhex("3166425641")  # "1fBVA"


def attempt(baud, dtr, rts, label):
    try:
        ser = serial.Serial()
        ser.port = DEV
        ser.baudrate = baud
        ser.timeout = 0
        ser.dtr = dtr
        ser.rts = rts
        ser.open()
    except Exception as e:
        print(f"  [{label}] open fail: {e}")
        return False
    # pulse the control lines to try to reset the MCU
    try:
        ser.dtr = not dtr; ser.rts = not rts
        time.sleep(0.05)
        ser.dtr = dtr; ser.rts = rts
    except Exception:
        pass
    ser.reset_input_buffer()
    t0 = time.time()
    seen = {}
    got = False
    while time.time() - t0 < 2.5:
        ser.write(HS)
        time.sleep(0.003)
        d = ser.read(64)
        for b in d:
            seen[b] = seen.get(b, 0) + 1
        if 0x06 in d:
            ser.write(b"\x01"); time.sleep(0.01); d2 = ser.read(64)
            print(f"  [{label}] ACK06! follow0x01->{d2.hex() if d2 else '(none)'}")
            if d2 and 0x0d in d2:
                print(f"  [{label}] *** HANDSHAKE CONFIRMED ***")
                got = True
                break
    ser.close()
    if not got:
        s = ", ".join(f"{k:02x}:{v}" for k, v in sorted(seen.items())) or "(nothing)"
        print(f"  [{label}] no handshake; bytes seen: {s}")
    return got


for baud in (500000, 1000000):
    for dtr, rts in ((True, True), (False, False), (True, False), (False, True)):
        if attempt(baud, dtr, rts, f"{baud} dtr={int(dtr)} rts={int(rts)}"):
            sys.exit(0)
print("no luck across combos")
