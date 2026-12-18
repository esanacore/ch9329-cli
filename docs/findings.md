# Findings

Last updated 2026-12-17. The board enumerates over USB as a CH9329 and answers
CH9329 commands over serial. Every command works on it,
with two gaps: `live` has not been used with a second computer yet, and middle click has
not been tried. Everything with the board was done from Windows. On Linux the tests pass and the live
window has been tried without a board, see "The live window on Fedora".

## What it is

Almost certainly a WCH CH9329 serial-to-USB-HID bridge: it takes framed commands on a serial port
and acts as a USB keyboard and mouse. The four jumper names, the mode wording and
the 3-second reset pads all match the CH9329's MODE0/1, CFG0/1 and DEF pins.

| Top | Bottom |
|---|---|
| ![Top of the board](photos/kvm-board-top.jpg) | ![Bottom of the board](photos/kvm-board-bottom-silkscreen.jpg) |

What the photos show:

- **The chip has 16 leads, 8 on each side.** WCH sells the CH9329 as SOP16 and the
  CH9329F only as QFN32, a square package with no side leads (datasheet V1.2,
  section 3).
- **No marking is visible on the chip**, even with the contrast raised. The flash
  washes out the surface, so the photo cannot show whether it is blank.
- **The bottom text matches the datasheet:** cap fitted is low, no cap is high, and
  shorting the reset pads for over 3 seconds restores factory settings.

## Status of each claim

| Claim | Status | Basis |
|---|---|---|
| The chip is a CH9329 | Very likely | USB ID, strings, protocol replies and 16-lead package all match. No marking visible in the photo |
| It is not a CH9329F | Confirmed | That part is QFN32 with USB ID 1A86:E12A. This one has 16 leads and reports E129 |
| USB ID is 1A86:E129 | Confirmed | Enumerated. WCH's default for CH9329 in mode 0; CH9329F is E12A |
| Operating mode is 0 | Confirmed | Keyboard, mouse and custom HID interfaces all present |
| Firmware is V1.4 | Confirmed | `info`, and the USB product string |
| Serial mode is protocol | Confirmed | `read-config`, and it answers framed commands |
| Serial is 9600 baud, 8N1 | Confirmed | Replies at that setting, and the config says 9600 |
| Board TX is at 5 V level | **Assumed** | Depends on whether the board runs the chip at 5 V. Measure it |
| Frame format, checksum, commands 01/02/04/05/08 | Documented | Protocol V1.3, section 2 |
| Config layout (50 bytes) | Documented | Protocol V1.3, section 2.2.8 |
| Config byte order: VID/PID little-endian, millisecond fields big-endian | Confirmed | Decodes to the enumerated 1A86:E129 and to WCH's defaults of 3 ms and 1 ms |
| `info` and `read-config` work on real hardware | Confirmed | Run on 2026-12-17 |
| `type` works on real hardware | Confirmed | Typed `Hello from CH9329! 123 @#~\\|` into Notepad, all 28 characters correct |
| Relative `mouse-move` works on real hardware | Confirmed | Pointer position measured, see "Mouse results" |
| `key ctrl+a`, `key esc` and `mouse-click right` work on real hardware | Confirmed | The owner saw the selection, and the menu open and close |
| `mouse-move --screen` works on real hardware | Confirmed | Within 1 pixel, see "Mouse results" |
| `mouse-click left` works on real hardware | Confirmed | Windows saw the button go down, then up 82 ms later |
| `live` refuses when the board is in the same computer | Confirmed | Run on the real board, which was plugged into the laptop |
| The live window reads keys and the mouse on a Linux desktop | Confirmed, in part | Tried with no board on Fedora 45, see "The live window on Fedora". A few keys and the GNOME overview are still open |
| `live` works from a Linux desktop with a board | **Untested** | Needs the board in a second computer. See [ADR 0005](adr/0005-live-mode-on-linux.md) |
| `live` types and moves the mouse on another computer | **Untested** | Window, keys and mouse checked against a simulated chip. Needs a second computer |
| What the board answers while the target is off, restarting or asleep | **Untested** | `live` copes with silence, rejections, and the documented USB and sleep bytes (Protocol V1.3, section 2.2.1) |
| `info` reports Caps Lock when it is on | Documented | Section 2.2.1. Only "off" has been seen. Type clipboard in `live` relies on it |
| Scroll wheel and dragging | Documented | Protocol V1.3, sections 2.2.4 and 2.2.5. Not tried on the board |
| `mouse-click middle` works on real hardware | **Untested** | Only run against a simulated chip |

