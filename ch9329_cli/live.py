"""Live mode: pass typing and mouse use in a window to the target computer.

Each key is sent as a quick press and release, never held down. The system can
take the focus away at any moment (Alt+Tab, Win+L), and the window would then
never hear that a key was let go.

Mouse buttons do have to be held, for dragging, and Shift, Ctrl and Alt with
them. They are let go when the focus is lost, when Windows says no button is
down any more, and when live mode ends.

Keys are Windows virtual-key codes throughout. On Linux, where Tk shows its
windows through X11, each event is first put into the form Windows gives it.

When the board stops answering, for example because the target restarts, live
mode waits for it. Nothing typed meanwhile is kept, and everything is let go
before it carries on.
"""

import signal
import sys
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
    X11_KEYS,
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
TK_CTRL = 0x0004
TK_ALT = 0x20000
# No Tk event has this bit. It is set for a Windows key that reached the window
# as a modifier, which Windows itself never lets happen.
TK_WIN = 1 << 32
TK_MODIFIERS = {TK_SHIFT: SHIFT, TK_CTRL: CTRL, TK_ALT: ALT, TK_WIN: WIN}

# On X11, Shift and Ctrl have the same bits, but Alt is "Mod1" and Super "Mod4".
X11_ALT = 0x0008
X11_SUPER = 0x0040

# Shift, Ctrl, Alt, and the Windows keys. Pressed alone, they send nothing.
# X11 can report a key that has no symbol at all. Some laptop keyboards send one
# along with the Windows key. It is passed over in silence, like a modifier.
VK_NONE = 0
MODIFIER_KEYS = {VK_NONE, 0x10, 0x11, 0x12, 0x5B, 0x5C, *range(0xA0, 0xA6)}
SHIFT_KEYS = {0x10, 0xA0, 0xA1}
KEYPAD_DIGITS = {*range(0x60, 0x6A), 0x6E}  # and the decimal point

# Caps Lock, Num Lock, Scroll Lock: each extra press would flip them again.
LOCK_KEYS = {0x14, 0x90, 0x91}

VK_F4 = 0x73

# The system on this computer keeps these for itself, so each one gets a button.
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

# Before version 8.7, Tk on X11 reports the wheel as presses of these buttons.
X11_BUTTONS = 0x0700  # left, middle and right, in an X11 event's state
X11_WHEEL_BUTTONS = {4: WHEEL_NOTCH, 5: -WHEEL_NOTCH}

# X11 reports a held key as let go and pressed again, over and over. Both events
# of a repeat carry the same time, so a release is held back this long to see
# whether such a press follows it.
X11_RELEASE_WAIT_MS = 20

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


