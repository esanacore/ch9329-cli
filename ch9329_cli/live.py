"""Live mode: pass typing and mouse use in a window to the target computer.

Each key is sent as a quick press and release, never held down. Windows can
take the focus away at any moment (Alt+Tab, Win+L), and the window would then
never hear that a key was let go.

Mouse buttons do have to be held, for dragging, and Shift, Ctrl and Alt with
them. They are let go when the focus is lost, when Windows says no button is
down any more, and when live mode ends.
"""

import signal
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import partial

from ch9329_cli import windows
from ch9329_cli.device import Ch9329, ReleaseError
from ch9329_cli.keymap import ALT, CTRL, NAMED_KEYS, SHIFT, VIRTUAL_KEYS, WIN, Stroke
from ch9329_cli.protocol import ABSOLUTE_RANGE, MAX_WHEEL_STEP, Ch9329Error

# Modifier bits in a Tk key event on Windows.
TK_SHIFT = 0x0001
TK_ALT = 0x20000
TK_MODIFIERS = {TK_SHIFT: SHIFT, 0x0004: CTRL, TK_ALT: ALT}

# Shift, Ctrl, Alt, and the Windows keys. Pressed alone, they send nothing.
MODIFIER_KEYS = {0x10, 0x11, 0x12, 0x5B, 0x5C, *range(0xA0, 0xA6)}

# Caps Lock, Num Lock, Scroll Lock: each extra press would flip them again.
LOCK_KEYS = {0x14, 0x90, 0x91}

VK_F4 = 0x73

# Windows on this computer keeps these for itself, so each one gets a button.
BUTTONS: dict[str, Stroke] = {
    "Send Ctrl+Alt+Delete": (CTRL | ALT, NAMED_KEYS["delete"]),
    "Send Windows key": (WIN, 0),  # 0 is "no other key"
}

# Tk's mouse button numbers, and the chip's bit for each.
TK_BUTTONS = {1: 0x01, 2: 0x04, 3: 0x02}

WHEEL_NOTCH = 120  # what Windows reports for one click of a mouse wheel

# A click this soon after the window got the focus is the one that activated it.
ACTIVATION_S = 0.3

CHECK_EVERY_MS = 100

LIVE = ("LIVE: your keys and mouse go to the other computer", "#1b7f3b")
FINISHING = ("FINISHING: sending what you already typed", "#9a6700")
PAUSED = ("PAUSED: click in this window to carry on", "#555555")
HELP = "Close this window, or press Alt+F4, to stop."
PAD = "This area is the other computer's screen.\nPoint, click, drag and scroll here."
UNSUPPORTED = "That key is not supported, so nothing was sent."


class SameComputerError(Ch9329Error):
    """The board would type back into the computer running live mode."""

    def __init__(self) -> None:
        super().__init__(
            "the board's USB plug is in this computer. Every key would come back "
            "and be sent again, without end. Plug the board into the other computer "
            "and keep only the serial adapter here."
        )


@dataclass(frozen=True)
class MouseState:
    """Where the pointer is, what is held down with it, and any scrolling."""

    x: int
    y: int
    buttons: int = 0
    wheel: int = 0
    modifiers: int = 0
    button_changed: bool = False


Action = Stroke | MouseState


def _merged(waiting: Action, new: Action) -> MouseState | None:
    """Combine two mouse actions into one, or return None if both must be sent.

    The mouse reports movement faster than the board can pass it on, and only
    the latest position matters. Clicks are never merged, because each has to
    happen at its own spot.
    """
    if not (isinstance(waiting, MouseState) and isinstance(new, MouseState)):
        return None
    if waiting.button_changed or new.button_changed:
        return None
    if waiting.wheel == 0:
        return new
    if new == MouseState(waiting.x, waiting.y):
        return waiting  # the pointer is already there, so this adds nothing
    if replace(waiting, wheel=0) != replace(new, wheel=0):
        return None
    total = waiting.wheel + new.wheel
    return replace(new, wheel=max(-MAX_WHEEL_STEP, min(MAX_WHEEL_STEP, total)))


