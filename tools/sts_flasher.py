"""Native pyserial flasher for Feetech STS3215 firmware 3.10.

Replays motor 6's verified-good flash byte-for-byte over plain pyserial (no Wine,
no PTY -> reliable blocking writes). Mirrors FD exactly: ONE open port, switch
baud 1_000_000 -> 500_000 (never close/reopen, which would pulse DTR/RTS and
disturb the bootloader).

Protocol (all verified against the successful capture):
  [@1M] enter-bootloader: ff ff <id> 02 08 <chk>   (healthy motor only)
  [switch to 500000]
  TX "1fBVA"            -> RX 06
  TX 0x01              -> RX 06
  TX block k (70B: [SEQ][255-SEQ][01][64 data][cksum2][06]) -> RX 06   (x263)
  last block ends 0x04 (EOT); motor reboots to 3.10.

Usage:
  python sts_flasher.py <dev> probe [id]
  python sts_flasher.py <dev> flash [id]     # id => trigger via 0x08 (healthy)
                                             # no id => catch power-up window (bricked)
"""

import pickle
import sys
import time

import serial

DEV = sys.argv[1] if len(sys.argv) > 1 else "/dev/cu.usbmodem5A460838981"
MODE = sys.argv[2] if len(sys.argv) > 2 else "probe"
TRIG_ID = int(sys.argv[3]) if len(sys.argv) > 3 else None
STREAM = pickle.load(open("/tmp/feetech/flash_stream.pkl", "rb"))
HS = b"1fBVA"
BLOCKS = STREAM["blocks"]


def read_for(ser, want, timeout):
    t = time.time()
    buf = b""
    while time.time() - t < timeout:
        d = ser.read(64)
        if d:
            buf += d
            if any(b in buf for b in want):
                return buf
    return buf


def main():
    triggered = TRIG_ID is not None

    if triggered:
        # HEALTHY motor: send the 0x08 enter-bootloader at 1M on a brief separate
        # port, then close. (Closing/reopening forces a fresh IOSSIOSPEED at 500k;
        # changing baud on an open macOS port is unreliable.)
        chk = (~((TRIG_ID + 0x02 + 0x08) & 0xFF)) & 0xFF
        t = serial.Serial(DEV, 1_000_000, timeout=0.2, write_timeout=2)
        t.write(bytes([0xFF, 0xFF, TRIG_ID, 0x02, 0x08, chk]))
        time.sleep(0.05)
        t.close()
        print(f"triggered id {TRIG_ID} into bootloader")
        time.sleep(0.1)

    ser = serial.Serial()
    ser.port = DEV
    ser.baudrate = 500_000
    ser.timeout = 0
    ser.write_timeout = 2
    ser.open()

    # sync handshake: hammer until a clean 0x06. A freshly-triggered motor answers
    # within a few tries; a bricked motor needs many to catch its power-up window.
    synced = False
    tries = 2000 if triggered else 5000
    for i in range(tries):
        ser.write(HS)
        r = read_for(ser, b"\x06", 0.01)
        if r and r[-1] == 0x06 and len(r) <= 2:
            print(f"sync ok (try {i+1}), resp={r.hex()}")
            synced = True
            break
    if not synced:
        print("NO SYNC"); ser.close(); return

    # 0x01 -> 06
    ser.write(b"\x01")
    r = read_for(ser, b"\x06", 0.1)
    print(f"after 0x01: {r.hex() or '(none)'}")

    if MODE == "probe":
        print("probe only."); ser.close(); return

    t0 = time.time()
    for idx, blk in enumerate(BLOCKS):
        ok = False
        for _ in range(8):
            ser.write(blk)
            r = read_for(ser, b"\x06\x15", 0.6)
            if 0x06 in r:
                ok = True
                break
            # NAK/none -> resend same block
        if not ok:
            print(f"BLOCK {idx} FAILED (last {r.hex()}) -- aborting")
            ser.close(); return
        if idx % 40 == 0 or idx >= len(BLOCKS) - 2:
            print(f"  block {idx+1}/{len(BLOCKS)} ok ({time.time()-t0:.1f}s)")
    print(f"FLASH DONE in {time.time()-t0:.1f}s -> motor reboots to 3.10")
    ser.close()


if __name__ == "__main__":
    main()
