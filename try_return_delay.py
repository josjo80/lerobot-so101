"""Test whether raising Return_Delay_Time fixes mixed-firmware sync read.

SAFE & REVERSIBLE: only writes EEPROM addr 7 (Return_Delay). Restores at end
unless --keep is passed. Records originals first.
"""

import sys
import scservo_sdk as scs

BAUD = 1_000_000
IDS = [1, 2, 3, 4, 5, 6]
ADDR_PP = 56
LEN_PP = 2
ADDR_RETURN_DELAY = 7
ADDR_LOCK = 55


def sync_ok(port, packet, n=20):
    ok = 0
    for _ in range(n):
        g = scs.GroupSyncRead(port, packet, ADDR_PP, LEN_PP)
        for i in IDS:
            g.addParam(i)
        comm = g.txRxPacket()
        if comm == scs.COMM_SUCCESS and all(g.isAvailable(i, ADDR_PP, LEN_PP) for i in IDS):
            ok += 1
    return ok, n


def w1(packet, port, id_, addr, val):
    return packet.write1ByteTxRx(port, id_, addr, val)


def run(port_name, keep):
    print(f"\n=== {port_name} ===")
    port = scs.PortHandler(port_name)
    if not port.openPort() or not port.setBaudRate(BAUD):
        print("  open/baud failed"); return
    packet = scs.PacketHandler(0)
    try:
        ok, n = sync_ok(port, packet)
        print(f"  baseline sync read: {ok}/{n}")

        orig = {}
        for i in IDS:
            v, comm, err = packet.read1ByteTxRx(port, i, ADDR_RETURN_DELAY)
            orig[i] = v if comm == scs.COMM_SUCCESS else None
        print(f"  original Return_Delay: {orig}")

        for test_val in [10, 30, 60, 120, 250]:
            for i in IDS:
                w1(packet, port, i, ADDR_LOCK, 0)        # unlock EEPROM
                w1(packet, port, i, ADDR_RETURN_DELAY, test_val)
                w1(packet, port, i, ADDR_LOCK, 1)        # lock EEPROM
            ok, n = sync_ok(port, packet)
            print(f"  Return_Delay={test_val:3d}: sync read {ok}/{n}")
            if ok == n:
                print(f"  >>> Return_Delay={test_val} FIXES sync read on this arm")
                if keep:
                    print("  --keep set: leaving Return_Delay at this value")
                    return
                break

        if not keep:
            for i in IDS:
                if orig[i] is not None:
                    w1(packet, port, i, ADDR_LOCK, 0)
                    w1(packet, port, i, ADDR_RETURN_DELAY, orig[i])
                    w1(packet, port, i, ADDR_LOCK, 1)
            print("  restored original Return_Delay values")
    finally:
        port.closePort()


if __name__ == "__main__":
    keep = "--keep" in sys.argv
    ports = [a for a in sys.argv[1:] if not a.startswith("--")]
    for p in ports:
        run(p, keep)