class LiveSender:
    """Sends actions in order from its own thread, so the window never freezes."""

    def __init__(self, chip: Ch9329, board_is_here: Callable[[], bool]):
        self.error: Exception | None = None
        self._chip = chip
        self._board_is_here = board_is_here
        self._waiting: deque[Action] = deque()
        self._sending: Action | None = None
        self._stopping = False
        self._changed = threading.Condition()
        self._thread = threading.Thread(target=self._run)
        self._thread.start()

    @property
    def busy(self) -> bool:
        """Whether an action is being sent or waiting."""
        with self._changed:
            return self._sending is not None or bool(self._waiting)

    @property
    def typing(self) -> bool:
        """Whether a key is being sent or waiting. Mouse actions do not count."""
        with self._changed:
            pending = [self._sending, *self._waiting]
        return any(isinstance(action, tuple) for action in pending)

    def send(self, action: Action) -> None:
        """Queue one action, unless it would come back to this computer."""
        # Checked every time, because the board can be moved while this runs.
        if self._board_is_here():
            raise SameComputerError()
        with self._changed:
            merged = _merged(self._waiting[-1], action) if self._waiting else None
            if merged is not None:
                self._waiting[-1] = merged
            else:
                self._waiting.append(action)
            self._changed.notify()

    def close(self) -> None:
        """Finish the current action, drop the rest, and let go of everything."""
        with self._changed:
            self._stopping = True
            self._changed.notify()
        self._thread.join()

    def _run(self) -> None:
        try:
            with self._chip.mouse_session() as set_mouse:
                while (action := self._next()) is not None:
                    if isinstance(action, MouseState):
                        set_mouse(
                            action.x,
                            action.y,
                            action.buttons,
                            action.wheel,
                            action.modifiers,
                        )
                    else:
                        modifiers, key = action
                        self._chip.press_keys(modifiers, (key,))
        except Exception as error:
            self.error = error

    def _next(self) -> Action | None:
        """Wait for the next action. None means stop."""
        with self._changed:
            self._sending = None
            while not self._waiting and not self._stopping:
                self._changed.wait()
            if self._stopping:
                return None
            self._sending = self._waiting.popleft()
            return self._sending


def _modifiers(tk_state: int) -> int:
    """Return the chip's modifier bits for the state of a Tk event."""
    return sum(chip for tk, chip in TK_MODIFIERS.items() if tk_state & tk)


class LiveKeyboard:
    """Decides what each key event in the window should send."""

    def __init__(self, sender: LiveSender):
        self._sender = sender
        self._down: set[int] = set()

    def key_down(self, virtual_key: int, tk_state: int) -> bool:
        """Send a key. Return False if it is a key this tool does not know."""
        if virtual_key in MODIFIER_KEYS:
            return True
        if virtual_key not in VIRTUAL_KEYS:
            return False
        repeat = virtual_key in self._down
        self._down.add(virtual_key)
        # The keyboard repeats faster than the board can type. Skipping what it
        # cannot keep up with means a held Backspace stops when you let go.
        if repeat and (virtual_key in LOCK_KEYS or self._sender.typing):
            return True
        self._sender.send((_modifiers(tk_state), VIRTUAL_KEYS[virtual_key]))
        return True

    def key_up(self, virtual_key: int) -> None:
        """Note that a key was let go."""
        self._down.discard(virtual_key)

    def focus_lost(self) -> None:
        """Forget held keys, because their key-up events go elsewhere."""
        self._down.clear()


