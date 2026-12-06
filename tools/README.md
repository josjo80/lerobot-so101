# SO-101 Feetech firmware flashing & recovery (macOS)

Mac-native tooling to flash **Feetech STS3215** servos to a uniform firmware
(3.10) and to recover servos that got stuck in the bootloader — **no Windows
required**. Built while fixing the mixed-firmware `GroupSyncRead` bug on two
SO-101 arms.

> ⚠️ **Flashing can brick a motor.** Read the whole file first. Never cut
> power/USB during a flash. The Feetech bootloader has **no motor addressing**,
> so **flash one motor isolated on the bus at a time** — for recovery *and*
> for normal upgrades.

## What actually worked (read this first)

Honest track record from upgrading 12 STS3215s on an Intel Mac:

| path | result |
|------|--------|
| Official `FD.exe` under Wine, through `serial_relay.py` (baud tracking + blocking writes) | Upgraded healthy motors 3.9 → 3.10. **This is how most motors were done.** |
| Same, *before* the relay used blocking writes | Truncated blocks → NAK → **3 motors bricked**. |
| `sts_flasher.py <dev> flash` (bricked mode, isolated motor, power-cycle) | **Recovered** bricked motors back to 3.10. |
| `sts_flasher.py <dev> flash <id>` (healthy `0x08` path) | Least tested. Prefer FD + relay for healthy motors. |

If you have a Windows PC, Feetech's FD on native Windows is still the easiest
route. Use this toolchain if you don't, or to recover a bricked motor.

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
     blocks (a dict `{"preamble": bytes, "blocks": [bytes, ...]}`).
   - Keep it in `tools/feetech_fw/flash_stream.pkl` (gitignored), or point
     `STS_STREAM` at it. **Don't keep it in `/tmp`** — macOS clears `/tmp` on
     reboot and you'll lose your only good capture. The flasher refuses a
     stream that isn't 263 well-formed 70-byte blocks.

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

Recommended: use **FD + relay** (section below). The native alternative:

```bash
python tools/sts_flasher.py <dev> flash <id>
# e.g. python tools/sts_flasher.py /dev/cu.usbmodem5A460828931 flash 1
```
`<id>` triggers that motor into the bootloader with the `0x08` command, then the
flasher syncs and replays the stream (~2 s). Verify with `scan_firmware.py`.

- **Isolate the motor** (only it on the bus) unless you are certain no other
  motor on the chain is stuck in its bootloader — a dormant bricked motor will
  answer the address-less stream too and corrupt the flash.
- Flash one id at a time; **verify after each** so a failure can't snowball.
- Ids are limited to 1–253. Never send `0x08` to broadcast (254): it puts every
  motor into the bootloader at once.
- If it prints `NO SYNC`, the motor is left in its bootloader. Power-cycle it;
  if it no longer shows up in `scan_firmware.py`, treat it as bricked (below).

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

`probe`-only mode (sync, don't flash): `python tools/sts_flasher.py <dev> probe [id]`.
⚠️ `probe <id>` still sends `0x08`, so it leaves a **healthy** motor in its
bootloader. Only use it on a motor you're about to flash.

---

## Optional: run the official `FD.exe` under Wine

Used to capture the protocol and to flash via Feetech's own tool. `FD.exe` is
**not** committed (proprietary — download `FD1.9.8.3` from feetechrc.com).

```bash
brew install --cask wine-stable
xattr -dr com.apple.quarantine "/Applications/Wine Stable.app"
bash tools/setup_wine_fd.sh                 # builds the wine prefix + COM links (run once)

# 1) fresh comm log, then the relay (it bridges Wine's slow serial through a
#    low-latency PTY and mirrors Wine's baud changes onto the real port):
mkdir -p tools/feetech_fw && rm -f /tmp/fd_comm.log
python tools/serial_relay.py <dev> 1000000 /tmp/fd_comm.log tools/feetech_fw/bus_dump.txt &

# 2) point COM3 at the relay's PTY (do this AFTER setup_wine_fd.sh, which
#    resets com3 to the raw device):
ln -sf "$(cat tools/.relay_pty)" ~/.wine_feetech/dosdevices/com3

# 3) launch FD with comm logging redirected INTO the file the relay tails:
cd tools/feetech_fd && WINEPREFIX=~/.wine_feetech WINEDEBUG=+comm wine FD.exe >>/tmp/fd_comm.log 2>&1 &
```
> ⚠️ The `>>/tmp/fd_comm.log 2>&1` redirect is **not optional**. The relay
> learns about the bootloader's 1M → 500k baud switch only from Wine's
> `set_baud_rate` log lines (a PTY can't carry baud). Without the redirect the
> relay either never starts forwarding or stays at 1M while FD talks at 500k —
> and the flash dies halfway, bricking the motor. Watch the relay's stderr for
> `[relay] baud -> 500000` when the upgrade starts.

In FD: pick **COM3**, baud 1000000, **Open → Search → select motor →
Upgrade tab → Online → Upgrade**, wait for 100%. Only COM3 goes through the
relay; for the other arm, start the relay on that device and re-link COM3.
Afterwards kill FD, the relay and `wineserver -k` to free the port, then verify
with `scan_firmware.py`. `bus_dump.txt` is the byte log used to build
`flash_stream.pkl`.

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
| `fw_probe.py`, `m4_probe.py`, `catch_boot.py`, `flash_one.py` | bootloader-state probes used during reverse-engineering. Hard-coded to one port/motor; they send bootloader commands — **don't run them on an assembled arm** |
| `test_smolvla.py` | SmolVLA CPU inference smoke-test |

\* in the repo root.
