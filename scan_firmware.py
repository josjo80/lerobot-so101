"""Read-only scan: find motors on each port, report model + firmware versions.

Uses scservo_sdk directly to avoid importing torch. Tries multiple baudrates.
"""

import sys

import scservo_sdk as scs

PORTS = ["/dev/cu.URT1", "/dev/cu.URT2"]
BAUDRATES = [1_000_000, 500_000, 250_000, 128_000, 115_200, 57_600, 38_400, 19_200]
PROTOCOL = 0

# STS3215 control table (EPROM)
ADDR_FIRMWARE_MAJOR = 0
ADDR_FIRMWARE_MINOR = 1
ADDR_MODEL_NUMBER = 3  # 2 bytes


def read1(packet, port, id_, addr):
    val, comm, err = packet.read1ByteTxRx(port, id_, addr)
    return val if comm == scs.COMM_SUCCESS and err == 0 else None


def read2(packet, port, id_, addr):
    val, comm, err = packet.read2ByteTxRx(port, id_, addr)
    return val if comm == scs.COMM_SUCCESS and err == 0 else None


def scan_port(port_name: str) -> bool:
    print(f"\n=== {port_name} ===")
    port = scs.PortHandler(port_name)
    if not port.openPort():
        print("  Could not open port.")
        return False
    found_any = False
    packet = scs.PacketHandler(PROTOCOL)
    try:
        for baud in BAUDRATES:
            if not port.setBaudRate(baud):
                print(f"  baud={baud}: setBaudRate failed, skipping")
                continue
            found = []
            for id_ in range(1, 8):
                _, comm, err = packet.ping(port, id_)
                if comm == scs.COMM_SUCCESS:
                    found.append(id_)
            if found:
                found_any = True
                print(f"  baud={baud}: motors {found}")
                for id_ in found:
                    major = read1(packet, port, id_, ADDR_FIRMWARE_MAJOR)
                    minor = read1(packet, port, id_, ADDR_FIRMWARE_MINOR)
                    model_nb = read2(packet, port, id_, ADDR_MODEL_NUMBER)
                    print(f"    id={id_}  model_number={model_nb}  firmware={major}.{minor}")
                break
        if not found_any:
            print("  No motors responded at any baudrate (ids 1-7).")
    finally:
        port.closePort()
    return found_any


if __name__ == "__main__":
    for port_name in sys.argv[1:] or PORTS:
        scan_port(port_name)
