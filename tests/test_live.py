"""Live mode tests: what each key sends, and that it always stops cleanly."""

import signal
import sys
import threading
import time
from dataclasses import replace
from types import SimpleNamespace

import pytest

import serial

from ch9329_cli import device, live
from ch9329_cli.device import Ch9329, NoReplyError, ReleaseError
from ch9329_cli.keymap import ALT, CTRL, SHIFT, WIN
from ch9329_cli.live import (
    LiveKeyboard,
    LiveMouse,
    LiveSender,
    MouseState,
    SameComputerError,
)

from ch9329_cli.protocol import ChipError, ProtocolError

from fake_chip import FakeChip, frame

VK_A, VK_B, VK_BACKSPACE, VK_SHIFT = 0x41, 0x42, 0x08, 0x10
A, B, BACKSPACE = 0x04, 0x05, 0x2A


class RecordingSender:
    """Stands in for LiveSender and records the actions."""

    def __init__(self):
        self.busy = False
        self.typing = False
        self.away = False
        self.caps_lock = False
        self.strokes = []

    def send(self, action):
        if not self.away:
            self.strokes.append(action)
        return not self.away


@pytest.fixture(autouse=True)
def quick_retries(monkeypatch):
    monkeypatch.setattr(live, "RETRY_S", 0.01)
    monkeypatch.setattr(live, "IDLE_CHECK_S", 60)  # only where a test asks for it


@pytest.fixture
def sender():
    return RecordingSender()


@pytest.fixture
def keyboard(sender):
    return LiveKeyboard(sender)


@pytest.mark.parametrize(
    ("tk_state", "modifiers"),
    [
        (0, 0),
        (0x0001, SHIFT),
        (0x0004, CTRL),
        (0x20000, ALT),
        (0x20005, SHIFT | CTRL | ALT),
        (0x0002 | 0x0008 | 0x40000, 0),  # Caps Lock, Num Lock, extended key
    ],
)
def test_modifiers_are_sent_with_the_key(sender, keyboard, tk_state, modifiers):
    assert keyboard.key_down(VK_A, tk_state)
    assert sender.strokes == [(modifiers, A)]


def test_a_modifier_alone_sends_nothing(sender, keyboard):
    assert keyboard.key_down(VK_SHIFT, 0)
    assert sender.strokes == []


def test_an_unknown_key_sends_nothing_and_is_reported(sender, keyboard):
    assert not keyboard.key_down(0xE7, 0)
    assert sender.strokes == []


def test_a_held_key_repeats_only_while_the_board_keeps_up(sender, keyboard):
    keyboard.key_down(VK_BACKSPACE, 0)
    keyboard.key_down(VK_BACKSPACE, 0)
    sender.typing = True
    keyboard.key_down(VK_BACKSPACE, 0)
    assert sender.strokes == [(0, BACKSPACE)] * 2


@pytest.mark.parametrize("lock_key", [0x14, 0x90, 0x91])
def test_a_held_lock_key_is_sent_once(sender, keyboard, lock_key):
    for _ in range(5):
        keyboard.key_down(lock_key, 0)
    assert len(sender.strokes) == 1


def test_fast_typing_is_never_dropped(sender, keyboard):
    sender.typing = True
    for key in (VK_A, VK_B):
        keyboard.key_down(key, 0)
        keyboard.key_up(key)
    keyboard.key_down(VK_A, 0)
    assert sender.strokes == [(0, A), (0, B), (0, A)]


def test_losing_focus_forgets_held_keys(sender, keyboard):
    sender.typing = True
    keyboard.key_down(VK_A, 0)
    keyboard.focus_lost()
    keyboard.key_down(VK_A, 0)
    assert sender.strokes == [(0, A)] * 2


def reports(fake):
    """The key code in each keyboard report, with 0 for a release."""
    return [raw[7] for raw in fake.injected]


def wait_for(condition):
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline


def outcome(sender, chip):
    """What run_live would raise once the sender has stopped."""
    sender._thread.join(5)
    assert not sender._thread.is_alive()
    return live._what_to_report(chip, sender.error)


def wait_until_sent(sender):
    wait_for(lambda: not sender.busy)


def test_stops_before_sending_if_the_board_moves_to_this_computer():
    here = [False]
    fake = FakeChip()
    sender = LiveSender(Ch9329(fake), lambda: here[0])
    sender.send(MouseState(1, 1))
    wait_until_sent(sender)
    here[0] = True
    for action in ((0, A), MouseState(2, 2)):
        with pytest.raises(SameComputerError):
            sender.send(action)
    sender.close()
    assert len(fake.injected) == 1


def test_sender_presses_and_releases_in_order(monkeypatch):
    monkeypatch.setattr(device.time, "sleep", lambda seconds: None)
    fake = FakeChip()
    sender = LiveSender(Ch9329(fake), lambda: False)
    sender.send((0, A))
    sender.send((0, B))
    wait_until_sent(sender)
    sender.close()
    assert reports(fake) == [A, 0, B, 0]


def test_closing_finishes_the_current_key_and_drops_the_rest(monkeypatch):
    pressed, let_go = threading.Event(), threading.Event()

    def hold(seconds):
        pressed.set()
        let_go.wait(5)

    monkeypatch.setattr(device.time, "sleep", hold)
    fake = FakeChip()
    sender = LiveSender(Ch9329(fake), lambda: False)
    sender.send((0, A))
    sender.send((0, B))
    assert pressed.wait(5)
    assert sender.busy
    threading.Timer(0.05, let_go.set).start()
    sender.close()
    assert reports(fake) == [A, 0]


def test_a_board_that_stays_silent_is_reported_on_closing(monkeypatch):
    fake = FakeChip()
    fake.script = [b"", None, None] + [b""] * 10000

    def window(sender, should_stop):
        sender.send((0, A))
        wait_for(lambda: sender.away)
        sender.send((0, B))
        assert not should_stop()

    monkeypatch.setattr(live, "_show_window", window)
    with pytest.raises(NoReplyError):
        live.run_live(Ch9329(fake), lambda: False)
    assert reports(fake) == [A, 0, 0]


def test_a_window_error_still_stops_the_sender(monkeypatch):
    senders = []

    def window(sender, should_stop):
        senders.append(sender)
        raise KeyboardInterrupt

    monkeypatch.setattr(live, "_show_window", window)
    with pytest.raises(KeyboardInterrupt):
        live.run_live(Ch9329(FakeChip()), lambda: False)
    assert not senders[0]._thread.is_alive()


@pytest.mark.parametrize("ending", [KeyboardInterrupt(), SameComputerError(), None])
def test_a_key_that_may_be_stuck_is_always_reported(monkeypatch, ending):
    monkeypatch.setattr(device.time, "sleep", lambda seconds: None)
    fake = FakeChip()
    fake.script = [None] + [b""] * 10000

    def window(sender, should_stop):
        sender.send((0, A))
        wait_for(lambda: sender.away)
        if ending is not None:
            raise ending

    monkeypatch.setattr(live, "_show_window", window)
    with pytest.raises(ReleaseError):
        live.run_live(Ch9329(fake), lambda: False)


def test_ctrl_c_while_a_key_is_down_still_releases_it(monkeypatch):
    pressed, let_go = threading.Event(), threading.Event()

    def hold(seconds):
        pressed.set()
        let_go.wait(5)

    def window(sender, should_stop):
        sender.send((0, A))
        assert pressed.wait(5)
        assert not should_stop()
        signal.raise_signal(signal.SIGINT)
        assert should_stop()
        let_go.set()

    monkeypatch.setattr(device.time, "sleep", hold)
    monkeypatch.setattr(live, "_show_window", window)
    before = signal.getsignal(signal.SIGINT)
    fake = FakeChip()
    with pytest.raises(KeyboardInterrupt):
        live.run_live(Ch9329(fake), lambda: False)
    assert reports(fake) == [A, 0]
    assert signal.getsignal(signal.SIGINT) is before


class FakeTk:
    """Stands in for tkinter. ``script`` plays the user once the window is up."""

    def __init__(self, script):
        self.script = script
        self.handlers = {}
        self.labels = []
        self.buttons = {}
        self.clipboard = None
        self.timers = {}
        self.delays = {}
        self.calls = []
        self.tk = SimpleNamespace(call=self.call)
        self.running = False
        self.destroyed = False

    # The module: tkinter.Tk() and tkinter.Label()
    def Tk(self):
        if self.no_display:
            raise self.TclError("no display name and no $DISPLAY environment variable")
        return self

    no_display = False
    windowing_system = "x11"

    def call(self, *args):
        """Answer a Tcl command, as root.tk.call does."""
        if args == ("tk", "windowingsystem"):
            return self.windowing_system
        self.calls.append(args)

    TkVersion = 9.0
    Event = object  # named in type hints, which Python reads at once before 3.14

    def Frame(self, root):
        return self

    def pack(self, **options):
        pass

    def Label(self, root, **options):
        label = SimpleNamespace(options=options, pack=self.pack)
        label.config = options.update
        label.bind = lambda name, handler: self.bind(f"pad {name}", handler)
        label.winfo_width = lambda: 101
        label.winfo_height = lambda: 51
        self.labels.append(label)
        return label

    def Button(self, root, **options):
        self.handlers[options["text"]] = lambda event: options["command"]()
        button = SimpleNamespace(pack=self.pack, config=options.update)
        self.buttons[options["text"]] = options
        return button

    class TclError(Exception):
        pass

    def clipboard_get(self):
        if self.clipboard is None:
            raise self.TclError("no text")
        return self.clipboard

    # The window
    def title(self, text):
        pass

    geometry = title

    def update_idletasks(self):
        pass

    def minsize(self, width, height):
        pass

    def winfo_reqwidth(self):
        return 600

    def focus_force(self):
        pass

    def wm_frame(self):
        return "0x2a"

    def protocol(self, name, handler):
        self.handlers[name] = handler

    bind = protocol

    def focus_displayof(self):
        return self if self.foreground[0] else None

    def after(self, delay, handler):
        timer = len(self.delays)
        self.timers[timer] = handler
        self.delays[timer] = delay
        return timer

    def after_cancel(self, timer):
        del self.timers[timer]

    def mainloop(self):
        self.running = True
        self.script(self)

    def quit(self):
        self.running = False

    def destroy(self):
        self.destroyed = True

    # What the script can do and see
    def fire(self, name, **event):
        """Run a handler the way Tk does, passing errors to the error hook."""
        try:
            return self.handlers[name](SimpleNamespace(**{"state": 0, **event}))
        except Exception as error:
            self.report_callback_exception(type(error), error, None)

    def tick(self, delay=live.CHECK_EVERY_MS):
        """Let the timers that were set for this delay run out."""
        for timer in [timer for timer in self.timers if self.delays[timer] == delay]:
            self.timers.pop(timer)()

    @property
    def status(self):
        return self.labels[0].options["text"].split(":")[0]