class LiveMouse:
    """Decides what each mouse event on the pad should send.

    The pad stands for the target's whole screen, whatever its size. Nothing is
    sent unless the window has the focus.

    Shift, Ctrl and Alt go along with buttons and scrolling, not with plain
    movement, so they are never held on the target for longer than needed.
    """

    def __init__(self, sender: LiveSender):
        self._sender = sender
        self._live = False
        self._live_since = 0.0
        self._position = (0, 0)
        self._buttons = 0
        self._modifiers = 0  # sent along with the buttons
        self._wheel = 0  # scrolling that does not add up to a notch yet

    @property
    def holding(self) -> bool:
        """Whether a button is down on the target."""
        return self._buttons != 0

    def set_live(self, live: bool) -> None:
        """Note whether the window has the focus. Losing it lets go of buttons."""
        if live and not self._live:
            self._live_since = time.monotonic()
            self._wheel = 0
        self._live = live
        if not live:
            self.release()

    def move(self, x: int, y: int, width: int, height: int, tk_state: int = 0) -> None:
        """Follow the pointer to a pixel on a pad of the given size."""
        if not self._live:
            return
        self._position = (_to_grid(x, width), _to_grid(y, height))
        self._modifiers = _modifiers(tk_state) if self.holding else 0
        self._sender.send(
            MouseState(*self._position, self._buttons, modifiers=self._modifiers)
        )

    def button_down(self, tk_button: int, tk_state: int = 0) -> None:
        """Press a button where the pointer is."""
        # The click that brings the window to the front is not for the target.
        just_activated = time.monotonic() - self._live_since < ACTIVATION_S
        if self._live and not just_activated:
            self._set_buttons(
                self._buttons | TK_BUTTONS.get(tk_button, 0), _modifiers(tk_state)
            )

    def button_up(self, tk_button: int, tk_state: int = 0) -> None:
        """Let go of a button, if its press was sent."""
        self._set_buttons(
            self._buttons & ~TK_BUTTONS.get(tk_button, 0), _modifiers(tk_state)
        )

    def release(self) -> None:
        """Let go of every button, then of any modifiers held with them.

        In that order, because letting go of Ctrl first would turn a copy into
        a move.
        """
        self._set_buttons(0, self._modifiers)

    def scroll(self, delta: int, tk_state: int = 0) -> None:
        """Scroll by a Windows wheel amount. Positive is up."""
        if not self._live:
            return
        self._wheel += delta
        notches = int(self._wheel / WHEEL_NOTCH)
        self._wheel -= notches * WHEEL_NOTCH
        if notches:
            notches = max(-MAX_WHEEL_STEP, min(MAX_WHEEL_STEP, notches))
            self._sender.send(
                MouseState(
                    *self._position, self._buttons, notches, _modifiers(tk_state)
                )
            )

    def _set_buttons(self, buttons: int, modifiers: int) -> None:
        if buttons != self._buttons:
            self._buttons = buttons
            self._modifiers = modifiers
            self._sender.send(
                MouseState(
                    *self._position,
                    buttons,
                    modifiers=modifiers,
                    button_changed=True,
                )
            )


def _to_grid(pixel: int, size: int) -> int:
    """Turn a pad pixel into a chip position, so that both edges can be reached."""
    last = max(size - 1, 1)
    return max(0, min(pixel, last)) * (ABSOLUTE_RANGE - 1) // last


def run_live(chip: Ch9329, board_is_here: Callable[[], bool]) -> None:
    """Show the live window until it is closed or something goes wrong."""
    failure: BaseException | None = None
    with _interrupts_noted() as interrupts:
        sender = LiveSender(chip, board_is_here)
        try:
            _show_window(
                sender,
                lambda: bool(interrupts) or sender.error is not None,
            )
        except BaseException as error:
            failure = error
        sender.close()
    # A key that may be stuck down matters more than why live mode ended.
    if isinstance(sender.error, ReleaseError):
        raise sender.error
    if failure is not None:
        raise failure
    if sender.error is not None:
        raise sender.error
    if interrupts:
        raise KeyboardInterrupt


@contextmanager
def _interrupts_noted() -> Iterator[list[int]]:
    """Note Ctrl+C and Ctrl+Break in a list instead of acting on them.

    Live mode then always stops in the same orderly way, and nothing can cut
    in between a key's press and its release.
    """
    noted: list[int] = []
    names = [name for name in ("SIGINT", "SIGBREAK") if hasattr(signal, name)]
    previous = {
        number: signal.signal(number, lambda number, frame: noted.append(number))
        for number in (getattr(signal, name) for name in names)
    }
    try:
        yield noted
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)


