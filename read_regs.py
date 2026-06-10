"""Read key EEPROM registers that affect bus timing / sync read."""

import sys
import scservo_sdk as scs

BAUD = 1_000_000
IDS = [1, 2, 3, 4, 5, 6]

REGS = {
    "ID": (5, 1),
    "Baud_Rate": (6, 1),
    "Return_Delay": (7, 1),
    "Status_Return_Level": (8, 1),
    "Min_Angle": (9, 2),
    "Max_Angle": (11, 2),
    "Phase": (18, 1),
    "FW_major": (0, 1),
    "FW_minor": (1, 1),
}


def r(packet, port, id_, addr, length):
    if length == 1:
        v, comm, err = packet.read1ByteTxRx(port, id_, addr)
    else:
        v, comm, err = packet.read2ByteTxRx(port, id_, addr)
    return v if comm == scs.COMM_SUCCESS and err == 0 else f"ERR(c={comm},e={err})"


def dump(port_name):
    print(f"\n=== {port_name} ===")
    port = scs.PortHandler(port_name)
    if not port.openPort() or not port.setBaudRate(BAUD):
        print("  open/baud failed"); return
    packet = scs.PacketHandler(0)
    try:
        header = "id  " + "  ".join(f"{n}" for n in REGS)
        print(header)
        for id_ in IDS:
            row = [f"{id_:<3}"]
            for name, (addr, length) in REGS.items():
                row.append(f"{r(packet, port, id_, addr, length)}")
            print("  ".join(row))
    finally:
        port.closePort()


if __name__ == "__main__":
    for p in sys.argv[1:]:
        dump(p)
