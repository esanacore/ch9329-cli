"""Live mode: pass typing and mouse use in a window to the target computer.

Each key is sent as a quick press and release, never held down. Windows can
take the focus away at any moment (Alt+Tab, Win+L), and the window would then
never hear that a key was let go.

Mouse buttons do have to be held, for dragging, and Shift, Ctrl and Alt with
them. They are let go when the focus is lost, when Windows says no button is
down any more, and when live mode ends.

When the board stops answering, for example because the target restarts, live
mode waits for it. Nothing typed meanwhile is kept, and everything is let go
before it carries on.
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
from ch9329_cli.device import Ch9329, NoReplyError, ReleaseError
from ch9329_cli.keymap import (
    ALT,
    CTRL,
    NAMED_KEYS,
    SHIFT,
    VIRTUAL_KEYS,
    WIN,
    Stroke,
    text_to_strokes,
    undo_caps_lock,
)
from ch9329_cli.protocol import (
    ABSOLUTE_RANGE,
    MAX_WHEEL_STEP,
    Ch9329Error,
    ChipError,
    ChipInfo,
)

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
    "Windows key": (WIN, 0),  # 0 is "no other key"
    "Alt+Tab": (ALT, NAMED_KEYS["tab"]),
    "Print Screen": (0, NAMED_KEYS["printscreen"]),
    "Task Manager": (CTRL | SHIFT, NAMED_KEYS["esc"]),
    "Ctrl+Alt+Delete": (CTRL | ALT, NAMED_KEYS["delete"]),
}
WIN_NEXT = "Win + next key"
TYPE_CLIPBOARD = "Type clipboard"
STOP_TYPING = "Stop typing"

# Tk's mouse button numbers, and the chip's bit for each.
TK_BUTTONS = {1: 0x01, 2: 0x04, 3: 0x02}

WHEEL_NOTCH = 120  # what Windows reports for one click of a mouse wheel

# A click this soon after the window got the focus is the one that activated it.
ACTIVATION_S = 0.3

CHECK_EVERY_MS = 100

# How long the clipboard button ignores clicks after the typing ended.
QUIET_S = 1.0

IDLE_CHECK_S = 1.0  # how long without an action before asking how the target is
RETRY_S = 1.0  # how often to ask a silent board whether it is back
# After this many rejected reports in a row, with the target there, give up.
MAX_REJECTIONS = 5

LIVE = ("LIVE: your keys and mouse go to the other computer", "#1b7f3b")
FINISHING = ("FINISHING: sending what you already typed", "#9a6700")
PAUSED = ("PAUSED: click in this window to carry on", "#555555")
WAITING = ("WAITING: the other computer is not responding, nothing is sent", "#b42318")
TYPING_COLOUR = "#9a6700"
CAPS_LOCK = " (Caps Lock is on there)"
HELP = "Close this window, or press Alt+F4, to stop."
PAD = "This area is the other computer's screen.\nPoint, click, drag and scroll here."
UNSUPPORTED = "That key is not supported, so nothing was sent."
WIN_NEXT_HELP = "Press a key now to send it together with the Windows key."
NO_TEXT = "There is no text on the clipboard."
NOT_TYPED = "Nothing was typed, because the other computer is not responding."


class SameComputerError(Ch9329Error):
    """The board would type back into the computer running live mode."""

    def __init__(self) -> None:
        super().__init__(
            "the board's USB plug is in this computer. Every key would come back "
            "and be sent again, without end. Plug the board into the other computer "
            "and keep only the serial adapter here."
        )


class TargetGoneError(Ch9329Error):
    """The board answers, but no computer is connected to it."""

    def __init__(self) -> None:
        super().__init__("no computer is connected to the board's USB plug")


class NoStatusError(Ch9329Error):
    """The board refused to say how it is. That tells nothing about the target."""


# What a restart of the target can look like. Live mode waits for these to pass.
PASSING = (NoReplyError, ChipError, ReleaseError, TargetGoneError, NoStatusError)


@dataclass(frozen=True)
class MouseState:
    """Where the pointer is, what is held down with it, and any scrolling."""

    x: int
    y: int
    buttons: int = 0
    wheel: int = 0
    modifiers: int = 0
    button_changed: bool = False


class Text:
    """A text to type. It can take minutes, so it can be stopped halfway."""

    def __init__(self, strokes: list[Stroke]):
        self.strokes = strokes
        self.left = len(strokes)
        self.stopped = False


class Check:
    """Ask how the target is. Queued by the sender itself when nothing happens."""


Action = Stroke | MouseState | Text | Check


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
        self.caps_lock = False  # on the target, when last asked
        self._chip = chip
        self._board_is_here = board_is_here
        self._waiting: deque[Action] = deque()
        self._sending: Action | None = None
        self._stopping = False
        self._away = False
        self._rejections = 0
        self._must_stop = False
        self._position = (0, 0)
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
        return any(isinstance(action, (tuple, Text)) for action in pending)

    @property
    def away(self) -> bool:
        """Whether the board or its target is not responding. Nothing is sent."""
        return self._away

    def send(self, action: Action) -> bool:
        """Queue one action, unless it would come back to this computer.

        While the board is away the action is dropped, and this returns False.
        Sending it later, to whatever is on the screen by then, could do harm.
        """
        # Checked every time, because the board can be moved while this runs.
        self._refuse_if_board_is_here()
        with self._changed:
            if self._away:
                return False
            merged = _merged(self._waiting[-1], action) if self._waiting else None
            if merged is not None:
                self._waiting[-1] = merged
            else:
                self._waiting.append(action)
            self._changed.notify()
        return True

    def close(self) -> None:
        """Finish the current action, drop the rest, and let go of everything."""
        with self._changed:
            self._stopping = True
            self._changed.notify()
        self._thread.join()

    def _run(self) -> None:
        try:
            while True:
                try:
                    self._pass_on()
                    return
                except PASSING as error:
                    if not self._board_came_back(error):
                        raise
        except Exception as error:
            self.error = error

    def _pass_on(self) -> None:
        """Send actions as they come, until told to stop."""
        with self._chip.mouse_session() as set_mouse:
            while (action := self._next()) is not None:
                if isinstance(action, Check):
                    if not self._read_info().usb_connected:
                        raise TargetGoneError()
                    continue
                # Again, because the action may have waited a while.
                self._refuse_if_board_is_here()
                if isinstance(action, MouseState):
                    self._position = (action.x, action.y)
                    set_mouse(
                        action.x,
                        action.y,
                        action.buttons,
                        action.wheel,
                        action.modifiers,
                    )
                elif isinstance(action, Text):
                    self._type(action)
                else:
                    modifiers, key = action
                    self._chip.press_keys(modifiers, (key,))
                self._rejections = 0

    def _type(self, text: Text) -> None:
        strokes = text.strokes
        if self._read_info().caps_lock:
            strokes = undo_caps_lock(strokes)
        for modifiers, key in strokes:
            if text.stopped or self._stopping:
                return
            self._refuse_if_board_is_here()
            self._chip.press_keys(modifiers, (key,))
            text.left -= 1
            self._rejections = 0

    def _read_info(self) -> ChipInfo:
        try:
            info, _ = self._chip.read_info()
        except ChipError as error:
            raise NoStatusError(str(error)) from error
        self.caps_lock = info.caps_lock
        return info

    def _refuse_if_board_is_here(self) -> None:
        try:
            if self._board_is_here():
                raise SameComputerError()
        except Exception:
            # A failed release may hide this error, so note it as well.
            self._must_stop = True
            raise

    def _board_came_back(self, error: Ch9329Error) -> bool:
        """Wait until the board and its target respond again.

        Return False if told to stop. Raise the latest error if waiting is no use.
        """
        with self._changed:
            self._away = True
            self._waiting.clear()
        while not self._must_stop and not self._chip.strange_replies:
            reason = error.__cause__ if isinstance(error, ReleaseError) else error
            if isinstance(reason, ChipError):
                self._rejections += 1
            else:
                self._rejections = 0
            if self._rejections >= MAX_REJECTIONS:
                break
            try:
                if not self._target_is_there():
                    return False
                self._refuse_if_board_is_here()
                self._chip.release_everything(*self._position)
            except PASSING as again:
                error = again
            else:
                with self._changed:
                    self._away = False
                return True
        raise error

    def _target_is_there(self) -> bool:
        """Wait for the target. Return False if told to stop first."""
        while True:
            with self._changed:
                if self._changed.wait_for(lambda: self._stopping, RETRY_S):
                    return False
            info = self._read_info()
            if info.target_asleep or not info.usb_connected:
                self._rejections = 0  # only to be expected
            if info.usb_connected:
                return True

    def _next(self) -> Action | None:
        """Wait for the next action. None means stop."""
        with self._changed:
            self._sending = None
            self._changed.wait_for(
                lambda: self._waiting or self._stopping, IDLE_CHECK_S
            )
            if self._stopping:
                return None
            if not self._waiting:
                return Check()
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
        self._win_key: int | None = None  # the key last sent with the Windows key
        self.win_next = False  # add the Windows key to the next key

    def key_down(self, virtual_key: int, tk_state: int) -> bool:
        """Send a key. Return False if it is a key this tool does not know."""
        if virtual_key in MODIFIER_KEYS:
            return True
        if virtual_key not in VIRTUAL_KEYS:
            return False
        repeat = virtual_key in self._down
        self._down.add(virtual_key)
        if not repeat:
            self._win_key = virtual_key if self.win_next else None
        # A key held from before must not use up the Windows key, and holding R
        # after Win+R must not type a row of plain r's.
        elif self.win_next or virtual_key == self._win_key:
            return True
        # The keyboard repeats faster than the board can type. Skipping what it
        # cannot keep up with means a held Backspace stops when you let go.
        elif virtual_key in LOCK_KEYS or self._sender.typing:
            return True
        self.tap((_modifiers(tk_state), VIRTUAL_KEYS[virtual_key]))
        return True

    def tap(self, stroke: Stroke) -> None:
        """Send a stroke, with the Windows key if that was asked for."""
        modifiers, key = stroke
        if self.win_next:
            self.win_next = False
            modifiers |= WIN
        self._sender.send((modifiers, key))

    def key_up(self, virtual_key: int) -> None:
        """Note that a key was let go."""
        self._down.discard(virtual_key)

    def focus_lost(self) -> None:
        """Forget held keys, because their key-up events go elsewhere."""
        self._down.clear()
        self.win_next = False


class LiveMouse:
    """Decides what each mouse event on the pad should send.

    The pad stands for the target's whole screen, whatever its size. Nothing is
    sent unless the window has the focus.

    Shift, Ctrl and Alt go along with buttons and scrolling, not with plain
    movement, so they are never held on the target for longer than needed.
    """

    def __init__(self, sender: LiveSender):
        self._sender = sender
        self.live = False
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
        if live and not self.live:
            self._live_since = time.monotonic()
            self._wheel = 0
        self.live = live
        if not live:
            self.release()

    def move(self, x: int, y: int, width: int, height: int, tk_state: int = 0) -> None:
        """Follow the pointer to a pixel on a pad of the given size."""
        if not self.live:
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
        if self.live and not just_activated:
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

    def forget(self) -> None:
        """Note that the sender has let go of everything by itself."""
        self._buttons = 0
        self._modifiers = 0
        self._wheel = 0

    def scroll(self, delta: int, tk_state: int = 0) -> None:
        """Scroll by a Windows wheel amount. Positive is up."""
        if not self.live:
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
        if buttons == self._buttons:
            return
        self._buttons = buttons
        self._modifiers = modifiers
        sent = self._sender.send(
            MouseState(
                *self._position,
                buttons,
                modifiers=modifiers,
                button_changed=True,
            )
        )
        if not sent:
            self.forget()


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
    error = _what_to_report(chip, failure or sender.error)
    if error is not None:
        raise error
    if interrupts:
        raise KeyboardInterrupt


def _what_to_report(chip: Ch9329, error: BaseException | None) -> BaseException | None:
    """Make sure a stuck key is reported, and only if one may be stuck."""
    if chip.may_be_down:
        if isinstance(error, ReleaseError):
            return error
        stuck = ReleaseError()
        stuck.__cause__ = error
        return stuck
    if isinstance(error, ReleaseError):
        return error.__cause__  # it was let go after all
    return error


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

    note = tk.Label(bottom, text=HELP, font=("Segoe UI", 10))
    note.pack(side="bottom", anchor="w", padx=8, pady=(0, 8))

    def add_button(text: str, command: Callable[[], None]) -> tk.Button:
        # No keyboard focus, or the space bar would press the button.
        button = tk.Button(
            bottom, text=text, font=("Segoe UI", 10), takefocus=False, command=command
        )
        button.pack(side="left", padx=(8, 0), pady=8)
        return button

    def on_win_next() -> None:
        nonlocal message
        keyboard.win_next = not keyboard.win_next
        message = HELP
        show_state()

    def on_button(stroke: Stroke) -> None:
        nonlocal message
        keyboard.tap(stroke)
        message = HELP
        show_state()

    def on_type_clipboard() -> None:
        # A click to stop must not start it again if it has just finished.
        if typing is None and time.monotonic() < quiet_until:
            return
        if typing is None:
            keyboard.win_next = False
            start_typing()
        else:
            typing.stopped = True
            end_typing()
        show_state()

    def start_typing() -> None:
        nonlocal typing, message
        try:
            strokes = text_to_strokes(root.clipboard_get())
        except tk.TclError:
            strokes = []
        except ValueError as error:
            message = f"Nothing was typed: {error}"[:100]
            return
        text = Text(strokes)
        if not strokes:
            message = NO_TEXT
        elif sender.send(text):
            message = HELP
            typing = text
        else:
            message = NOT_TYPED

    def end_typing() -> None:
        nonlocal typing, quiet_until
        typing = None
        quiet_until = time.monotonic() + QUIET_S

    message = HELP
    typing: Text | None = None
    quiet_until = 0.0
    for text, stroke in BUTTONS.items():
        add_button(text, partial(on_button, stroke))
    win_next = add_button(WIN_NEXT, on_win_next)
    type_clipboard = add_button(TYPE_CLIPBOARD, on_type_clipboard)
    root.update_idletasks()  # work out the sizes
    root.minsize(bottom.winfo_reqwidth() + 8, 300)  # no button may be cut off

    def check_focus(event: tk.Event | None = None) -> None:
        # Ask Windows, because Tk reports focus even when Windows refused it.
        mouse.set_live(windows.is_foreground(int(root.wm_frame(), 16)))
        show_state()

    def show_state() -> None:
        nonlocal message
        if sender.away:
            mouse.forget()
        if typing is not None and typing.left == 0:
            end_typing()
        elif typing is not None and sender.away:
            message = f"Cut off: about {typing.left} characters were not typed."
            end_typing()
        if sender.away:
            text, colour = WAITING
        elif typing is not None:
            text, colour = f"TYPING: {typing.left} characters left", TYPING_COLOUR
        elif mouse.live:
            text, colour = LIVE
            if sender.caps_lock:
                text += CAPS_LOCK
        elif sender.busy:
            text, colour = FINISHING
        else:
            text, colour = PAUSED
        status.config(text=text, bg=colour)
        note.config(text=WIN_NEXT_HELP if keyboard.win_next else message)
        win_next.config(relief="sunken" if keyboard.win_next else "raised")
        type_clipboard.config(text=TYPE_CLIPBOARD if typing is None else STOP_TYPING)

    def on_key_down(event: tk.Event) -> str:
        nonlocal message
        if event.keycode == VK_F4 and event.state & TK_ALT:
            root.quit()  # Alt+F4 closes this window, not one on the target
            return "break"
        known = keyboard.key_down(event.keycode, event.state)
        if event.keycode not in MODIFIER_KEYS:
            message = HELP if known else UNSUPPORTED
            show_state()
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
