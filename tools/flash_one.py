"""Diagnostic: wake motor 4 bootloader, replicate FD's handshake, send the exact
captured block 1 over direct pyserial, and report the response.

If we get 0x06 (ACK) we know direct serial fixes the corruption and the block
format is right -- then we can build the full flasher.
"""

import time
import serial

DEV = "/dev/cu.usbmodem5A460838981"
HS = bytes.fromhex("3166425641")  # "1fBVA"
CAP_BLOCK1 = bytes.fromhex(
    "01fe01b9763d02791535eba324ae34bbe890d39f7f0a29ff25244db8121f9e"
    "af778f47f34df591f7441208d0a248094d626e6a63726fdeaec5aaf8d4c5b7"
    "ee0bf401082f1606"
)


def main():
    ser = serial.Serial()
    ser.port = DEV
    ser.baudrate = 500000
    ser.timeout = 0
    ser.dtr = True
    ser.rts = True
    ser.open()
    # reset pulse to wake the bootloader
    ser.dtr = False; ser.rts = False; time.sleep(0.05)
    ser.dtr = True; ser.rts = True
    ser.reset_input_buffer()

    # sync: hammer handshake until we see an ACK(06) or NAK(15) = ready
    synced = False
    for i in range(200):
        ser.write(HS)
        time.sleep(0.004)
        d = ser.read(64)
        if d and (0x06 in d or 0x15 in d):
            print(f"sync after {i+1} tries: {d.hex()}")
            synced = True
            break
    if not synced:
        print("could not sync to bootloader"); ser.close(); return

    # FD's handshake continuation: 0x01 -> expect 0d
    ser.reset_input_buffer()
    ser.write(b"\x01")
    time.sleep(0.02)
    print("after 0x01:", (ser.read(64).hex() or "(none)"))

    # send block 1 verbatim
    ser.reset_input_buffer()
    ser.write(CAP_BLOCK1)
    time.sleep(0.05)
    resp = ser.read(64)
    print(f"block1 ({len(CAP_BLOCK1)}B) response: {resp.hex() if resp else '(none)'}  "
          f"-> {'ACK :)' if resp and 0x06 in resp else 'NAK/none'}")
    ser.close()


if __name__ == "__main__":
    main()
