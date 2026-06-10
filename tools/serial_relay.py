"""Low-latency serial relay: bridges a PTY (for Wine/FD) to the real USB device.

Wine opens the PTY slave as a COM port; this process forwards every byte to/from
the real Feetech bus device with tight, unbuffered I/O. This removes Wine's slow
serial path so FD.exe can enumerate and (carefully) flash motors reliably.

Usage:
  python serial_relay.py /dev/cu.usbmodem5A460838981 [baud]

Prints the PTY slave path to stdout (also writes it to tools/.relay_pty).
Re-link Wine's COM port to that path, then launch FD.
"""

import os
import re
import select
import sys
import termios
import tty

import serial

DEV = sys.argv[1]
BAUD = int(sys.argv[2]) if len(sys.argv) > 2 else 1_000_000
# Optional 3rd arg: path to Wine's WINEDEBUG=+comm log. If given, the relay
# tails it and mirrors every `set_baud_rate baudrate N` onto the real device.
# This is the ONLY reliable way to follow Wine's baud changes (the PTY's termios
# always reports 9600), which is essential for a safe firmware flash.
COMMLOG = sys.argv[3] if len(sys.argv) > 3 else None
# Optional 4th arg: path to write a hex dump of all bus traffic (for protocol RE).
DUMP = sys.argv[4] if len(sys.argv) > 4 else None
HERE = os.path.dirname(os.path.abspath(__file__))

_BAUD_RE = re.compile(r"set_baud_rate baudrate (\d+)")


def make_raw(fd):
    attrs = termios.tcgetattr(fd)
    tty.setraw(fd)  # no echo / no line processing
    # ensure fully raw, no flow control, no special chars
    attrs = termios.tcgetattr(fd)
    attrs[0] = 0  # iflag
    attrs[1] = 0  # oflag
    attrs[3] = 0  # lflag
    termios.tcsetattr(fd, termios.TCSANOW, attrs)


def drain_baud(logf, real, state):
    """Apply any pending baud change from the comm log to the real device.

    Called SYNCHRONOUSLY right before forwarding PTY->device bytes. Because FD
    issues SetCommState (which Wine logs here) BEFORE it WriteFile()s the bytes
    at the new baud, draining the log at forward time guarantees the device baud
    is already correct when those bytes go out -- no race window.
    """
    if logf is None:
        return
    while True:
        line = logf.readline()
        if not line:
            break
        m = _BAUD_RE.search(line)
        if m:
            baud = int(m.group(1))
            if 9600 <= baud <= 2_000_000 and baud != state["baud"]:
                try:
                    real.baudrate = baud
                    state["baud"] = baud
                    sys.stderr.write(f"[relay] baud -> {baud} (synchronous)\n")
                    sys.stderr.flush()
                except Exception as e:  # noqa: BLE001
                    sys.stderr.write(f"[relay] failed to set baud {baud}: {e}\n")
                    sys.stderr.flush()


def main():
    # write_timeout=None => BLOCKING writes. A non-blocking write can truncate a
    # multi-byte block (fine for 1-byte handshakes, fatal for ~70-byte firmware
    # blocks -> NAK). Blocking writes guarantee the whole block reaches the motor.
    real = serial.Serial(DEV, BAUD, timeout=0, write_timeout=None)
    real.reset_input_buffer()
    real.reset_output_buffer()
    real_fd = real.fileno()

    def write_all(b):
        mv = memoryview(b)
        while mv:
            n = real.write(mv)
            mv = mv[n:] if n else mv

    master, slave = os.openpty()
    make_raw(master)
    make_raw(slave)
    slave_name = os.ttyname(slave)

    with open(os.path.join(HERE, ".relay_pty"), "w") as f:
        f.write(slave_name + "\n")
    print(slave_name, flush=True)
    sys.stderr.write(f"[relay] {DEV}@{BAUD} <-> {slave_name}\n")
    sys.stderr.flush()

    state = {"baud": BAUD}
    logf = None
    if COMMLOG:
        # Wait for the log to exist, then seek to end (ignore pre-existing lines).
        while not os.path.exists(COMMLOG):
            select.select([], [], [], 0.05)
        logf = open(COMMLOG, "r", errors="ignore")
        logf.seek(0, os.SEEK_END)
        sys.stderr.write(f"[relay] tracking baud synchronously from: {COMMLOG}\n")
        sys.stderr.flush()

    import time
    dump = open(DUMP, "w") if DUMP else None

    def log(direction, data):
        if dump:
            dump.write(f"{time.time():.4f} {direction} b{state['baud']} {data.hex()}\n")
            dump.flush()

    fds = [master, real_fd]
    tx = rx = 0
    try:
        while True:
            # Short timeout so we also poll the comm log even when idle (e.g. the
            # post-flash switch back to 1000000 that arrives before any bytes).
            r, _, _ = select.select(fds, [], [], 0.05)
            drain_baud(logf, real, state)
            if master in r:
                data = os.read(master, 4096)
                if data:
                    drain_baud(logf, real, state)  # apply baud BEFORE these bytes
                    write_all(data)
                    tx += len(data)
                    log("TX", data)  # FD -> device
            if real_fd in r:
                data = os.read(real_fd, 4096)
                if data:
                    os.write(master, data)
                    rx += len(data)
                    log("RX", data)  # device -> FD
    except (OSError, KeyboardInterrupt) as e:
        sys.stderr.write(f"[relay] stopping ({e}); tx={tx} rx={rx}\n")
    finally:
        if logf:
            logf.close()
        if dump:
            dump.close()
        real.close()


if __name__ == "__main__":
    main()