## Answers from the datasheet

- **CFG1/CFG0:** 1/1 protocol, 1/0 ASCII, 0/1 transparent. 0/0 is not documented.
- **MODE1/MODE0 = 0/1 (mode 2):** keyboard + mouse without custom HID. WCH
  recommends it for Linux, Android and macOS. It only supports protocol mode.
  Protocol V1.3 section 2.2.8 calls this mode mouse only; we follow the datasheet.
- **RX input level:** at 5 V supply, high is 2.4 V minimum and the limit is
  VCC + 0.4 V, so 3.3 V logic works.
- **TX output level:** at 5 V supply, high is at least VCC - 0.4 V. **This can
  harm an adapter whose RX is limited to 3.3 V.**
- **5 V logic into RX is only safe if the board runs the chip at 5 V.** At 3.3 V
  the limit is about 3.7 V.
- **Read-only commands are not always harmless.** Only protocol mode discards
  unknown bytes. In ASCII mode `info` would probably type a `W`; in transparent
  mode its bytes become raw key reports. Not tested on hardware.
- The jumper pins are read at power-on, so replug after changing them.

## Enumeration

Captured 2026-12-17 with the board plugged into the laptop and no jumper caps
fitted. Output: `docs/enumeration.txt`, with serial numbers hidden. An earlier capture with nothing
attached showed none of these entries.

| Property | Value |
|---|---|
| VID:PID, revision | 1A86:E129, 3400 |
| Manufacturer string | `WWW.WCH.CN` |
| Product string | `WCH UART TO KB-MS_V1.4` |
| Serial number | Present, left out here on purpose |

| USB interface | What Windows sees |
|---|---|
| 0 | Keyboard |
| 1 | System control (power, sleep) and media keys |
| 2 | Two mice. Presumably one relative and one absolute |
| 3 | Vendor-defined (custom HID) |

Keyboard, mouse and custom HID together is operating mode 0, as expected with no
MODE caps. Enumeration does not show the **serial** mode: that is expected to be
protocol mode with the CFG caps off, which `read-config` confirmed (below).

## Serial results

Read over COM5 on 2026-12-17. Both replies had valid headers and checksums.

```text
info:   57 AB 00 81 08 34 01 01 00 00 00 00 00 C1
config: 57 AB 00 88 32 80 80 00 00 00 25 80 08 00 00 03 86 1A 29 E1 00 00 00 01
        00 0D 00 (28 more 00 bytes) 24
```

- Firmware V1.4, USB connected, Num Lock on, Caps Lock and Scroll Lock off.
- Every field with a documented default holds that default. Both modes read 0x80,
  meaning they come from the pins, so no mode was saved in the chip.
- `docs/config-backup.bin` is the whole 56-byte config reply. The 50 config bytes
  start at offset 5.

## Mouse results

Measured on the laptop on 2026-12-17:

| Requested | Pointer moved |
|---|---|
| (200, 100) | (406, 202) |
| (-200, -100) | (-503, -251) |

The direction and proportions are right but the distance is 2 to 2.5 times too
long and varies. The likely cause is Windows pointer acceleration, which is turned
on there. The chip sends mouse counts, not pixels.

With `--screen 2880x1800`, on a single 2880x1800 display:

| Target | Landed |
|---|---|
| (1674, 816) | (1673, 815) |
| (2073, 1328) | (2073, 1327) |
| (1874, 1072) | (1874, 1072) |

## Serial adapter

