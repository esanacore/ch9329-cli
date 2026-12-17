"""Live mode: pass keys typed in a small window to the target computer.

Each key is sent as a quick press and release, never held down. Windows can
take the focus away at any moment (Alt+Tab, Win+L), and the window would then
never hear that a key was let go.
"""

import queue
import signal
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from ch9329_cli import windows
from ch9329_cli.device import Ch9329, ReleaseError
from ch9329_cli.keymap import ALT, CTRL, SHIFT, VIRTUAL_KEYS, Stroke
from ch9329_cli.protocol import Ch9329Error

# Modifier bits in a Tk key event on Windows.
TK_ALT = 0x20000
TK_MODIFIERS = {0x0001: SHIFT, 0x0004: CTRL, TK_ALT: ALT}

# Shift, Ctrl, Alt, and the Windows keys: sent only together with another key.
MODIFIER_KEYS = {0x10, 0x11, 0x12, 0x5B, 0x5C, *range(0xA0, 0xA6)}

# Caps Lock, Num Lock, Scroll Lock: each extra press would flip them again.
LOCK_KEYS = {0x14, 0x90, 0x91}

VK_F4 = 0x73
CHECK_EVERY_MS = 100

LIVE = ("LIVE: your keys go to the other computer", "#1b7f3b")
FINISHING = ("FINISHING: sending what you already typed", "#9a6700")
PAUSED = ("PAUSED: click here to type on the other computer", "#555555")
HELP = "Close this window, or press Alt+F4, to stop."
UNSUPPORTED = "That key is not supported, so nothing was sent."


class SameComputerError(Ch9329Error):
    """The board would type back into the computer running live mode."""

    def __init__(self) -> None:
        super().__init__(
            "the board's USB plug is in this computer. Every key would come back "
            "and be sent again, without end. Plug the board into the other computer "
            "and keep only the serial adapter here."
        )


class KeySender:
    """Sends strokes in order from its own thread, so the window never freezes."""

    def __init__(self, chip: Ch9329):
        self.error: Exception | None = None
        self._chip = chip
        self._strokes: queue.Queue[Stroke | None] = queue.Queue()
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=self._run)
        self._thread.start()

    @property
    def busy(self) -> bool:
        """Whether a stroke is being sent or waiting."""
        return self._strokes.unfinished_tasks > 0

    def send(self, stroke: Stroke) -> None:
        """Queue one stroke."""
        self._strokes.put(stroke)

    def close(self) -> None:
        """Finish the current stroke, including its release, and drop the rest."""
        self._stopping.set()
        self._strokes.put(None)
        self._thread.join()

    def _run(self) -> None:
        while True:
            stroke = self._strokes.get()
            if stroke is None or self._stopping.is_set():
                return
            modifiers, key = stroke
            try:
                self._chip.press_keys(modifiers, (key,))
            except Exception as error:
                self.error = error
                return
            self._strokes.task_done()


class LiveKeyboard:
    """Decides what each key event in the window should send."""

    def __init__(self, sender: KeySender, board_is_here: Callable[[], bool]):
        self._sender = sender
        self._board_is_here = board_is_here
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
        if repeat and (virtual_key in LOCK_KEYS or self._sender.busy):
            return True
        # Checked every time, because the board can be moved while this runs.
        if self._board_is_here():
            raise SameComputerError()
        modifiers = 0
        for tk_bit, modifier in TK_MODIFIERS.items():
            if tk_state & tk_bit:
                modifiers |= modifier
        self._sender.send((modifiers, VIRTUAL_KEYS[virtual_key]))
        return True

    def key_up(self, virtual_key: int) -> None:
        """Note that a key was let go."""
        self._down.discard(virtual_key)

    def focus_lost(self) -> None:
        """Forget held keys, because their key-up events go elsewhere."""
        self._down.clear()


def run_live(chip: Ch9329, board_is_here: Callable[[], bool]) -> None:
    """Show the live window until it is closed or something goes wrong."""
    failure: BaseException | None = None
    with _interrupts_noted() as interrupts:
        sender = KeySender(chip)
        try:
            _show_window(
                sender,
                LiveKeyboard(sender, board_is_here),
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


def _show_window(
    sender: KeySender, keyboard: LiveKeyboard, should_stop: Callable[[], bool]
) -> None:
    import tkinter as tk  # here, so the other commands work without Tk

    windows.disable_input_methods()
    root = tk.Tk()
    root.title("CH9329 live")
    root.geometry("560x140")
    status = tk.Label(root, font=("Segoe UI", 14), fg="white")
    status.pack(fill="both", expand=True)
    note = tk.Label(root, text=HELP, font=("Segoe UI", 10), pady=8)
    note.pack(fill="x")
    failure: list[BaseException] = []

    def show_status(event: tk.Event | None = None) -> None:
        # Ask Windows, because Tk reports focus even when Windows refused it.
        if windows.is_foreground(int(root.wm_frame(), 16)):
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
        show_status()

    def on_error(kind, error, traceback) -> None:
        # Tk would only print an error from a handler. Stop and report it.
        failure.append(error)
        root.quit()

    def check() -> None:
        nonlocal timer
        timer = root.after(CHECK_EVERY_MS, check)
        if should_stop():
            root.quit()
        show_status()

    root.report_callback_exception = on_error
    root.protocol("WM_DELETE_WINDOW", root.quit)
    root.bind("<KeyPress>", on_key_down)
    root.bind("<KeyRelease>", on_key_up)
    root.bind("<FocusIn>", show_status)
    root.bind("<FocusOut>", on_focus_out)
    timer = root.after(CHECK_EVERY_MS, check)
    root.focus_force()
    try:
        show_status()
        root.mainloop()
    finally:
        root.after_cancel(timer)
        root.destroy()
    if failure:
        raise failure[0]