class NoWindowError(Ch9329Error):
    """The live window could not be opened."""

    def __init__(self, reason: object) -> None:
        super().__init__(
            f"the live window could not be opened: {reason}. On Linux it needs "
            "a desktop session with X11, which Wayland desktops provide too."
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


class _WindowsHost:
    """What the live window asks Windows, where Tk's events need no changes."""

    wheel_buttons = False

    def __init__(self, forget: Callable[[int | None], None]) -> None:
        self._forget = forget  # told about each key that is let go

    def before_window(self) -> None:
        windows.disable_input_methods()

    def after_window(self, tk, root) -> None:
        pass

    def has_focus(self, root) -> bool:
        # Ask Windows, because Tk reports focus even when Windows refused it.
        return windows.is_foreground(int(root.wm_frame(), 16))

    def state(self, event) -> int:
        return event.state

    def key_down(self, event) -> tuple[int | None, int]:
        return event.keycode, event.state

    def key_up(self, event) -> None:
        self._forget(event.keycode)

    def pointer(self, event) -> bool:
        return False  # the regular check asks Windows about the buttons

    def button(self, event, down: bool) -> None:
        pass

    def focus_lost(self) -> None:
        pass

    def button_is_down(self) -> bool:
        return windows.is_mouse_button_down()

    def is_sideways(self, event) -> bool:
        # Tk reports sideways scrolling as Shift + wheel. The chip has none.
        return bool(event.state & TK_SHIFT) and not windows.is_shift_down()


class _X11Host:
    """The same for X11, which is how Tk shows its windows on Linux.

    It turns each event into what Windows would have reported, so that the rest
    of live mode is the same on both.
    """

    wheel_buttons = False

    def __init__(self, forget: Callable[[int | None], None]) -> None:
        self._forget = forget
        self._root = None
        self._shift = False  # whether Shift is down, as far as the events tell
        self._button = False  # the same for the mouse buttons
        # By X11 key code, which says which physical key it is. Tk can give a
        # key one name when it is pressed and another when it is let go.
        self._keys: dict[int, int | None] = {}  # the key each one was taken for
        self._released: dict[int, tuple[int, object]] = {}  # time and timer

    def before_window(self) -> None:
        pass

    def after_window(self, tk, root) -> None:
        system = root.tk.call("tk", "windowingsystem")
        if system != "x11":  # a Tk built for Wayland may report events differently
            raise NoWindowError(f"this Tk uses {system}, and live mode only knows x11")
        self._root = root
        self.wheel_buttons = tk.TkVersion < 8.7

    def has_focus(self, root) -> bool:
        return root.focus_displayof() is not None

    def state(self, event) -> int:
        alt = TK_ALT if event.state & X11_ALT else 0
        return event.state & (TK_SHIFT | TK_CTRL) | alt

    def key_down(self, event) -> tuple[int | None, int]:
        """Return the key that was pressed and what was held with it."""
        code, state = event.keycode, self.state(event)
        if event.state & X11_SUPER:
            state |= TK_WIN  # for keys only: the mouse never holds the Windows key
        if code == 0:
            # A character put together from several keys, which the chip cannot
            # be told to type. It has no key of its own, so it is not sent.
            return None, state
        if event.keysym_num == 0:
            return VK_NONE, state  # a key with no symbol: nothing to send or report
        if code in self._released:
            time, timer = self._released.pop(code)
            self._root.after_cancel(timer)
            if event.time != time:  # really let go, and now pressed again
                self._forget(self._keys.pop(code, None))
        key = self._keys.setdefault(code, X11_KEYS.get(event.keysym_num))
        self._shift = key in SHIFT_KEYS or bool(event.state & TK_SHIFT)
        if key in KEYPAD_DIGITS:
            # X11 needs Shift for a keypad digit while Num Lock is off. Sent on,
            # it would turn the digit into a symbol.
            state &= ~TK_SHIFT
        return key, state

    def key_up(self, event) -> None:
        """Hold a release back until it is clear that it is not part of a repeat."""
        code = event.keycode
        key = self._keys.get(code, X11_KEYS.get(event.keysym_num))
        self._shift = key not in SHIFT_KEYS and bool(event.state & TK_SHIFT)
        if code in self._released:
            return

        def expire() -> None:
            del self._released[code]
            self._forget(self._keys.pop(code, None))

        timer = self._root.after(X11_RELEASE_WAIT_MS, expire)
        self._released[code] = (event.time, timer)

    def pointer(self, event) -> bool:
        """Note what is held down, from an event that says so truthfully.

        Return True if no button is down any more.
        """
        self._shift = bool(event.state & TK_SHIFT)
        self._button = bool(event.state & X11_BUTTONS)
        return not self._button

    def button(self, event, down: bool) -> None:
        """The same for a button event, which reports how things were before it."""
        self._shift = bool(event.state & TK_SHIFT)
        bit = 0x80 << event.num
        after = event.state | bit if down else event.state & ~bit
        self._button = bool(after & X11_BUTTONS)

    def focus_lost(self) -> None:
        """Forget held keys, because their key-up events go elsewhere."""
        for _, timer in self._released.values():
            self._root.after_cancel(timer)
        self._released.clear()
        self._keys.clear()
        self._shift = False
        self._button = False

    def button_is_down(self) -> bool:
        # Tk cannot ask X11, but every pointer event says which buttons are
        # down. That catches a button-up that went to some other window.
        return self._button

    def is_sideways(self, event) -> bool:
        # Tk marks sideways scrolling by setting Shift, or before version 8.7
        # by flipping it. Either way it then disagrees with the real key.
        return bool(event.state & TK_SHIFT) != self._shift


def _show_window(sender: LiveSender, should_stop: Callable[[], bool]) -> None:
    import tkinter as tk  # here, so the other commands work without Tk

    keyboard = LiveKeyboard(sender)
    mouse = LiveMouse(sender)
    failure: list[BaseException] = []

    host_type = _X11Host if sys.platform == "linux" else _WindowsHost
    host = host_type(keyboard.key_up)
    host.before_window()
    try:
        root = tk.Tk()
    except tk.TclError as error:
        raise NoWindowError(error) from None
    try:
        host.after_window(tk, root)
    except BaseException:
        root.destroy()
        raise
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
        mouse.set_live(host.has_focus(root))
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
        key, state = host.key_down(event)
        if key == VK_F4 and state & TK_ALT:
            root.quit()  # Alt+F4 closes this window, not one on the target
            return "break"
        known = keyboard.key_down(key, state)
        if key not in MODIFIER_KEYS:
            message = HELP if known else UNSUPPORTED
            show_state()
        return "break"  # keep Tk from acting on Tab, Alt or F10 itself

    def on_key_up(event: tk.Event) -> str:
        host.key_up(event)
        return "break"

    def on_focus_out(event: tk.Event) -> None:
        host.focus_lost()
        keyboard.focus_lost()
        mouse.release()
        check_focus()

    def follow(event: tk.Event) -> None:
        check_focus()
        size = pad.winfo_width(), pad.winfo_height()
        mouse.move(event.x, event.y, *size, host.state(event))

    def on_motion(event: tk.Event) -> None:
        if host.pointer(event) and mouse.holding:
            mouse.release()  # where it was, and not after a drag to here
        follow(event)

    def on_button_down(event: tk.Event) -> None:
        if host.wheel_buttons and event.num in X11_WHEEL_BUTTONS:
            on_wheel(event, X11_WHEEL_BUTTONS[event.num])
        else:
            host.button(event, True)
            follow(event)
            mouse.button_down(event.num, host.state(event))

    def on_button_up(event: tk.Event) -> None:
        if not (host.wheel_buttons and event.num in X11_WHEEL_BUTTONS):
            host.button(event, False)
            follow(event)
            mouse.button_up(event.num, host.state(event))

    def on_wheel(event: tk.Event, delta: int | None = None) -> None:
        if not host.is_sideways(event):
            follow(event)
            amount = event.delta if delta is None else delta
            mouse.scroll(amount, host.state(event))

    def on_touchpad_scroll(event: tk.Event) -> None:
        # Tk packs two signed 16-bit amounts together. The low one is vertical.
        follow(event)
        vertical = event.delta & 0xFFFF
        if vertical & 0x8000:
            vertical -= 0x10000
        mouse.scroll(vertical, host.state(event))

    def on_error(kind, error, traceback) -> None:
        # Tk would only print an error from a handler. Stop and report it.
        failure.append(error)
        root.quit()

    def check() -> None:
        nonlocal timer
        timer = root.after(CHECK_EVERY_MS, check)
        if should_stop():
            root.quit()
        # Catches a button-up that went to some other window.
        if mouse.holding and not host.button_is_down():
            mouse.release()
        check_focus()

    root.report_callback_exception = on_error
    root.protocol("WM_DELETE_WINDOW", root.quit)
    root.bind("<KeyPress>", on_key_down)
    root.bind("<KeyRelease>", on_key_up)
    root.bind("<FocusIn>", check_focus)
    root.bind("<FocusOut>", on_focus_out)
    pad.bind("<Enter>", on_motion)
    pad.bind("<Motion>", on_motion)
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
        host.focus_lost()
        root.after_cancel(timer)
        root.destroy()
    if failure:
        raise failure[0]
