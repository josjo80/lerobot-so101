"""Empirically test whether GroupSyncRead works across mixed-firmware motors."""

import sys
import scservo_sdk as scs

BAUD = 1_000_000
ADDR_PRESENT_POSITION = 56
LEN_PRESENT_POSITION = 2
IDS = [1, 2, 3, 4, 5, 6]


def test(port_name):
    print(f"\n=== {port_name} ===")
    port = scs.PortHandler(port_name)
    if not port.openPort() or not port.setBaudRate(BAUD):
        print("  open/baud failed")
        return
    packet = scs.PacketHandler(0)
    try:
        # Run several sync reads to check reliability
        ok = 0
        trials = 20
        for t in range(trials):
            group = scs.GroupSyncRead(port, packet, ADDR_PRESENT_POSITION, LEN_PRESENT_POSITION)
            for i in IDS:
                group.addParam(i)
            comm = group.txRxPacket()
            avail = {i: group.isAvailable(i, ADDR_PRESENT_POSITION, LEN_PRESENT_POSITION) for i in IDS}
            if comm == scs.COMM_SUCCESS and all(avail.values()):
                ok += 1
            elif t == 0:
                print(f"  trial0 comm={comm} ({packet.getTxRxResult(comm)}) avail={avail}")
        print(f"  GroupSyncRead success: {ok}/{trials}")
        # Show one reading
        group = scs.GroupSyncRead(port, packet, ADDR_PRESENT_POSITION, LEN_PRESENT_POSITION)
        for i in IDS:
            group.addParam(i)
        group.txRxPacket()
        vals = {i: group.getData(i, ADDR_PRESENT_POSITION, LEN_PRESENT_POSITION) for i in IDS}
        print(f"  positions: {vals}")
    finally:
        port.closePort()


if __name__ == "__main__":
    for p in sys.argv[1:]:
        test(p)