def _show_window(sender: LiveSender, should_stop: Callable[[], bool]) -> None:
    import tkinter as tk  # here, so the other commands work without Tk

    keyboard = LiveKeyboard(sender)
    mouse = LiveMouse(sender)
    failure: list[BaseException] = []

    windows.disable_input_methods()
    root = tk.Tk()
    root.title("CH9329 live")
    status = tk.Label(root, font=("Segoe UI", 12), fg="white", pady=6)
    status.pack(side="top", fill="x")
    bottom = tk.Frame(root)
    bottom.pack(side="bottom", fill="x")
    # Packed last, so it is the part that gives way when the window is resized.
    pad = tk.Label(root, text=PAD, font=("Segoe UI", 12), bg="#202020", fg="#909090")
    pad.pack(fill="both", expand=True)
    root.geometry("960x640")

    for text, stroke in BUTTONS.items():
        # No keyboard focus, or the space bar would press the button.
        button = tk.Button(
            bottom,
            text=text,
            font=("Segoe UI", 10),
            takefocus=False,
            command=partial(sender.send, stroke),
        )
        button.pack(side="right", padx=8, pady=8)
    note = tk.Label(bottom, text=HELP, font=("Segoe UI", 10))
    note.pack(side="left", padx=8)

    def check_focus(event: tk.Event | None = None) -> None:
        # Ask Windows, because Tk reports focus even when Windows refused it.
        live = windows.is_foreground(int(root.wm_frame(), 16))
        mouse.set_live(live)
        if live:
            text, colour = LIVE
        elif sender.busy:
            text, colour = FINISHING
        else:
            text, colour = PAUSED
        status.config(text=text, bg=colour)

    def on_key_down(event: tk.Event) -> str:
        if event.keycode == VK_F4 and event.state & TK_ALT:
            root.quit()  # Alt+F4 closes this window, not one on the target
            return "break"
        known = keyboard.key_down(event.keycode, event.state)
        note.config(text=HELP if known else UNSUPPORTED)
        return "break"  # keep Tk from acting on Tab, Alt or F10 itself

    def on_key_up(event: tk.Event) -> str:
        keyboard.key_up(event.keycode)
        return "break"

    def on_focus_out(event: tk.Event) -> None:
        keyboard.focus_lost()
        mouse.release()
        check_focus()

    def follow(event: tk.Event) -> None:
        check_focus()
        size = pad.winfo_width(), pad.winfo_height()
        mouse.move(event.x, event.y, *size, event.state)

    def on_button_down(event: tk.Event) -> None:
        follow(event)
        mouse.button_down(event.num, event.state)

    def on_button_up(event: tk.Event) -> None:
        follow(event)
        mouse.button_up(event.num, event.state)

    def on_wheel(event: tk.Event) -> None:
        # Tk reports sideways scrolling as Shift + wheel too. The chip has none.
        shift = event.state & TK_SHIFT
        if not shift or windows.is_shift_down():
            follow(event)
            mouse.scroll(event.delta, event.state)

    def on_touchpad_scroll(event: tk.Event) -> None:
        # Tk packs two signed 16-bit amounts together. The low one is vertical.
        follow(event)
        vertical = event.delta & 0xFFFF
        if vertical & 0x8000:
            vertical -= 0x10000
        mouse.scroll(vertical, event.state)

    def on_error(kind, error, traceback) -> None:
        # Tk would only print an error from a handler. Stop and report it.
        failure.append(error)
        root.quit()

    def check() -> None:
        nonlocal timer
        timer = root.after(CHECK_EVERY_MS, check)
        if should_stop():
            root.quit()
        # Catches a button-up that Windows sent to some other window.
        if mouse.holding and not windows.is_mouse_button_down():
            mouse.release()
        check_focus()

    root.report_callback_exception = on_error
    root.protocol("WM_DELETE_WINDOW", root.quit)
    root.bind("<KeyPress>", on_key_down)
    root.bind("<KeyRelease>", on_key_up)
    root.bind("<FocusIn>", check_focus)
    root.bind("<FocusOut>", on_focus_out)
    pad.bind("<Enter>", follow)
    pad.bind("<Motion>", follow)
    pad.bind("<ButtonPress>", on_button_down)
    pad.bind("<ButtonRelease>", on_button_up)
    pad.bind("<MouseWheel>", on_wheel)
    if tk.TkVersion >= 9:
        pad.bind("<TouchpadScroll>", on_touchpad_scroll)
    timer = root.after(CHECK_EVERY_MS, check)
    root.focus_force()
    try:
        check_focus()
        root.mainloop()
    finally:
        root.after_cancel(timer)
        root.destroy()
    if failure:
        raise failure[0]
