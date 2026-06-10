"""Find which motor(s) break sync read by testing growing subsets and pairs."""

import sys
import scservo_sdk as scs

BAUD = 1_000_000
ADDR_PP = 56
LEN_PP = 2


def trial(port, packet, ids, n=10):
    ok = 0
    for _ in range(n):
        g = scs.GroupSyncRead(port, packet, ADDR_PP, LEN_PP)
        for i in ids:
            g.addParam(i)
        comm = g.txRxPacket()
        if comm == scs.COMM_SUCCESS and all(
            g.isAvailable(i, ADDR_PP, LEN_PP) for i in ids
        ):
            ok += 1
    return ok, n


def run(port_name):
    print(f"\n=== {port_name} ===")
    port = scs.PortHandler(port_name)
    if not port.openPort() or not port.setBaudRate(BAUD):
        print("  open/baud failed"); return
    packet = scs.PacketHandler(0)
    try:
        print("  growing prefix:")
        for k in range(1, 7):
            ids = list(range(1, k + 1))
            ok, n = trial(port, packet, ids)
            print(f"    {ids}: {ok}/{n}")
        print("  adjacent pairs:")
        for a in range(1, 6):
            ids = [a, a + 1]
            ok, n = trial(port, packet, ids)
            print(f"    {ids}: {ok}/{n}")
    finally:
        port.closePort()


if __name__ == "__main__":
    for p in sys.argv[1:]:
        run(p)