Flying-lead cable on COM5 (2026-12-17). It reports itself as `FT232R USB UART`,
USB ID 0403:6001, revision 0600. It replaced an earlier adapter on COM4 whose
connector did not fit.

- **Its RX can take 5 V** if its chip is powered from USB 5 V: the limit is its
  supply plus 0.5 V (FT232R datasheet v1.04, table 5).
- **Its TX uses 3.3 V logic** (stated by the owner). That is safe for the board
  whether it runs its chip at 5 V or 3.3 V.

## Next steps

1. **HUMAN:** look at the chip under low, angled light, without flash, for a marking.
2. **HUMAN:** plug the board into a second computer and try `live`.

## Sources

- CH9329 datasheet [V1.1, English](https://www.wch-ic.com/downloads/CH9329DS1_PDF.html)
  and [V1.2, Chinese](https://www.wch.cn/downloads/CH9329DS1_PDF.html)
- Serial protocol V1.3 (Chinese), inside
  [CH9329EVT.ZIP](https://www.wch.cn/downloads/CH9329EVT_ZIP.html)
- [kvm-serial protocol notes](https://sjmf.github.io/kvm-serial/CH9329_PROTO/)

## The live window on Fedora

Tried with no board, against a simulated one, on 2026-12-17 with
`scripts/try_window.py` and on 2026-12-18 with `scripts/guided_trial.py`, which walks
through one action at a time and records what the desktop reported, what the window
showed and what would be sent. Fedora 45, GNOME Shell 51.1 on Wayland, so the window ran
through XWayland 24.1.15. Python 3.15.2 with Tk 9.0.4, which is before the change in how
held keys are reported (9.0.5). The laptop is an LG gram with a number pad.

| Action | Result |
| --- | --- |
| The focus | LIVE with the focus and PAUSED without it. The click that brings the focus back is not sent |
| Letters, digits and every symbol key, plain and with Shift | Each sent as the right key, then let go |
| A key held down (J, Backspace) | About 25 presses a second, each let go, stopping when the key is let go |
| Enter, Tab, Backspace, Esc, Space, Delete | Sent by name |
| Ctrl+C, Ctrl+V, Ctrl+Shift+T, Alt+F, Ctrl+Alt+T, Shift+Tab | Sent with all their parts. GNOME kept none of them |
| Caps Lock and Num Lock | One press each time, and letters stay plain |
| The number pad | Digits, `/ * - +` and Enter with Num Lock on. With it off, 8 and 2 are sent as up and down |
| Left, right and middle click, double click | `holding` the right button from press to release, and not after |
| A drag, and a drag let go outside the window | `holding left` throughout, stopping at the edge, and let go when the button was released |
| The wheel | One step at a time, up to 4 in one event when fast. Tk reports it as `MouseWheel` |
| Scrolling sideways | Nothing sent. It arrives as `MouseWheel` with the Shift bit set, as ADR 0005 expected |
| Shift + scroll, Ctrl + click, Ctrl + drag | The modifier goes down before the mouse action and is let go after it |
| The Windows key with R or E | `win + r`, `win + e` |
| The Windows key tapped alone | Nothing sent, and the window keeps the focus. The laptop also sends a key with no symbol, key code 248, around each tap. The window said "That key is not supported" for it. Fixed: such a key is passed over in silence |
| The five buttons, and Win + next key | Each sent what its label says |
| Type clipboard | 276 characters typed in order, with the count in the bar |
| Resizing | No button is cut off. The owner saw odd colours while resizing, which settled when the pointer moved |
| Alt+F4 | Closes the window, and nothing is sent for it |

Still open:

- F1 to F12, the arrows, Insert, Home, End, Page Up and Page Down as keys of their own.
  On this laptop most of them are second uses of the number pad.
- A letter typed straight after coming back with Alt+Tab, and after the GNOME overview
  closes. One tap of the Windows key did not take the focus away, so it is not clear
  that the overview opened.
- Shift + click, and stopping Type clipboard part way.
