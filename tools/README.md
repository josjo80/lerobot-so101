# SO-101 Feetech firmware flashing & recovery (macOS)

Mac-native tooling to flash **Feetech STS3215** servos to a uniform firmware
(3.10) and to recover servos that got stuck in the bootloader — **no Windows
required**. Built while fixing the mixed-firmware `GroupSyncRead` bug on two
SO-101 arms.

> ⚠️ **Flashing can brick a motor.** Read the whole file first. Never cut
> power/USB during a flash. The Feetech bootloader has **no motor addressing**,
> so recovery must be done with **one motor isolated on the bus at a time**.

---

## How it works

A Feetech firmware upgrade is an XMODEM-like stream at **500000 baud** (normal
operation is 1 MBaud):

```
[@1Mbaud]  enter bootloader:  ff ff <id> 02 08 <chk>     (healthy motor only)
[switch to 500000 baud]
TX "1fBVA"                         -> RX 06
TX 0x01                            -> RX 06
TX block k  (263 blocks, ~2 s):                          -> RX 06 each
    [SEQ][255-SEQ][01][64 firmware bytes][checksum:2][06]
    (SEQ = 1,2,3,…; last block padded to 64 with 0xff and ends 0x04 = EOT)
motor reboots into the new firmware
```

`sts_flasher.py` replays a **known-good captured stream** (`flash_stream.pkl`)
block-by-block with ACK pacing and **blocking** serial writes (a non-blocking
write truncates a 70-byte block → NAK → fail, the bug that originally bricked
motors).

---

## Prerequisites

1. **Python env** with `pyserial`:
   ```bash
   ~/anaconda/envs/lerobot/bin/python   # the lerobot conda env
   ```
2. **The replay stream** `flash_stream.pkl` (preamble + 263 blocks) and the
   firmware image are **not committed** (Feetech firmware is proprietary). Fetch
   + build them locally:
   - Firmware metadata/image (model key `9.3` = STS3215, version 3.10):
     ```bash
     curl 'http://www.scservo.com:9048/ftgetzuixinbanben/9.3'    # -> filename, version
     curl 'http://www.scservo.com:9048/ftgetzuixinwenjian/9.3'   # -> JSON; firmware is base64 in data.wenjian
     ```
   - Build `flash_stream.pkl` by capturing one **successful** flash of a healthy
     motor through the Wine + `serial_relay.py` path (see below) with traffic
     logging on, then segmenting the captured TX stream into `preamble` + 70-byte
     blocks. (This repo's flasher expects the pickle at `/tmp/feetech/flash_stream.pkl`.)

> If you already have a single motor running the target firmware, the simplest
> way to produce `flash_stream.pkl` is to capture its flash once via `FD.exe`
> over the relay, which logs the exact bytes.

---

## Find ports & check firmware

```bash
python scan_firmware.py /dev/cu.usbmodemXXXX            # list motors + firmware per id
python test_syncread.py /dev/cu.usbmodemXXXX            # GroupSyncRead reliability (want 20/20)
```
Identify arms by **USB serial number** (`ls /dev/cu.usbmodem*`), not by `URT*`.

---

## Flash a HEALTHY motor (3.9 → 3.10)

No isolation or power-cycling needed — other motors stay in app mode and ignore
the 500000-baud bootloader traffic.

```bash
python tools/sts_flasher.py <dev> flash <id>
# e.g. python tools/sts_flasher.py /dev/cu.usbmodem5A460828931 flash 1
```
`<id>` triggers that motor into the bootloader with the `0x08` command, then the
flasher syncs and replays the stream (~2 s). Verify with `scan_firmware.py`.

Flash one id at a time; **verify after each** so a failure can't snowball.

---

## Recover a BRICKED motor (stuck in bootloader, erased)

A bricked motor has no app firmware, so it can't be `0x08`-triggered and won't
appear in scans. Its bootloader only listens **briefly at power-up**. Recover it:

1. **Isolate it** — physically connect the control board to **only that one
   motor** (unplug the daisy-chain). This is required: with several motors in the
   bootloader, their (address-less) ACKs collide and corrupt every attempt.
2. Ensure **motor power is separate from USB** on the SO-101 board (it is), so the
   serial port survives a motor-power cycle.
3. Start the flasher in bricked mode (no id → it hammers the handshake to catch
   the boot window):
   ```bash
   python tools/sts_flasher.py <dev> flash
   ```
4. While it hammers, **cut motor power (barrel jack) ~3 s, then restore it** —
   keep USB connected. It syncs the instant the motor boots and flashes (~2 s).
5. `scan_firmware.py` to confirm it's back at 3.10.
6. Repeat per bricked motor, then reassemble the daisy-chain.

`probe`-only mode (sync, don't flash): `python tools/sts_flasher.py <dev> probe [id]`

---

## Optional: run the official `FD.exe` under Wine

Used to capture the protocol and to flash via Feetech's own tool. `FD.exe` is
**not** committed (proprietary — download `FD1.9.8.3` from feetechrc.com).

```bash
brew install --cask wine-stable
xattr -dr com.apple.quarantine "/Applications/Wine Stable.app"
bash tools/setup_wine_fd.sh                 # builds the wine prefix + COM links
# bridge Wine's slow serial through a low-latency PTY with baud tracking:
python tools/serial_relay.py <dev> 1000000 /tmp/fd_comm.log /tmp/bus_dump.txt &
ln -sf "$(cat tools/.relay_pty)" ~/.wine_feetech/dosdevices/com3
cd tools/feetech_fd && WINEPREFIX=~/.wine_feetech WINEDEBUG=+comm wine FD.exe
```
In FD: pick the COM port, baud 1000000, **Open → Search → select motor →
Upgrade tab → Online → Upgrade**. The relay tracks the bootloader's 1M→500k baud
switch and forwards bytes with blocking writes. `/tmp/bus_dump.txt` is the byte
log used to build `flash_stream.pkl`.

---

## Files

| file | purpose |
|------|---------|
| `sts_flasher.py` | native pyserial flasher (replay stream); healthy `0x08` + bricked boot-window modes |
| `guided_calibrate.py` | friendlier `lerobot-calibrate`: timed sweeps, live per-joint span, sanity check (`leader`/`follower`) |
| `serial_relay.py` | PTY ⇄ USB bridge for `FD.exe` under Wine (blocking writes, comm-log baud tracking) |
| `setup_wine_fd.sh` | create the Wine prefix + COM-port symlinks |
| `scan_firmware.py`* | list motors + firmware versions per port |
| `test_syncread.py`* | GroupSyncRead reliability check |
| `read_regs.py`* | dump key EEPROM registers |
| `fw_probe.py`, `m4_probe.py`, `catch_boot.py`, `flash_one.py` | bootloader-state probes used during reverse-engineering |
| `test_smolvla.py` | SmolVLA CPU inference smoke-test |

\* in the repo root.
