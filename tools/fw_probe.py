"""Comprehensively probe motor 4's current bootloader state."""

import sys
import time

import serial

DEV = sys.argv[1] if len(sys.argv) > 1 else "/dev/cu.usbmodem5A460838981"
HS = bytes.fromhex("3166425641")  # "1fBVA"


def listen(ser, t, label):
    ser.timeout = t
    data = ser.read(256)
    print(f"  [{label}] read {len(data)}: {data.hex() if data else '(none)'}")
    return data


def open_at(baud):
    s = serial.Serial(DEV, baud, timeout=0.3, write_timeout=1)
    s.reset_input_buffer(); s.reset_output_buffer()
    return s


print("=== 1) passive listen at 500000 (spontaneous bootloader output?) ===")
s = open_at(500000); listen(s, 2.0, "500k idle"); s.close()

print("=== 2) passive listen at 1000000 ===")
s = open_at(1000000); listen(s, 2.0, "1M idle"); s.close()

print("=== 3) repeated '1fBVA' at 500000 ===")
s = open_at(500000)
for i in range(8):
    s.write(HS); d = listen(s, 0.25, f"500k hs#{i}")
    if d: break
s.close()

print("=== 4) repeated '1fBVA' at 1000000 ===")
s = open_at(1000000)
for i in range(8):
    s.write(HS); d = listen(s, 0.25, f"1M hs#{i}")
    if d: break
s.close()

print("=== 5) enter-bootloader cmd to ID4 @1M (ff ff 04 02 08 f1), then hs @500k ===")
s = open_at(1000000)
s.write(bytes.fromhex("ffff040208f1")); listen(s, 0.3, "1M after 0x08")
s.close()
time.sleep(0.2)
s = open_at(500000)
for i in range(6):
    s.write(HS); d = listen(s, 0.25, f"500k hs after 0x08 #{i}")
    if d: break
s.close()

print("=== 6) broadcast enter-bootloader (ff ff fe 02 08 f7) @1M, then hs @500k ===")
s = open_at(1000000)
s.write(bytes.fromhex("fffffe0208f7")); listen(s, 0.3, "1M after bcast 0x08")
s.close()
time.sleep(0.2)
s = open_at(500000)
for i in range(6):
    s.write(HS); d = listen(s, 0.25, f"500k hs after bcast #{i}")
    if d: break
s.close()
print("done")