@pytest.fixture
def show(monkeypatch, sender):
    """Run the window code with a script, and return the fake window."""
    foreground = [True]
    monkeypatch.setattr(live.sys, "platform", "win32")
    monkeypatch.setattr(
        live.windows, "is_foreground", lambda window: window == 0x2A and foreground[0]
    )
    monkeypatch.setattr(live.windows, "disable_input_methods", lambda: None)

    button_down = [True]
    monkeypatch.setattr(live.windows, "is_mouse_button_down", lambda: button_down[0])
    monkeypatch.setattr(live.windows, "is_shift_down", lambda: False)
    monkeypatch.setattr(live, "ACTIVATION_S", 0)

    def run(script, should_stop=lambda: False):
        tk = FakeTk(script)
        tk.foreground = foreground
        tk.button_down = button_down
        monkeypatch.setitem(sys.modules, "tkinter", tk)
        live._show_window(sender, should_stop)
        return tk

    return run


@pytest.fixture
def show_x11(monkeypatch, sender):
    """The same on Linux, where asking Windows anything is a mistake."""
    monkeypatch.setattr(live.sys, "platform", "linux")
    monkeypatch.setattr(live, "windows", None)
    monkeypatch.setattr(live, "ACTIVATION_S", 0)

    def run(script, version=8.6):
        monkeypatch.setattr(FakeTk, "TkVersion", version)
        tk = FakeTk(script)
        tk.foreground = [True]
        monkeypatch.setitem(sys.modules, "tkinter", tk)
        live._show_window(sender, lambda: False)
        return tk

    return run


def test_window_sends_keys_and_stops_tk_from_using_them(show, sender):
    def script(tk):
        assert tk.fire("<KeyPress>", keycode=VK_A, state=0x0001) == "break"
        assert tk.fire("<KeyRelease>", keycode=VK_A, state=0) == "break"

    tk = show(script)
    assert sender.strokes == [(SHIFT, A)]
    assert tk.destroyed and tk.timers == {}


def test_alt_f4_closes_the_window_and_is_not_sent(show, sender):
    def script(tk):
        tk.fire("<KeyPress>", keycode=0x73, state=0)
        assert tk.running
        tk.fire("<KeyPress>", keycode=0x73, state=0x20000)
        assert not tk.running

    show(script)
    assert sender.strokes == [(0, 0x3D)]


@pytest.mark.parametrize(
    ("button", "stroke"),
    [
        ("Windows key", (WIN, 0)),
        ("Alt+Tab", (ALT, 0x2B)),
        ("Print Screen", (0, 0x46)),
        ("Task Manager", (CTRL | SHIFT, 0x29)),
        ("Ctrl+Alt+Delete", (CTRL | ALT, 0x4C)),
    ],
)
def test_each_button_sends_its_own_keys(show, sender, button, stroke):
    show(lambda tk: tk.fire(button))
    assert sender.strokes == [stroke]


def test_the_windows_key_is_pressed_alone_and_let_go():
    fake = FakeChip()
    sender = LiveSender(Ch9329(fake), lambda: False)
    sender.send(live.BUTTONS["Windows key"])
    wait_until_sent(sender)
    sender.close()
    assert [raw[5:-1] for raw in fake.injected] == [b"\x08" + bytes(7), bytes(8)]


def test_win_and_the_next_key(sender, keyboard):
    keyboard.win_next = True
    keyboard.key_down(VK_SHIFT, 0)  # Win+Shift+A: Shift alone does not use it up
    assert not keyboard.key_down(0xE7, 0)  # nor does an unknown key
    keyboard.key_down(VK_A, 0x0001)
    for _ in range(3):
        keyboard.key_down(VK_A, 0x0001)  # held a little too long
    assert sender.strokes == [(WIN | SHIFT, A)]
    keyboard.key_up(VK_A)
    for _ in range(2):
        keyboard.key_down(VK_A, 0)
    assert sender.strokes[1:] == [(0, A)] * 2


def test_losing_focus_cancels_win_and_the_next_key(sender, keyboard):
    keyboard.win_next = True
    keyboard.focus_lost()
    keyboard.key_down(VK_A, 0)
    assert sender.strokes == [(0, A)]


def test_the_win_button_stays_in_until_a_key_is_pressed(show, sender):
    def script(tk):
        button, note = tk.buttons[live.WIN_NEXT], tk.labels[-1].options
        assert button["relief"] == "raised"
        tk.fire(live.WIN_NEXT)
        tk.fire("<KeyPress>", keycode=VK_SHIFT)
        assert (button["relief"], note["text"]) == ("sunken", live.WIN_NEXT_HELP)
        tk.fire("<KeyPress>", keycode=VK_A)
        assert (button["relief"], note["text"]) == ("raised", live.HELP)
        for cancel in (live.WIN_NEXT, "<FocusOut>"):
            tk.fire(live.WIN_NEXT)
            tk.fire(cancel)
            assert (button["relief"], note["text"]) == ("raised", live.HELP)
        tk.fire("<KeyPress>", keycode=VK_B)

    show(script)
    assert sender.strokes == [(WIN, A), (0, B)]


def test_the_clipboard_is_typed(show, sender):
    def script(tk):
        button = tk.buttons[live.TYPE_CLIPBOARD]
        tk.clipboard = "aB\n"
        tk.fire(live.TYPE_CLIPBOARD)
        text = sender.strokes[0]
        assert text.strokes == [(0, A), (SHIFT, B), (0, 0x28)]
        assert tk.labels[0].options["text"] == "TYPING: 3 characters left"
        assert button["text"] == live.STOP_TYPING
        text.left = 0
        tk.tick()
        assert (tk.status, button["text"]) == ("LIVE", live.TYPE_CLIPBOARD)

    show(script)


def test_a_second_click_stops_typing(show, sender):
    def script(tk):
        tk.clipboard = "ab"
        tk.fire(live.TYPE_CLIPBOARD)
        tk.fire(live.TYPE_CLIPBOARD)
        assert tk.status == "LIVE"

    show(script)
    assert len(sender.strokes) == 1
    assert sender.strokes[0].stopped


@pytest.mark.parametrize(
    ("clipboard", "message"),
    [(None, live.NO_TEXT), ("", live.NO_TEXT), ("a\u20ac", "Nothing was typed: no US")],
)
def test_a_clipboard_that_cannot_be_typed(show, sender, clipboard, message):
    def script(tk):
        tk.clipboard = clipboard
        tk.fire(live.TYPE_CLIPBOARD)
        assert tk.labels[-1].options["text"].startswith(message)
        assert tk.status == "LIVE"

    show(script)
    assert sender.strokes == []


def test_the_close_button_stops_the_loop(show):
    def script(tk):
        tk.handlers["WM_DELETE_WINDOW"]()
        assert not tk.running

    show(script)


def test_an_error_in_a_key_handler_closes_the_window_and_is_raised(show, sender):
    def script(tk):
        tk.fire("<KeyPress>", keycode=VK_A, state=0)
        assert not tk.running

    def refuse(action):
        raise SameComputerError

    sender.send = refuse
    with pytest.raises(SameComputerError):
        show(script)


def test_the_window_checks_regularly_whether_to_stop(show):
    stop = [False]

    def script(tk):
        tk.tick()
        assert tk.running
        stop[0] = True
        tk.tick()
        assert not tk.running

    show(script, should_stop=lambda: stop[0])


def test_the_label_follows_the_real_focus(show, sender):
    def script(tk):
        assert tk.status == "LIVE"
        tk.fire("<KeyPress>", keycode=VK_A, state=0)
        tk.foreground[0] = False
        sender.busy = True
        tk.fire("<FocusOut>")
        assert tk.status == "FINISHING"
        sender.busy = False
        tk.tick()
        assert tk.status == "PAUSED"
        # Tk reports focus here even when Windows refused it.
        tk.fire("<FocusIn>")
        assert tk.status == "PAUSED"
        # The key-up went elsewhere, so this is a new press, not a repeat.
        sender.typing = True
        tk.fire("<KeyPress>", keycode=VK_A, state=0)

    show(script)
    assert sender.strokes == [(0, A)] * 2


def test_an_unsupported_key_is_mentioned_until_the_next_key(show):
    def script(tk):
        tk.fire("<KeyPress>", keycode=0xE7, state=0)
        assert tk.labels[2].options["text"] == live.UNSUPPORTED
        tk.fire("<KeyPress>", keycode=VK_A, state=0)
        assert tk.labels[2].options["text"] == live.HELP

    show(script)


