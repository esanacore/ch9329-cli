# Command Reference

The examples are for PowerShell. On macOS and Linux only the port name differs, for
example `--port /dev/ttyUSB0`.

## Looking, without acting on the target

```powershell
ch9329 --port COM5 info
ch9329 --port COM5 read-config --save my-config-backup.bin
```

`--save` never replaces a file that holds something different. Both are only harmless in
protocol mode, so check that the CFG0 and CFG1 caps are off first.
`--baud N` sets the speed if the board does not use the default 9600.

## Sending keys and clicks

> **If the board is plugged into the computer you are typing on, the keystrokes
> go to whichever window has focus, including this terminal.**

Except for [live mode](#live-mode), every command that acts on the target checks
that the board answers, asks you to type `go`, then counts down 5 seconds so you can click into Notepad.

```powershell
ch9329 --port COM5 type 'Hello'
ch9329 --port COM5 key ctrl+a
ch9329 --port COM5 mouse-move 100 -50                      # right 100, up 50
ch9329 --port COM5 mouse-move 960 540 --screen 1920x1080   # to a position
ch9329 --port COM5 mouse-click right
```

- `--yes` skips the `go` prompt but keeps the countdown. `--delay N` changes it, and
  `--delay 0` removes it.
- Do not put passwords in `type`. Your shell may keep the command in its history.
- A line break in the text presses Enter.
- Put text in single quotes. Inside double quotes, PowerShell replaces `$` and
  backticks before the tool sees them.
- Relative moves are not pixel-exact: the target's pointer speed and acceleration
  change the distance. On the test laptop, 200 became 400 to 500. Use `--screen`
  to aim at a position; it landed within 1 pixel there.
- The target must use a US keyboard layout, with Caps Lock off.
- In combos, letters ignore case (`Ctrl+A` is `ctrl+a`), and the + key is `plus`.
- Every press is followed by a release, even after an error or Ctrl+C. If the
  release is not confirmed, the tool says so: unplug the board's USB.

## Live mode

Use the other computer as if its keyboard and mouse were in front of you:

```powershell
ch9329 --port COM5 live
```

On Linux the port has a name such as `/dev/ttyUSB0`. Read "Live mode on Linux" below first.

A window opens and starts at once, with no `go` prompt. While it says **LIVE**,
your keys go to the other computer. The large dark area stands for its screen:
point, click, drag and scroll there. Make the window bigger for finer control.

Click any other window to pause (anything already typed is still sent), and click
this one to carry on. Close it, or press Alt+F4, to stop.

- **The board must be in a different computer.** In the same one, every key would
  come back and be sent again, so `live` checks before each action and refuses.
- **Some keys have buttons**, because Windows here keeps them for itself: the Windows
  key, Alt+Tab, Print Screen, Ctrl+Shift+Esc (Task Manager) and Ctrl+Alt+Delete.
- **For shortcuts such as Win+R**, click **Win + next key**, then press R. Hold Shift
  as well for Win+Shift+S. Clicking the button again cancels it.
- **Type clipboard** types the text you copied here, at roughly 10 to 15 characters
  a second (calculated, not measured). It replaces a paste, which cannot cross over.
  Each line break presses Enter, so look before you send it to a terminal. Click
  **Stop typing** to stop. It types nothing at all if the text has characters a US
  keyboard lacks.
- **If the other computer restarts or the board stops answering**, the window says
  **WAITING** and tries again every second. The key or mouse action that was under way,
  anything still waiting to go out, and what you type meanwhile are dropped. A
  clipboard text is cut off, and the window says roughly how much is missing.
  Not tried with a real restart yet.
- **To see how the board behaves**, add `--log board.log`. It notes the time whenever
  the board starts to answer differently. It never holds keys, text or positions.
- **Keys are tapped, not held.** Holding a key repeats it, but games and shortcuts
  that need a key kept down will not work. Nor will Shift, Ctrl or Alt alone.
- **Shift, Ctrl and Alt do work with clicking, dragging and scrolling.** The target
  sees them held until you let go of the button. For scrolling, they are pressed
  again for every step, so Shift + scroll may bring up the Sticky Keys prompt on a
  Windows target.
- **The mouse covers one screen**, probably the main one if the target has several.
  Sideways scrolling is not passed on.
- Both computers need a US layout. Letter case follows the target's Caps Lock, except
  with Type clipboard, which allows for it. The window says when it is on.
- It needs Tk, which the standard Python installer for Windows includes.

### Live mode on Linux

**Not tried on a real Linux desktop yet.** It is written from the source code of Tk and
the X server, and tested against a simulated window. Start with the trial below.

- **Try the window without a board first:** `python scripts/try_window.py`. It opens no
  serial port. Type, click and scroll in it, and it prints what would be sent, such as
  `Keys   ctrl + shift + a`.
- **Install Tk**, which is a separate package: `sudo dnf install python3-tkinter` on
  Fedora, `sudo apt install python3-tk` on Debian and Ubuntu.
- **The window is an X11 window.** On a Wayland desktop, which Fedora uses, it runs
  through XWayland. Fedora installs that already.
- **Your desktop keeps its own shortcuts**, as Windows does. On GNOME these include the
  Super key, Alt+Tab, Alt+F4, Print Screen and Ctrl+Alt+Delete. Use the buttons for
  them. Alt+F4 closes the window.
- **A Super combo your desktop has no use for**, such as Super+R, is passed on with the
  Windows key.
- **After the GNOME overview or the Alt+Tab switcher was open**, the window may still
  say LIVE although your keys no longer reach it. Click another window, then this one.
  A click on the dark area alone would be sent to the other computer.
- **A character made from several keys**, with a dead key or the Compose key, is not
  sent. The window says so.
- **A key your desktop took part of may be skipped once.** If a key's release never
  reached the window, its next press counts as a repeat, and repeats are dropped while
  the board is busy.
- **The same-computer check reads `/sys/bus/usb/devices`.** Where Linux does not have
  that folder, as in some containers, `live` refuses to start. It also refuses inside
  WSL, which lists only what Windows hands over to it.
- **Do not run `live` in a virtual machine on the computer that holds the board.** The
  check only sees what is plugged into the system it runs in, so it cannot tell.
- **If keys arrive in the wrong order or not at all**, an input method may be taking
  them. Start it with `XMODIFIERS=@im=none` in front of the command.

## Development

The same on every platform, with the virtual environment active:

| Command | What it does |
|---|---|
| `python scripts/doctor.py` | Check that everything needed is installed |
| `python -m pytest` | Run all tests |
| `python -m coverage run -m pytest` then `python -m coverage report` | Measure test coverage |
| `python scripts/build_demo.py` | Refresh the examples in `demo.html` |

On Windows, `./scripts/enumerate-usb.ps1` lists the board and the serial ports. Its
normal output hides serial numbers. Keep `-Full` output in `private/`. On Linux, `lsusb`
lists the board as `1a86:e129`.