def test_input_methods_are_off_before_the_window_opens(show, monkeypatch):
    order = []
    monkeypatch.setattr(
        live.windows, "disable_input_methods", lambda: order.append("ime off")
    )
    monkeypatch.setattr(FakeTk, "Tk", lambda self: order.append("window") or self)
    show(lambda tk: None)
    assert order == ["ime off", "window"]


PAD = (101, 51)  # so that pixel 100, 50 is the far corner


@pytest.fixture
def clock(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(live.time, "monotonic", lambda: now[0])
    return now


@pytest.fixture
def mouse(sender, clock):
    mouse = LiveMouse(sender)
    mouse.set_live(True)
    clock[0] += 1
    return mouse


@pytest.mark.parametrize(
    ("pixel", "position"),
    [
        ((0, 0), (0, 0)),
        ((100, 50), (4095, 4095)),
        ((50, 25), (2047, 2047)),
        ((-30, 900), (0, 4095)),  # dragged off the pad
    ],
)
def test_the_pad_covers_the_whole_target_screen(sender, mouse, pixel, position):
    mouse.move(*pixel, *PAD)
    assert sender.strokes == [MouseState(*position)]


def test_a_pad_squeezed_to_nothing_is_harmless(sender, mouse):
    mouse.move(0, 0, 1, 1)
    assert sender.strokes == [MouseState(0, 0)]


@pytest.mark.parametrize(("tk_button", "bit"), [(1, 1), (2, 4), (3, 2)])
def test_a_drag_holds_the_right_button(sender, mouse, tk_button, bit):
    mouse.move(0, 0, *PAD)
    mouse.button_down(tk_button)
    mouse.move(100, 50, *PAD)
    mouse.button_up(tk_button)
    assert sender.strokes == [
        MouseState(0, 0),
        MouseState(0, 0, bit, button_changed=True),
        MouseState(4095, 4095, bit),
        MouseState(4095, 4095, 0, button_changed=True),
    ]


def test_an_unknown_button_is_ignored(sender, mouse):
    mouse.button_down(4)
    mouse.button_up(4)
    assert sender.strokes == []


def test_the_click_that_activates_the_window_is_not_sent(sender, mouse, clock):
    mouse.set_live(False)
    mouse.set_live(True)
    clock[0] += 0.1
    mouse.button_down(1)
    mouse.button_up(1)
    assert sender.strokes == []
    clock[0] += 0.3
    mouse.set_live(True)
    mouse.button_down(1)
    assert mouse.holding


def test_losing_focus_lets_go_and_then_nothing_is_sent(sender, mouse):
    mouse.button_down(1)
    mouse.set_live(False)
    assert sender.strokes[-1] == MouseState(0, 0, 0, button_changed=True)
    del sender.strokes[:]
    mouse.move(5, 5, *PAD)
    mouse.button_down(1)
    mouse.scroll(120)
    assert sender.strokes == []


def test_scrolling_is_sent_in_whole_notches(sender, mouse):
    for delta in (120, -240, 50, 50, 50, -30, 120 * 500):
        mouse.scroll(delta)
    assert [state.wheel for state in sender.strokes] == [1, -2, 1, 127]


MOVE, FURTHER = MouseState(1, 1), MouseState(2, 2)
UP, DOWN = MouseState(1, 1, wheel=1), MouseState(1, 1, wheel=-1)
PRESS = MouseState(1, 1, 1, button_changed=True)
DRAG = MouseState(2, 2, 1)


@pytest.mark.parametrize(
    ("waiting", "new", "merged"),
    [
        (MOVE, FURTHER, FURTHER),
        (MOVE, UP, UP),
        (UP, UP, MouseState(1, 1, wheel=2)),
        (UP, DOWN, MouseState(1, 1)),
        (UP, MOVE, UP),
        (UP, FURTHER, None),
        (UP, replace(UP, modifiers=CTRL), None),
        (replace(UP, modifiers=CTRL), MOVE, replace(UP, modifiers=CTRL)),
        (replace(UP, modifiers=CTRL), FURTHER, None),
        (DRAG, replace(DRAG, modifiers=CTRL), replace(DRAG, modifiers=CTRL)),
        (MOVE, PRESS, None),
        (PRESS, DRAG, None),
        ((0, A), MOVE, None),
        (MOVE, (0, A), None),
    ],
)
def test_only_movement_and_scrolling_are_merged(waiting, new, merged):
    assert live._merged(waiting, new) == merged


def test_merged_scrolling_stays_in_range():
    fast = MouseState(1, 1, wheel=-100)
    assert live._merged(fast, fast).wheel == -127


def test_a_fast_mouse_does_not_build_up_a_queue(monkeypatch):
    pressed, let_go = threading.Event(), threading.Event()

    def hold(seconds):
        pressed.set()
        let_go.wait(5)

    monkeypatch.setattr(device.time, "sleep", hold)
    fake = FakeChip()
    sender = LiveSender(Ch9329(fake), lambda: False)
    sender.send((0, A))
    assert pressed.wait(5)
    for x in range(500):
        sender.send(MouseState(x, 0))
    let_go.set()
    wait_until_sent(sender)
    sender.close()
    assert len(fake.injected) == 3
    assert fake.injected[-1][7:9] == (499).to_bytes(2, "little")


def test_closing_during_a_drag_lets_go_of_the_button():
    fake = FakeChip()
    sender = LiveSender(Ch9329(fake), lambda: False)
    sender.send(MouseState(7, 9, 1, button_changed=True))
    wait_until_sent(sender)
    sender.close()
    assert sender.error is None
    assert [raw[6:] for raw in fake.injected][1:] == [
        bytes.fromhex("00 0700 0900 00") + fake.injected[1][-1:]
    ]


def test_a_key_error_during_a_drag_lets_go_of_the_button():
    fake = FakeChip()
    fake.script = [None, b""]
    sender = LiveSender(Ch9329(fake), lambda: False)
    sender.send(MouseState(7, 9, 1, button_changed=True))
    sender.send((0, A))
    # Two presses, four frames to let go, then two more to make sure.
    wait_for(lambda: len(fake.injected) >= 8 and not sender.busy)
    sender.close()
    assert sender.error is None
    assert fake.injected[-1][3] == 0x04 and fake.injected[-1][6] == 0


def test_window_passes_on_mouse_events(show, sender):
    def script(tk):
        ctrl = 0x0004
        end = {"x": 100, "y": 50}
        tk.fire("pad <Motion>", x=100, y=0, state=ctrl)
        tk.fire("pad <ButtonPress>", x=100, y=0, num=3, state=ctrl)
        tk.fire("pad <ButtonRelease>", **end, num=3, state=ctrl)
        tk.fire("pad <MouseWheel>", **end, delta=-120, state=ctrl)
        sideways = 5 << 16
        down = -120 & 0xFFFF
        tk.fire("pad <TouchpadScroll>", **end, delta=sideways | down, state=ctrl)
        tk.fire("pad <TouchpadScroll>", **end, delta=120)

    show(script)
    corner = (4095, 4095)
    assert [state for state in sender.strokes if state.button_changed] == [
        MouseState(4095, 0, 2, modifiers=CTRL, button_changed=True),
        MouseState(*corner, 0, modifiers=CTRL, button_changed=True),
    ]
    scrolls = [state for state in sender.strokes if state.wheel]
    assert [(state.wheel, state.modifiers) for state in scrolls] == [
        (-1, CTRL),
        (-1, CTRL),
        (1, 0),
    ]


def test_window_lets_go_when_no_button_is_physically_down(show, sender):
    def script(tk):
        tk.fire("pad <ButtonPress>", x=0, y=0, num=1)
        tk.tick()
        assert sender.strokes[-1].buttons == 1
        tk.button_down[0] = False
        tk.tick()
        assert sender.strokes[-1] == MouseState(0, 0, 0, button_changed=True)

    show(script)


@pytest.mark.parametrize("still_foreground", [False, True])
def test_window_lets_go_when_focus_is_lost(show, sender, still_foreground):
    def script(tk):
        tk.fire("pad <ButtonPress>", x=0, y=0, num=1)
        tk.foreground[0] = still_foreground
        tk.fire("<FocusOut>")
        assert sender.strokes[-1] == MouseState(0, 0, 0, button_changed=True)

    show(script)


def test_hovering_over_the_window_without_focus_sends_nothing(show, sender):
    def script(tk):
        tk.foreground[0] = False
        tk.fire("pad <Motion>", x=5, y=5)
        tk.fire("pad <MouseWheel>", x=5, y=5, delta=120)

    show(script)
    assert sender.strokes == []


def test_older_tk_has_no_touchpad_event(show, monkeypatch):
    monkeypatch.setattr(FakeTk, "TkVersion", 8.6)
    tk = show(lambda tk: None)
    assert "pad <TouchpadScroll>" not in tk.handlers


@pytest.mark.parametrize(
    ("name", "details"),
    [
        ("<MouseWheel>", {"delta": 120}),
        ("<TouchpadScroll>", {"delta": 120}),
        ("<ButtonPress>", {"num": 1}),
    ],
)
def test_window_acts_where_the_pointer_is_now(show, sender, name, details):
    def script(tk):
        tk.fire("pad <Motion>", x=0, y=0)
        # Moved while paused, then back with Alt+Tab: no movement to report.
        tk.foreground[0] = False
        tk.fire("pad <Motion>", x=100, y=50)
        tk.foreground[0] = True
        tk.fire(f"pad {name}", x=100, y=50, **details)

    show(script)
    last = sender.strokes[-1]
    assert (last.x, last.y) == (4095, 4095)
    assert last.wheel or last.button_changed


def test_the_pointer_is_followed_as_soon_as_it_enters_the_pad(show, sender):
    show(lambda tk: tk.fire("pad <Enter>", x=100, y=50))
    assert sender.strokes == [MouseState(4095, 4095)]


def test_sideways_scrolling_is_not_sent_as_vertical(show, sender):
    show(lambda tk: tk.fire("pad <MouseWheel>", x=0, y=0, delta=120, state=0x0001))
    assert sender.strokes == []


def test_scrolling_with_shift_held_is_sent(show, sender, monkeypatch):
    def script(tk):
        monkeypatch.setattr(live.windows, "is_shift_down", lambda: True)
        tk.fire("pad <MouseWheel>", x=0, y=0, delta=120, state=0x0001)

    show(script)
    assert sender.strokes[-1] == MouseState(0, 0, wheel=1, modifiers=SHIFT)


def test_scrolling_during_a_drag_keeps_the_button_down(sender, mouse):
    mouse.button_down(1)
    mouse.scroll(120)
    assert sender.strokes[-1] == MouseState(0, 0, 1, wheel=1)


def test_two_buttons_can_be_held_at_once(sender, mouse):
    mouse.button_down(1)
    mouse.button_down(3)
    mouse.button_up(3)
    mouse.button_up(1)
    assert [state.buttons for state in sender.strokes] == [1, 3, 1, 0]


def test_touchpad_jitter_does_not_scroll(sender, mouse):
    for delta in (-1, 1, -50, -50):
        mouse.scroll(delta)
    assert sender.strokes == []
    mouse.scroll(-50)
    assert [state.wheel for state in sender.strokes] == [-1]


def test_mouse_movement_does_not_count_as_typing(monkeypatch):
    pressed, let_go = threading.Event(), threading.Event()

    def hold(seconds):
        pressed.set()
        let_go.wait(5)

    monkeypatch.setattr(device.time, "sleep", hold)
    sender = LiveSender(Ch9329(FakeChip()), lambda: False)
    assert not sender.typing
    sender.send((0, A))
    assert pressed.wait(5)
    sender.send(MouseState(1, 1))
    assert sender.typing
    sender.send((0, B))
    let_go.set()
    wait_until_sent(sender)
    assert not sender.typing
    sender.close()


def test_a_waiting_mouse_action_alone_is_not_typing():
    started, finish = threading.Event(), threading.Event()

    class SlowChip(FakeChip):
        def write(self, raw):
            started.set()
            finish.wait(5)
            super().write(raw)

    sender = LiveSender(Ch9329(SlowChip()), lambda: False)
    sender.send(MouseState(1, 1))
    assert started.wait(5)
    sender.send(MouseState(2, 2))
    assert sender.busy and not sender.typing
    sender.send((0, A))
    assert sender.typing
    finish.set()
    sender.close()


def test_modifiers_go_with_buttons_but_not_with_plain_movement(sender, mouse):
    ctrl, shift = 0x0004, 0x0001
    mouse.move(0, 0, *PAD, ctrl)
    mouse.button_down(1, ctrl)
    mouse.move(0, 0, *PAD, ctrl | shift)
    mouse.button_up(1, shift)
    mouse.move(0, 0, *PAD, shift)
    sent = [state.modifiers for state in sender.strokes]
    assert sent == [0, CTRL, CTRL | SHIFT, SHIFT, 0]


@pytest.mark.parametrize("last_state", [0x0004, 0])
def test_losing_focus_lets_go_of_the_button_before_the_modifier(
    sender, mouse, last_state
):
    mouse.button_down(1, 0x0004)
    mouse.move(0, 0, *PAD, last_state)
    mouse.set_live(False)
    modifiers = CTRL if last_state else 0
    assert sender.strokes[-1] == MouseState(
        0, 0, modifiers=modifiers, button_changed=True
    )


def test_ctrl_click_reaches_the_board_in_order():
    fake = FakeChip()
    sender = LiveSender(Ch9329(fake), lambda: False)
    sender.send(MouseState(0, 0, 1, modifiers=CTRL, button_changed=True))
    sender.send(MouseState(0, 0, 0, modifiers=CTRL, button_changed=True))
    wait_until_sent(sender)
    sender.close()
    held = [(raw[3], raw[5] if raw[3] == 0x02 else raw[6]) for raw in fake.injected]
    assert held == [(2, CTRL), (4, 1), (4, 0), (2, 0)]


@pytest.mark.parametrize("ending", ["focus lost", "button-up missed"])
def test_a_ctrl_drag_ends_with_ctrl_still_down(show, sender, ending):
    """Otherwise a copy on the target would turn into a move."""

    def script(tk):
        tk.fire("pad <ButtonPress>", x=0, y=0, num=1, state=0x0004)
        tk.fire("pad <Motion>", x=100, y=50, state=0x0004)
        if ending == "focus lost":
            tk.fire("<FocusOut>")
        else:
            tk.button_down[0] = False
            tk.tick()

    show(script)
    assert sender.strokes[-1] == MouseState(
        4095, 4095, modifiers=CTRL, button_changed=True
    )


def test_fast_ctrl_scrolling_does_not_build_up_a_queue(show, monkeypatch, sender):
    started, finish = threading.Event(), threading.Event()

    class SlowChip(FakeChip):
        def write(self, raw):
            started.set()
            finish.wait(5)
            super().write(raw)

    fake = SlowChip()
    real_sender = LiveSender(Ch9329(fake), lambda: False)
    sender.send = real_sender.send

    def script(tk):
        tk.fire("pad <Motion>", x=100, y=50)
        assert started.wait(5)
        for _ in range(50):
            tk.fire("pad <MouseWheel>", x=100, y=50, delta=120, state=0x0004)

    show(script)
    finish.set()
    wait_until_sent(real_sender)
    real_sender.close()
    assert len(fake.injected) <= 5
    assert sum(raw[11] for raw in fake.injected if raw[3] == 0x04) == 50


def test_losing_focus_before_any_drag_movement_keeps_the_order(sender, mouse):
    mouse.button_down(1, 0x0004)
    mouse.set_live(False)
    assert sender.strokes[-1] == MouseState(0, 0, modifiers=CTRL, button_changed=True)


def typed(fake):
    """The (modifiers, key) pairs pressed, without the releases."""
    frames = [raw for raw in fake.injected if raw[3] == 0x02]
    return [(raw[5], raw[7]) for raw in frames if raw[5] or raw[7]]


@pytest.mark.parametrize(
    ("locks", "pressed"),
    [
        (0x00, [(0, A), (SHIFT, B), (SHIFT, 0x1E)]),
        (0x02, [(SHIFT, A), (0, B), (SHIFT, 0x1E)]),  # Caps Lock is on
    ],
)
def test_text_comes_out_right_whatever_caps_lock_is(monkeypatch, locks, pressed):
    monkeypatch.setattr(device.time, "sleep", lambda seconds: None)
    fake = FakeChip(info=bytes([0x38, 0x01, locks, 0, 0, 0, 0, 0]))
    sender = LiveSender(Ch9329(fake), lambda: False)
    text = live.Text([(0, A), (SHIFT, B), (SHIFT, 0x1E)])
    sender.send(text)
    wait_until_sent(sender)
    sender.close()
    assert typed(fake) == pressed
    assert text.left == 0


@pytest.mark.parametrize("how", ["stopped", "closed", "board moved here"])
def test_typing_a_text_can_be_cut_short(monkeypatch, how):
    here = [False]
    closers = []

    def hold(seconds):
        assert sender.typing
        if text.left == 2:
            if how == "stopped":
                text.stopped = True
            elif how == "closed":
                closers.append(threading.Thread(target=sender.close))
                closers[0].start()
                wait_for(lambda: sender._stopping)
            else:
                here[0] = True

    monkeypatch.setattr(device.time, "sleep", hold)
    fake = FakeChip()
    sender = LiveSender(Ch9329(fake), lambda: here[0])
    text = live.Text([(0, A)] * 3)
    sender.send(text)
    if how == "stopped":
        wait_until_sent(sender)
        assert sender.error is None
        sender.close()
    sender._thread.join(5)
    assert typed(fake) == [(0, A)] * 2
    assert isinstance(sender.error, SameComputerError) == (how == "board moved here")


def test_a_waiting_action_is_not_sent_if_the_board_moves_here(monkeypatch):
    here = [False]

    def hold(seconds):
        sender.send((0, B))
        here[0] = True

    monkeypatch.setattr(device.time, "sleep", hold)
    fake = FakeChip()
    sender = LiveSender(Ch9329(fake), lambda: here[0])
    sender.send((0, A))
    sender._thread.join(5)
    assert isinstance(sender.error, SameComputerError)
    assert typed(fake) == [(0, A)]


DISCONNECTED = bytes([0x38, 0x00, 0, 0, 0, 0, 0, 0])
ASLEEP = bytes([0x38, 0x01, 0, 0x03, 0, 0, 0, 0])


def rejection(command):
    return frame(command | 0xC0, b"\xe6")


class Target:
    """Says how the board answers while the target is gone, then brings it back."""

    def __init__(self, fake, answer):
        self.fake, self.answer, self.normal = fake, answer, fake._reply
        self.gone = False
        fake._reply = self.reply

    def reply(self, raw):
        if not self.gone:
            return self.normal(raw)
        answer = self.answer(raw[3])
        return self.normal(raw) if answer is None else answer


def silent(command):
    return b""


def rejecting(command):
    return rejection(command) if command in (0x02, 0x04) else None


def unplugged(command):
    return rejecting(command) or frame(0x81, DISCONNECTED)


def asleep(command):
    return rejecting(command) or frame(0x81, ASLEEP)


@pytest.mark.parametrize("answer", [silent, unplugged, asleep])
def test_carries_on_when_the_target_comes_back(monkeypatch, answer):
    monkeypatch.setattr(device.time, "sleep", lambda seconds: None)
    fake = FakeChip()
    target = Target(fake, answer)
    sender = LiveSender(Ch9329(fake), lambda: False)
    sender.send(MouseState(7, 9, 1, modifiers=CTRL, button_changed=True))
    wait_until_sent(sender)
    target.gone = True
    sender.send((0, A))
    wait_for(lambda: sender.away)
    sender.send((0, B))  # dropped, not saved up
    polls = len(fake.sent)
    wait_for(lambda: len(fake.sent) > polls + 2 * live.MAX_REJECTIONS * 3)
    assert sender.away and sender.error is None
    if answer is unplugged:  # only asks while there is nobody to let go for
        assert all(raw[3] == 0x01 for raw in fake.sent[polls:])
    del fake.sent[:]
    target.gone = False
    wait_for(lambda: not sender.away)
    keyboard_up, mouse_up = fake.injected[-2:]
    assert keyboard_up == frame(0x02, bytes(8))
    assert mouse_up == frame(0x04, bytes([0x02, 0, 7, 0, 9, 0, 0]))
    sender.send((0, 0x06))
    wait_until_sent(sender)
    sender.close()
    assert sender.error is None
    assert typed(fake) == [(0, 0x06)]


def test_gives_up_if_the_board_keeps_rejecting_a_target_that_is_there():
    fake = FakeChip()
    Target(fake, rejecting).gone = True
    chip = Ch9329(fake)
    sender = LiveSender(chip, lambda: False)
    sender.send(MouseState(1, 1))
    assert isinstance(outcome(sender, chip), ChipError)


def test_rejections_far_apart_do_not_add_up(monkeypatch):
    monkeypatch.setattr(device.time, "sleep", lambda seconds: None)
    fake = FakeChip()
    sender = LiveSender(Ch9329(fake), lambda: False)
    for _ in range(live.MAX_REJECTIONS + 2):
        fake.script = [rejection(0x04)]
        sender.send(MouseState(1, 1))
        wait_for(lambda: not fake.script and not sender.away and not sender.busy)
        sender.send(MouseState(2, 2))
        wait_until_sent(sender)
    sender.close()
    assert sender.error is None


@pytest.mark.parametrize("stuck", [True, False])
@pytest.mark.parametrize("trouble", ["board moved here", "garbage"])
def test_trouble_while_waiting_ends_live_mode(monkeypatch, stuck, trouble):
    """A warning about a stuck key must survive whatever happens next."""
    monkeypatch.setattr(device.time, "sleep", lambda seconds: None)
    here = [False]
    fake = FakeChip()
    target = Target(fake, silent)
    fake.script = [None] + [b""] * 4 if stuck else [b""]

    def answer(command):
        if command != 0x01:
            return b"" if stuck else None
        here[0] = trouble == "board moved here"
        return b"garbage" if trouble == "garbage" else None

    target.answer, target.gone = answer, True
    chip = Ch9329(fake)
    sender = LiveSender(chip, lambda: here[0])
    sender.send((0, A))
    error = outcome(sender, chip)
    if stuck:
        assert isinstance(error, ReleaseError)
        error = error.__cause__
    other = SameComputerError if trouble == "board moved here" else ProtocolError
    assert isinstance(error, other)
    assert bool(chip.strange_replies) == (trouble == "garbage")


def test_an_unplugged_adapter_ends_live_mode():
    fake = FakeChip()
    fake.script = [serial.SerialException("gone")] * 9
    chip = Ch9329(fake)
    sender = LiveSender(chip, lambda: False)
    sender.send((0, A))
    error = outcome(sender, chip)
    assert isinstance(error, ReleaseError)
    assert isinstance(error.__cause__, serial.SerialException)


def test_window_shows_the_wait_and_forgets_an_interrupted_drag(show, sender):
    def script(tk):
        tk.clipboard = "ab"
        tk.fire(live.TYPE_CLIPBOARD)
        tk.fire("pad <ButtonPress>", x=0, y=0, num=1)
        sender.away = True
        tk.tick()
        assert tk.status == "WAITING"
        assert tk.buttons[live.TYPE_CLIPBOARD]["text"] == live.TYPE_CLIPBOARD
        message = "Cut off: about 2 characters were not typed."
        assert tk.labels[-1].options["text"] == message
        sender.away = False
        tk.fire("pad <Motion>", x=100, y=50)
        assert tk.status == "LIVE"

    show(script)
    assert sender.strokes[-1] == MouseState(4095, 4095)


def test_what_was_waiting_when_the_board_went_silent_is_dropped(monkeypatch):
    fake = FakeChip()
    target = Target(fake, silent)

    def hold(seconds):
        sender.send((0, B))
        target.gone = True

    monkeypatch.setattr(device.time, "sleep", hold)
    sender = LiveSender(Ch9329(fake), lambda: False)
    sender.send((0, A))
    wait_for(lambda: sender.away)
    target.gone = False
    wait_for(lambda: not sender.away)
    wait_until_sent(sender)
    sender.close()
    assert typed(fake) == [(0, A)]


def test_a_key_already_held_does_not_use_up_the_windows_key(sender, keyboard):
    keyboard.key_down(VK_A, 0)
    keyboard.win_next = True
    keyboard.key_down(VK_A, 0)
    keyboard.key_down(VK_B, 0)
    assert sender.strokes == [(0, A), (WIN, B)]


GARBAGE = b"garbage!!"


@pytest.mark.parametrize(
    ("replies", "stuck"),
    [
        ([frame(0x82, b"\x00")[:3], b"", b"", b"", b""], True),  # lost power mid-reply
        ([GARBAGE, b"", b"", b"", b""], True),
        ([None, GARBAGE, GARBAGE, GARBAGE], True),
        ([None, b"", GARBAGE, b""], True),
        ([None, rejection(0x02), b"", GARBAGE], True),
        ([GARBAGE], False),
        ([None, GARBAGE], False),  # the second try works
        # Nothing is held after the press, then letting go again gets garbage.
        ([b"", None, None, None, None, GARBAGE], False),
        # The release fails, works after the wait, then the mouse gets garbage.
        ([None, b"", b"", b"", None, None, GARBAGE], False),
        ([None, b"", b"", b"", None, GARBAGE], False),
    ],
)
def test_a_strange_reply_is_not_mistaken_for_a_restart(monkeypatch, replies, stuck):
    monkeypatch.setattr(device.time, "sleep", lambda seconds: None)
    fake = FakeChip()
    fake.script = list(replies)
    chip = Ch9329(fake)
    sender = LiveSender(chip, lambda: False)
    sender.send((0, A))
    error = outcome(sender, chip)
    assert isinstance(error, ReleaseError if stuck else ProtocolError)
    assert chip.strange_replies


@pytest.mark.parametrize("lookup", ["found", "failed"])
def test_the_board_passing_through_this_computer_ends_live_mode(lookup):
    fake = FakeChip()
    chip = Ch9329(fake)
    sender = LiveSender(chip, lambda: False)
    sender.send(MouseState(1, 1, 1, button_changed=True))
    wait_until_sent(sender)
    fake.script = [b""] * 4  # the button release gets no answer
    checks = iter([False, True])  # true only for the check before sending

    def board_is_here():
        here = next(checks, False)
        if here and lookup == "failed":
            raise OSError("access denied")
        return here

    sender._board_is_here = board_is_here
    sender.send((0, A))
    assert isinstance(outcome(sender, chip), ReleaseError)


@pytest.mark.parametrize("error", [None, NoReplyError("silent"), KeyboardInterrupt()])
def test_a_stuck_button_is_reported_whatever_else_went_wrong(error):
    """Also when a later release got a strange reply, which hides the first error."""
    fake = FakeChip()
    chip = Ch9329(fake)
    chip.may_be_down.add(0x04)
    reported = live._what_to_report(chip, error)
    assert isinstance(reported, ReleaseError)
    assert reported.__cause__ is error


def test_a_stuck_key_is_reported_after_a_strange_reply_about_a_button(monkeypatch):
    monkeypatch.setattr(device.time, "sleep", lambda seconds: None)
    fake = FakeChip()
    chip = Ch9329(fake)
    sender = LiveSender(chip, lambda: False)
    sender.send(MouseState(1, 1, 1, button_changed=True))
    wait_until_sent(sender)
    # The key is never confirmed up. The button is, after a strange reply.
    fake.script = [None, b"", b"", b"", b"", None, GARBAGE]
    sender.send((0, A))
    assert isinstance(outcome(sender, chip), ReleaseError)
    assert chip.may_be_down == {0x02}
    assert chip.strange_replies


def test_rejections_before_and_after_a_restart_do_not_add_up():
    fake = FakeChip()
    target = Target(fake, rejecting)
    target.gone = True
    sender = LiveSender(Ch9329(fake), lambda: False)
    phases = iter([rejecting] * 2 + [unplugged] * 3 + [rejecting] * 2 + [None])

    def answer(command):
        if command == 0x01:  # one phase per attempt
            target.phase = next(phases, None)
        return target.phase(command) if target.phase else None

    target.phase, target.answer = rejecting, answer
    sender.send(MouseState(1, 1))
    wait_for(lambda: not sender.busy or sender.error)
    sender.close()
    assert sender.error is None


def test_a_text_cut_off_by_a_restart_is_not_resumed(monkeypatch):
    fake = FakeChip()
    target = Target(fake, silent)

    def hold(seconds):
        target.gone = text.left == 3

    monkeypatch.setattr(device.time, "sleep", hold)
    sender = LiveSender(Ch9329(fake), lambda: False)
    text = live.Text([(0, A)] * 5)
    sender.send(text)
    wait_for(lambda: sender.away)
    target.gone = False
    wait_until_sent(sender)
    sender.close()
    assert typed(fake) == [(0, A)] * 3
    assert text.left == 3


def test_rejections_between_typed_characters_do_not_add_up(monkeypatch):
    monkeypatch.setattr(device.time, "sleep", lambda seconds: None)
    fake = FakeChip()
    sender = LiveSender(Ch9329(fake), lambda: False)
    for _ in range(live.MAX_REJECTIONS + 2):
        # The info request, one accepted key and its release, then a rejection.
        fake.script = [None, None, None, rejection(0x02)]
        sender.send(live.Text([(0, A)] * 9))
        wait_until_sent(sender)
        assert sender.error is None
    sender.close()


def test_a_late_click_to_stop_does_not_type_it_all_again(show, sender, monkeypatch):
    now = [100.0]
    monkeypatch.setattr(live.time, "monotonic", lambda: now[0])

    def script(tk):
        tk.clipboard = "ab"
        tk.fire(live.TYPE_CLIPBOARD)
        sender.strokes[0].left = 0
        tk.tick()
        tk.fire(live.TYPE_CLIPBOARD)
        now[0] += live.QUIET_S - 0.1
        tk.fire(live.TYPE_CLIPBOARD)
        assert len(sender.strokes) == 1
        now[0] += 0.2
        tk.fire(live.TYPE_CLIPBOARD)
        assert len(sender.strokes) == 2
        tk.fire(live.TYPE_CLIPBOARD)  # a double click on Stop typing
        tk.fire(live.TYPE_CLIPBOARD)
        assert len(sender.strokes) == 2 and sender.strokes[1].stopped

    show(script)


def test_a_press_made_while_waiting_is_never_sent(sender, mouse):
    sender.away = True
    mouse.button_down(1)
    sender.away = False
    mouse.move(100, 50, *PAD)
    assert sender.strokes == [MouseState(4095, 4095)]


def test_a_text_sent_while_waiting_is_not_shown_as_typing(show, sender):
    def script(tk):
        tk.clipboard = "ab"
        sender.away = True
        tk.fire(live.TYPE_CLIPBOARD)
        assert tk.labels[-1].options["text"] == live.NOT_TYPED
        sender.away = False
        tk.tick()
        assert tk.status == "LIVE"

    show(script)
    assert sender.strokes == []


def test_the_note_is_true_while_the_windows_key_is_asked_for(show, sender):
    def script(tk):
        note = tk.labels[-1].options
        tk.clipboard = "ab"
        tk.fire("<KeyPress>", keycode=VK_B)
        tk.fire(live.TYPE_CLIPBOARD)
        tk.fire(live.WIN_NEXT)
        tk.fire("<KeyPress>", keycode=VK_B)  # still held from before
        assert note["text"] == live.WIN_NEXT_HELP
        tk.fire(live.TYPE_CLIPBOARD)  # stops typing
        assert note["text"] == live.WIN_NEXT_HELP
        tk.fire("<KeyPress>", keycode=VK_A)
        assert note["text"] == live.HELP

    show(script)
    assert sender.strokes[-1] == (WIN, A)


def test_win_and_the_next_key_works_with_the_buttons(show, sender):
    def script(tk):
        tk.fire(live.WIN_NEXT)
        tk.fire("Print Screen")
        assert tk.buttons[live.WIN_NEXT]["relief"] == "raised"
        assert tk.labels[-1].options["text"] == live.HELP
        tk.fire(live.WIN_NEXT)
        tk.fire(live.TYPE_CLIPBOARD)  # nothing to type, but it cancels
        tk.fire("<KeyPress>", keycode=VK_A)

    show(script)
    assert sender.strokes == [(WIN, 0x46), (0, A)]


def test_silence_between_rejections_starts_the_count_again():
    fake = FakeChip()
    target = Target(fake, None)
    target.gone = True
    few = live.MAX_REJECTIONS - 1
    phases = iter([rejecting] * (few - 1) + [silent] + [rejecting] * few + [None])
    target.phase = rejecting

    def answer(command):
        if command == 0x01:  # one phase per attempt
            target.phase = next(phases, None)
        return target.phase(command) if target.phase else None

    target.answer = answer
    sender = LiveSender(Ch9329(fake), lambda: False)
    sender.send(MouseState(1, 1))
    wait_for(lambda: not sender.busy or sender.error)
    sender.close()
    assert sender.error is None


def test_a_message_survives_pressing_shift(show):
    def script(tk):
        tk.fire("<KeyPress>", keycode=0xE7)
        tk.fire("<KeyPress>", keycode=VK_SHIFT)
        assert tk.labels[-1].options["text"] == live.UNSUPPORTED

    show(script)


@pytest.mark.parametrize("answer", [silent, unplugged])
def test_an_idle_window_notices_that_the_target_is_gone(monkeypatch, answer):
    monkeypatch.setattr(live, "IDLE_CHECK_S", 0.01)
    fake = FakeChip()
    target = Target(fake, answer)
    sender = LiveSender(Ch9329(fake), lambda: False)
    wait_for(lambda: len(fake.sent) >= 2)
    assert not sender.away and fake.injected == []  # only asks, never types
    target.gone = True
    wait_for(lambda: sender.away)
    target.gone = False
    wait_for(lambda: not sender.away)
    sender.close()
    assert sender.error is None


def test_an_idle_drag_is_kept(monkeypatch):
    monkeypatch.setattr(live, "IDLE_CHECK_S", 0.01)
    fake = FakeChip()
    sender = LiveSender(Ch9329(fake), lambda: False)
    sender.send(MouseState(1, 1, 1, button_changed=True))
    wait_for(lambda: len(fake.sent) >= 4)
    assert len(fake.injected) == 1
    sender.close()
    assert fake.injected[-1][6] == 0


def test_no_checks_while_there_is_something_to_send(monkeypatch):
    monkeypatch.setattr(device.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(live, "IDLE_CHECK_S", 60)
    fake = FakeChip()
    sender = LiveSender(Ch9329(fake), lambda: False)
    for _ in range(20):
        sender.send((0, A))
    wait_until_sent(sender)
    sender.close()
    assert fake.sent == fake.injected


def test_closing_with_the_target_gone_says_so(monkeypatch):
    monkeypatch.setattr(live, "IDLE_CHECK_S", 0.01)
    fake = FakeChip(info=DISCONNECTED)
    chip = Ch9329(fake)
    sender = LiveSender(chip, lambda: False)
    wait_for(lambda: sender.away)
    sender.close()
    assert isinstance(outcome(sender, chip), live.TargetGoneError)


def test_the_window_shows_the_other_computers_caps_lock(show, sender, monkeypatch):
    def script(tk):
        status = tk.labels[0].options
        assert status["text"] == live.LIVE[0]
        sender.caps_lock = True
        tk.tick()
        assert status["text"] == live.LIVE[0] + live.CAPS_LOCK
        tk.foreground[0] = False
        tk.tick()
        assert status["text"] == live.PAUSED[0]

    show(script)

    monkeypatch.setattr(live, "IDLE_CHECK_S", 0.01)
    fake = FakeChip(info=bytes([0x38, 0x01, 0x02, 0, 0, 0, 0, 0]))
    real_sender = LiveSender(Ch9329(fake), lambda: False)
    wait_for(lambda: real_sender.caps_lock)
    fake.info = bytes([0x38, 0x01, 0x05, 0, 0, 0, 0, 0])  # the other two locks
    wait_for(lambda: not real_sender.caps_lock)
    real_sender.close()


def test_a_board_that_will_not_give_its_status_is_waited_for(monkeypatch):
    """That says nothing about the target, so it never counts as a rejection."""
    monkeypatch.setattr(live, "IDLE_CHECK_S", 0.01)
    fake = FakeChip()
    target = Target(fake, lambda command: rejection(0x01))
    target.gone = True
    sender = LiveSender(Ch9329(fake), lambda: False)
    wait_for(lambda: len(fake.sent) > 3 * live.MAX_REJECTIONS)
    assert sender.away and sender.error is None
    target.gone = False
    wait_for(lambda: not sender.away)
    sender.close()
    assert sender.error is None


def test_good_idle_checks_do_not_excuse_rejected_keys(monkeypatch):
    monkeypatch.setattr(device.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(live, "IDLE_CHECK_S", 0.01)
    fake = FakeChip()
    normal = fake._reply
    checks = [0]

    def reply(raw):
        checks[0] += raw[3] == 0x01
        pressed = raw[3] == 0x02 and any(raw[5:-1])
        return rejection(0x02) if pressed else normal(raw)

    fake._reply = reply
    chip = Ch9329(fake)
    sender = LiveSender(chip, lambda: False)
    for _ in range(live.MAX_REJECTIONS):
        assert sender.error is None
        sender.send((0, A))
        seen = checks[0]
        wait_for(lambda: sender.error or (checks[0] > seen + 2 and not sender.away))
    assert isinstance(outcome(sender, chip), ChipError)


# Live mode on Linux, where Tk reports keys and the wheel the way X11 does.

X11_A, X11_SHIFT_L, X11_F4 = ord("a"), 0xFFE1, 0xFFC1
KEYCODE_A, KEYCODE_SHIFT = 38, 50  # which physical key, as X11 numbers them


def x11_key(tk, name, symbol=X11_A, keycode=KEYCODE_A, time=0, state=0):
    return tk.fire(name, keysym_num=symbol, keycode=keycode, time=time, state=state)


def test_x11_keys_are_named_by_what_they_type(show_x11, sender):
    def script(tk):
        assert x11_key(tk, "<KeyPress>", ord("A"), state=0x0001) == "break"
        assert x11_key(tk, "<KeyRelease>", ord("A"), state=0x0001) == "break"
        x11_key(tk, "<KeyPress>", ord("!"), keycode=10, state=0x0001)

    tk = show_x11(script)
    assert sender.strokes == [(SHIFT, A), (SHIFT, 0x1E)]
    assert tk.destroyed and tk.timers == {}


@pytest.mark.parametrize(
    ("state", "modifiers"),
    [
        (0x0008, ALT),
        (0x0005, CTRL | SHIFT),
        (0x0012, 0),  # Caps Lock and Num Lock are on
        (0x20000, 0),  # the bit Alt has on Windows
    ],
)
def test_x11_has_its_own_bit_for_alt(show_x11, sender, state, modifiers):
    show_x11(lambda tk: x11_key(tk, "<KeyPress>", state=state))
    assert sender.strokes == [(modifiers, A)]


def test_x11_has_its_own_bit_for_alt_with_the_mouse_too(show_x11, sender):
    def script(tk):
        tk.fire("pad <ButtonPress>", x=0, y=0, num=1, state=0x0008 | 0x0010)
        assert sender.strokes[-1].modifiers == ALT
        tk.fire("pad <Motion>", x=5, y=5, state=0x0008 | LEFT_DOWN)
        assert sender.strokes[-1].modifiers == ALT
        tk.fire("pad <ButtonRelease>", x=5, y=5, num=1, state=0x0008 | LEFT_DOWN)
        assert sender.strokes[-1].buttons == 0

    show_x11(script)


def test_x11_the_super_key_held_with_a_key_is_the_windows_key(show_x11, sender):
    """A desktop passes on the combos it has no use for, such as Super+R."""
    super_l, r, usage_r = 0xFFEB, ord("r"), 0x15

    def script(tk):
        x11_key(tk, "<KeyPress>", super_l, keycode=133, state=0x0010)
        x11_key(tk, "<KeyPress>", r, keycode=27, state=0x0040 | 0x0010)
        x11_key(tk, "<KeyRelease>", r, keycode=27, state=0x0040 | 0x0010)
        x11_key(tk, "<KeyRelease>", super_l, keycode=133, state=0x0040 | 0x0010)

        tk.fire("pad <ButtonPress>", x=0, y=0, num=1, state=0x0040)
        assert sender.strokes[-1].modifiers == 0  # the mouse never holds it

    show_x11(script)
    assert sender.strokes[0] == (WIN, usage_r)
    assert not any(isinstance(sent, tuple) for sent in sender.strokes[1:])


def test_x11_a_character_made_from_several_keys_is_not_sent(show_x11, sender):
    """Tk reports it with key code 0, and no key-up ever follows."""

    def script(tk):
        x11_key(tk, "<KeyPress>", ord("'"), keycode=0)
        assert tk.labels[2].options["text"] == live.UNSUPPORTED
        x11_key(tk, "<KeyPress>", ord('"'), keycode=0)
        x11_key(tk, "<KeyPress>", time=5)  # an ordinary key still works

    show_x11(script)
    assert sender.strokes == [(0, A)]


@pytest.mark.parametrize(
    ("symbol", "usage"),
    [(0xFFB7, 0x24), (0xFFAE, 0x37)],  # keypad 7, keypad point
)
def test_x11_shift_for_a_keypad_digit_is_not_passed_on(show_x11, sender, symbol, usage):
    """With Num Lock off, X11 needs Shift to give the digit at all."""

    def script(tk):
        x11_key(tk, "<KeyPress>", symbol, keycode=79, state=SHIFT_BIT)

    show_x11(script)
    assert sender.strokes == [(0, usage)]


def test_x11_a_key_let_go_that_was_never_seen_pressed_does_no_harm(show_x11, sender):
    """It was held while the focus came, and is pressed again at once."""

    def script(tk):
        x11_key(tk, "<KeyRelease>", time=100)
        x11_key(tk, "<KeyPress>", time=105)

    show_x11(script)
    assert sender.strokes == [(0, A)]


def test_x11_alt_f4_closes_the_window_and_is_not_sent(show_x11, sender):
    def script(tk):
        x11_key(tk, "<KeyPress>", X11_F4, keycode=70, state=0x0008)
        assert not tk.running

    show_x11(script)
    assert sender.strokes == []


def test_x11_a_held_key_repeats_only_while_the_board_keeps_up(show_x11, sender):
    """X11 reports each repeat as the key let go and pressed again."""

    def script(tk):
        x11_key(tk, "<KeyPress>", time=100)
        sender.typing = True
        x11_key(tk, "<KeyRelease>", time=130)
        x11_key(tk, "<KeyPress>", time=130)
        sender.typing = False
        x11_key(tk, "<KeyRelease>", time=190)
        x11_key(tk, "<KeyPress>", time=190)
        assert len(tk.timers) == 1  # no release is left waiting to be counted
        tk.tick(live.X11_RELEASE_WAIT_MS)
        sender.typing = True
        x11_key(tk, "<KeyRelease>", time=250)
        x11_key(tk, "<KeyPress>", time=250)  # still held, so still a repeat

    show_x11(script)
    assert sender.strokes == [(0, A)] * 2


def test_x11_fast_typing_is_never_dropped(show_x11, sender):
    def script(tk):
        x11_key(tk, "<KeyPress>", time=100)
        sender.typing = True
        x11_key(tk, "<KeyRelease>", time=150)
        x11_key(tk, "<KeyPress>", time=151)  # the same key again, very quickly

    show_x11(script)
    assert sender.strokes == [(0, A)] * 2


def test_x11_a_key_let_go_is_forgotten_after_a_moment(show_x11, sender):
    def script(tk):
        x11_key(tk, "<KeyPress>", time=100)
        x11_key(tk, "<KeyRelease>", time=150)
        x11_key(tk, "<KeyRelease>", time=150)  # twice does no harm
        tk.tick(live.X11_RELEASE_WAIT_MS)
        sender.typing = True
        x11_key(tk, "<KeyPress>", time=150)  # the same moment, but no repeat

    show_x11(script)
    assert sender.strokes == [(0, A)] * 2


def test_x11_a_release_still_waiting_does_not_outlive_the_window(show_x11):
    def script(tk):
        x11_key(tk, "<KeyPress>", time=100)
        x11_key(tk, "<KeyRelease>", time=150)
        assert len(tk.timers) == 2

    assert show_x11(script).timers == {}


def test_x11_an_unknown_key_is_reported(show_x11, sender):
    def script(tk):
        x11_key(tk, "<KeyPress>", 0xE9, keycode=48)  # e with an acute accent
        assert tk.labels[2].options["text"] == live.UNSUPPORTED
        x11_key(tk, "<KeyRelease>", 0xE9, keycode=48)

    show_x11(script)
    assert sender.strokes == []


def test_x11_a_key_with_no_symbol_is_passed_over_in_silence(show_x11, sender):
    """Seen on Fedora 45: a laptop sends key code 248 around each Windows key tap."""
    super_l = 0xFFEB

    def script(tk):
        before = tk.labels[2].options["text"]
        x11_key(tk, "<KeyRelease>", 0, keycode=248, state=0x0010)
        x11_key(tk, "<KeyPress>", super_l, keycode=133, state=0x0010)
        x11_key(tk, "<KeyPress>", 0, keycode=248, state=0x0050)
        x11_key(tk, "<KeyRelease>", 0, keycode=248, state=0x0050)
        x11_key(tk, "<KeyRelease>", super_l, keycode=133, state=0x0050)
        assert tk.labels[2].options["text"] == before
        x11_key(tk, "<KeyPress>", time=5)  # an ordinary key still works

    show_x11(script)
    assert sender.strokes == [(0, A)]


def test_x11_newer_tk_repeats_only_the_press(show_x11, sender):
    """From Tk 9.0.5 on, a held key looks the same as on Windows."""

    def script(tk):
        x11_key(tk, "<KeyPress>", time=100)
        sender.typing = True
        x11_key(tk, "<KeyPress>", time=130)
        x11_key(tk, "<KeyPress>", time=160)
        x11_key(tk, "<KeyRelease>", time=170)
        tk.tick(live.X11_RELEASE_WAIT_MS)
        x11_key(tk, "<KeyPress>", time=400)

    show_x11(script, version=9.0)
    assert sender.strokes == [(0, A)] * 2


def test_x11_a_key_is_followed_even_if_its_name_changes(show_x11, sender):
    """Tk before 9.0.5 calls a keypad key by another name when it is let go."""
    keypad_1, keypad_end, keycode = 0xFFB1, 0xFF9C, 87

    def script(tk):
        x11_key(tk, "<KeyPress>", keypad_1, keycode, time=100, state=0x0010)
        x11_key(tk, "<KeyRelease>", keypad_end, keycode, time=150, state=0x0010)
        tk.tick(live.X11_RELEASE_WAIT_MS)
        sender.typing = True  # a repeat would be skipped now, a new press is not
        x11_key(tk, "<KeyPress>", keypad_1, keycode, time=200, state=0x0010)

    show_x11(script)
    assert sender.strokes == [(0, 0x1E)] * 2


def wheel_and_buttons(strokes):
    """The scroll steps among everything that was sent, keys left out."""
    mouse = [action for action in strokes if not isinstance(action, tuple)]
    return [(action.wheel, action.buttons) for action in mouse if action.wheel]


def test_x11_older_tk_reports_the_wheel_as_buttons(show_x11, sender):
    def script(tk):
        for button in (4, 5):  # up, then down
            tk.fire("pad <ButtonPress>", x=0, y=0, num=button)
            tk.fire("pad <ButtonRelease>", x=0, y=0, num=button)
        tk.fire("pad <ButtonPress>", x=0, y=0, num=4, state=0x0008)

    show_x11(script, version=8.6)
    assert wheel_and_buttons(sender.strokes) == [(1, 0), (-1, 0), (1, 0)]
    assert sender.strokes[-1].modifiers == ALT
    assert not any(action.button_changed for action in sender.strokes)


def test_x11_newer_tk_uses_those_numbers_for_the_side_buttons(show_x11, sender):
    def script(tk):
        tk.fire("pad <ButtonPress>", x=0, y=0, num=4)
        tk.fire("pad <ButtonRelease>", x=0, y=0, num=4)
        tk.fire("pad <MouseWheel>", x=0, y=0, delta=-120)

    show_x11(script, version=9.0)
    assert wheel_and_buttons(sender.strokes) == [(-1, 0)]
    assert not any(action.button_changed for action in sender.strokes)


SHIFT_BIT = 0x0001


@pytest.mark.parametrize(
    ("version", "name", "details"),
    [
        (9.0, "pad <MouseWheel>", {"delta": 120}),
        (8.6, "pad <ButtonPress>", {"num": 4}),
    ],
)
def test_x11_sideways_scrolling_is_told_apart_from_shift(
    show_x11, sender, version, name, details
):
    """Tk marks sideways scrolling with the Shift bit, whatever the key does."""

    def scroll(tk, state):
        tk.fire(name, x=0, y=0, state=state, **details)
        return wheel_and_buttons(sender.strokes)

    def script(tk):
        assert scroll(tk, SHIFT_BIT) == []  # sideways
        assert scroll(tk, 0) == [(1, 0)]
        x11_key(tk, "<KeyPress>", X11_SHIFT_L, KEYCODE_SHIFT)
        assert scroll(tk, SHIFT_BIT) == [(1, 0)] * 2
        assert sender.strokes[-1].modifiers == SHIFT
        if version < 9:  # older Tk flips the bit, so sideways shows even now
            assert scroll(tk, 0) == [(1, 0)] * 2
        x11_key(tk, "<KeyRelease>", X11_SHIFT_L, KEYCODE_SHIFT, state=SHIFT_BIT)
        assert scroll(tk, SHIFT_BIT) == [(1, 0)] * 2
        assert scroll(tk, 0) == [(1, 0)] * 3

    show_x11(script, version)


def test_x11_shift_is_also_noticed_from_other_events(show_x11, sender):
    """So that one missed key event cannot stop scrolling for good."""

    def script(tk):
        tk.fire("pad <Motion>", x=0, y=0, state=SHIFT_BIT)  # Shift went down unseen
        tk.fire("pad <MouseWheel>", x=0, y=0, delta=120, state=SHIFT_BIT)
        x11_key(tk, "<KeyPress>", state=0)  # and came up unseen
        tk.fire("pad <MouseWheel>", x=0, y=0, delta=120, state=0)

    show_x11(script, version=9.0)
    assert wheel_and_buttons(sender.strokes) == [(1, 0)] * 2


def test_x11_losing_focus_forgets_that_shift_was_down(show_x11, sender):
    def script(tk):
        x11_key(tk, "<KeyPress>", X11_SHIFT_L, KEYCODE_SHIFT)
        tk.fire("<FocusOut>")
        tk.fire("pad <MouseWheel>", x=0, y=0, delta=120, state=SHIFT_BIT)

    show_x11(script, version=9.0)
    assert wheel_and_buttons(sender.strokes) == []


def test_x11_focus_is_what_tk_says(show_x11, sender):
    def script(tk):
        assert tk.status == "LIVE"
        tk.foreground[0] = False
        tk.fire("<FocusOut>")
        assert tk.status == "PAUSED"
        tk.fire("pad <Motion>", x=5, y=5)
        tk.foreground[0] = True
        tk.fire("<FocusIn>")
        assert tk.status == "LIVE"

    show_x11(script)
    assert sender.strokes == []


LEFT_DOWN, RIGHT_DOWN = 0x0100, 0x0400  # in an X11 event's state


@pytest.mark.parametrize(
    ("number", "down", "sent"),
    [(1, LEFT_DOWN, 0x01), (2, 0x0200, 0x04), (3, RIGHT_DOWN, 0x02)],
)
def test_x11_a_button_up_that_went_elsewhere_is_noticed(
    show_x11, sender, number, down, sent
):
    """Tk cannot ask X11 about the buttons, but each pointer event tells."""

    def script(tk):
        tk.fire("pad <ButtonPress>", x=0, y=0, num=number)
        tk.tick()
        tk.fire("pad <Motion>", x=5, y=5, state=down)
        tk.tick()
        assert sender.strokes[-1].buttons == sent
        held = sender.strokes[-1]
        tk.fire("pad <Motion>", x=600, y=400, state=0)  # no button-up came before it
        let_go, moved = sender.strokes[-2:]
        # Let go where it was held, and not after a drag to the new place.
        assert (let_go.x, let_go.y, let_go.buttons) == (held.x, held.y, 0)
        assert (moved.x, moved.y) != (held.x, held.y) and moved.buttons == 0

    show_x11(script)


def test_x11_a_button_event_also_tells_about_the_other_buttons(show_x11, sender):
    def script(tk):
        tk.fire("pad <ButtonPress>", x=0, y=0, num=1)
        tk.fire("pad <ButtonPress>", x=0, y=0, num=3, state=LEFT_DOWN)
        # The right button came up somewhere else: only the left one is reported.
        tk.fire("pad <ButtonRelease>", x=0, y=0, num=1, state=LEFT_DOWN)
        assert sender.strokes[-1].buttons == 0x02
        tk.tick()
        assert sender.strokes[-1].buttons == 0

    show_x11(script)


def test_x11_a_key_can_mean_something_else_after_the_focus_was_away(show_x11, sender):
    """Num Lock may have been changed meanwhile, and no key-up was seen."""
    keypad_1, keypad_end, keycode, end = 0xFFB1, 0xFF9C, 87, 0x4D

    def script(tk):
        x11_key(tk, "<KeyPress>", keypad_1, keycode, state=0x0010)
        tk.fire("<FocusOut>")
        x11_key(tk, "<KeyPress>", keypad_end, keycode)

    show_x11(script)
    assert sender.strokes == [(0, 0x1E), (0, end)]


def test_x11_the_end_of_a_sideways_step_does_not_count_as_shift(show_x11, sender):
    """Older Tk flips the Shift bit on both halves of a sideways wheel step."""

    def script(tk):
        tk.fire("pad <ButtonPress>", x=0, y=0, num=4, state=SHIFT_BIT)
        tk.fire("pad <ButtonRelease>", x=0, y=0, num=4, state=SHIFT_BIT)
        tk.fire("pad <ButtonPress>", x=0, y=0, num=4, state=0)

    show_x11(script, version=8.6)
    assert wheel_and_buttons(sender.strokes) == [(1, 0)]


def test_x11_one_button_let_go_leaves_the_other_held(show_x11, sender):
    def script(tk):
        tk.fire("pad <ButtonPress>", x=0, y=0, num=1)
        tk.fire("pad <ButtonPress>", x=0, y=0, num=3, state=LEFT_DOWN)
        tk.fire("pad <ButtonRelease>", x=0, y=0, num=3, state=LEFT_DOWN | RIGHT_DOWN)
        tk.tick()
        assert sender.strokes[-1].buttons == 0x01
        tk.fire("pad <ButtonRelease>", x=0, y=0, num=1, state=LEFT_DOWN)
        assert sender.strokes[-1].buttons == 0

    show_x11(script)


def test_x11_losing_focus_lets_go_of_a_button(show_x11, sender):
    def script(tk):
        tk.fire("pad <ButtonPress>", x=0, y=0, num=1)
        tk.foreground[0] = False
        tk.fire("<FocusOut>")
        assert sender.strokes[-1].buttons == 0

    show_x11(script)


def test_x11_shift_let_go_after_the_focus_came_back_is_noticed(show_x11, sender):
    def script(tk):
        x11_key(tk, "<KeyPress>", X11_SHIFT_L, KEYCODE_SHIFT)
        tk.fire("<FocusOut>")
        x11_key(tk, "<KeyRelease>", X11_SHIFT_L, KEYCODE_SHIFT, state=SHIFT_BIT)
        tk.fire("pad <MouseWheel>", x=0, y=0, delta=120, state=0)

    show_x11(script, version=9.0)
    assert wheel_and_buttons(sender.strokes) == [(1, 0)]


def test_x11_input_methods_are_left_alone(show_x11):
    """Turning them off makes older Tk take keypad digits for arrow keys."""
    assert show_x11(lambda tk: None).calls == []


def test_a_tk_that_is_not_x11_is_refused_on_linux(show_x11, sender, monkeypatch):
    """A Tk built for Wayland may report keys differently. Nothing is assumed."""
    monkeypatch.setattr(FakeTk, "windowing_system", "wayland")
    tk = FakeTk(lambda tk: pytest.fail("the window must not run"))
    monkeypatch.setitem(sys.modules, "tkinter", tk)
    with pytest.raises(live.NoWindowError, match="wayland"):
        live._show_window(sender, lambda: False)
    assert tk.destroyed and tk.timers == {} and tk.calls == []


@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_a_window_that_cannot_open_is_reported(monkeypatch, sender, platform):
    monkeypatch.setattr(live.sys, "platform", platform)
    monkeypatch.setattr(live.windows, "disable_input_methods", lambda: None)
    monkeypatch.setattr(FakeTk, "no_display", True)
    monkeypatch.setitem(sys.modules, "tkinter", FakeTk(None))
    with pytest.raises(live.NoWindowError, match="no display name"):
        live._show_window(sender, lambda: False)


def test_live_mode_ends_cleanly_when_no_window_can_open(monkeypatch):
    monkeypatch.setattr(live.sys, "platform", "linux")
    monkeypatch.setattr(FakeTk, "no_display", True)
    monkeypatch.setitem(sys.modules, "tkinter", FakeTk(None))
    fake = FakeChip()
    with pytest.raises(live.NoWindowError):
        live.run_live(Ch9329(fake), lambda: False)
    assert fake.injected == []
