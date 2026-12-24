"""The desktop, wrapped: everything that touches PyAutoGUI lives here.

`server.py` is the MCP surface — tool names, schemas, descriptions. This file is
the thing those tools *do*. Keeping them apart has two payoffs:

  * the safety rules (bounds checks, rate limit, PyAutoGUI failsafe) are in one
    place and cannot be bypassed by adding a tool;
  * `--dry-run` swaps nothing out — the same class simply logs the action
    instead of performing it, so you can watch what an agent WOULD do to your
    desktop before letting it do it.

Every method either succeeds or RAISES. There is no `{"success": false}` here;
MCP already has a shape for that (`isError: true` on the tool result), and the
server converts an exception into it. The model reads the message and recovers.
"""

from __future__ import annotations

import io
import logging
import platform
import time
from typing import Any

import pyautogui
from PIL import Image

logger = logging.getLogger("computer-use.desktop")

MouseButton = str  # "left" | "right" | "middle" — validated in _button()


class Desktop:
    """PyAutoGUI with guard rails."""

    def __init__(self, config: dict[str, Any] | None = None, *, dry_run: bool = False) -> None:
        self.config = config or {}
        self.dry_run = dry_run

        # PyAutoGUI's own emergency brake: slam the mouse into a screen corner
        # and the next call raises FailSafeException. Leave it on.
        pyautogui.FAILSAFE = bool(self.config.get("failsafe", True))
        # A short pause after every action lets the UI catch up. Real desktops
        # are slower than the model thinks.
        pyautogui.PAUSE = float(self.config.get("pause", 0.1))
        pyautogui.DISABLE_SCREENSHOT_CACHE = True

        rate = self.config.get("rate_limit", {})
        self._max_actions = int(rate.get("max_actions_per_window", 100))
        self._window_seconds = float(rate.get("window_seconds", 60))
        self._window_started = time.monotonic()
        self._actions_in_window = 0

        self.held_keys: set[str] = set()

    # ------------------------------------------------------------ guards
    def _rate_limit(self) -> None:
        now = time.monotonic()
        if now - self._window_started > self._window_seconds:
            self._window_started = now
            self._actions_in_window = 0
        self._actions_in_window += 1
        if self._actions_in_window > self._max_actions:
            raise RuntimeError(
                f"rate limit exceeded: more than {self._max_actions} actions in "
                f"{self._window_seconds:.0f}s; wait and retry"
            )

    def _check_xy(self, x: int, y: int) -> tuple[int, int]:
        w, h = self.screen_size()
        if not 0 <= x <= w or not 0 <= y <= h:
            # Legible on purpose — the model reads this and picks a better point.
            raise ValueError(f"({x}, {y}) is off-screen; the screen is {w}x{h}")
        return int(x), int(y)

    @staticmethod
    def _button(button: str) -> str:
        if button not in ("left", "right", "middle"):
            raise ValueError("button must be 'left', 'right' or 'middle'")
        return button

    def _act(self, what: str) -> bool:
        """Common prologue for every mutating action. Returns True if the
        action should really be performed (i.e. not a dry run)."""
        self._rate_limit()
        if self.dry_run:
            logger.info("[dry-run] %s", what)
            return False
        logger.info("%s", what)
        return True

    # ------------------------------------------------------------ read-only
    def screen_size(self) -> tuple[int, int]:
        w, h = pyautogui.size()
        return int(w), int(h)

    def mouse_position(self) -> tuple[int, int]:
        x, y = pyautogui.position()
        return int(x), int(y)

    def screenshot(self, region: list[int] | None = None, *, scale_to_screen: bool = True) -> bytes:
        """PNG bytes of the whole screen or of [x, y, width, height].

        On HiDPI displays (Retina Macs, Windows at 150 %) the captured bitmap is
        LARGER than the coordinate space the mouse tools use — a 2056x1329 Mac
        screen captures as 4112x2658. A model that reads a pixel position off
        the image would then click somewhere else. With `scale_to_screen` the
        image is resized so that image pixels ARE mouse coordinates.
        """
        # Read-only, so it runs even in --dry-run: seeing is not touching.
        self._rate_limit()
        screen_w, screen_h = self.screen_size()
        if region is not None:
            if len(region) != 4:
                raise ValueError("region must be [x, y, width, height]")
            x, y, w, h = (int(v) for v in region)
            self._check_xy(x, y)
            self._check_xy(x + w, y + h)
            img = pyautogui.screenshot(region=(x, y, w, h))
            target = (w, h)
        else:
            img = pyautogui.screenshot()
            target = (screen_w, screen_h)
        if scale_to_screen and img.size != target:
            logger.info("screenshot %sx%s -> scaled to %sx%s", img.width, img.height, *target)
            img = img.resize(target, Image.Resampling.LANCZOS)
        else:
            logger.info("screenshot %sx%s", img.width, img.height)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    def locate_image(self, template_path: str, confidence: float) -> dict[str, int] | None:
        """Template-match an image file (a path ON THIS MACHINE) on screen."""
        self._rate_limit()
        try:
            box = pyautogui.locateOnScreen(template_path, confidence=confidence)
        except NotImplementedError:
            # `confidence=` needs opencv-python; fall back to exact matching.
            box = pyautogui.locateOnScreen(template_path)
        except pyautogui.ImageNotFoundException:
            return None
        if box is None:
            return None
        return {
            "left": int(box.left),
            "top": int(box.top),
            "width": int(box.width),
            "height": int(box.height),
        }

    # ------------------------------------------------------------ keyboard
    def hotkey(self, keys: list[str]) -> None:
        if not keys:
            raise ValueError("keys must not be empty")
        if self._act(f"hotkey {'+'.join(keys)}"):
            pyautogui.hotkey(*keys)

    def type_text(self, text: str, interval: float = 0.0) -> None:
        if not text:
            raise ValueError("text must not be empty")
        if self._act(f"type {len(text)} chars: {text[:40]!r}{'…' if len(text) > 40 else ''}"):
            # NOTE: pyautogui.write() only types characters that have a key on
            # a US keyboard. Non-ASCII text is silently skipped — paste it via
            # the clipboard instead if you need it.
            pyautogui.write(text, interval=interval)

    def press(self, key: str, presses: int = 1) -> None:
        if presses < 1:
            raise ValueError("presses must be >= 1")
        if self._act(f"press {key} x{presses}"):
            pyautogui.press(key, presses=presses)

    def key_down(self, key: str) -> None:
        if self._act(f"keyDown {key}"):
            pyautogui.keyDown(key)
        self.held_keys.add(key)

    def key_up(self, key: str) -> None:
        if self._act(f"keyUp {key}"):
            pyautogui.keyUp(key)
        self.held_keys.discard(key)

    # ------------------------------------------------------------ mouse
    def click(self, x: int, y: int, clicks: int = 1, button: str = "left") -> None:
        x, y = self._check_xy(x, y)
        button = self._button(button)
        if clicks < 1:
            raise ValueError("clicks must be >= 1")
        if self._act(f"click {button} x{clicks} at ({x}, {y})"):
            pyautogui.click(x, y, clicks=clicks, button=button)

    def double_click(self, x: int, y: int) -> None:
        x, y = self._check_xy(x, y)
        if self._act(f"double-click at ({x}, {y})"):
            pyautogui.doubleClick(x, y)

    def right_click(self, x: int, y: int) -> None:
        x, y = self._check_xy(x, y)
        if self._act(f"right-click at ({x}, {y})"):
            pyautogui.rightClick(x, y)

    def move(self, x: int, y: int, duration: float = 0.0) -> None:
        x, y = self._check_xy(x, y)
        if self._act(f"move to ({x}, {y}) over {duration}s"):
            pyautogui.moveTo(x, y, duration=duration)

    def scroll(self, x: int, y: int, clicks: int) -> None:
        x, y = self._check_xy(x, y)
        if self._act(f"scroll {clicks:+d} at ({x}, {y})"):
            pyautogui.scroll(clicks, x=x, y=y)

    def drag(self, from_x: int, from_y: int, to_x: int, to_y: int, duration: float = 0.0) -> None:
        from_x, from_y = self._check_xy(from_x, from_y)
        to_x, to_y = self._check_xy(to_x, to_y)
        if self._act(f"drag ({from_x}, {from_y}) -> ({to_x}, {to_y}) over {duration}s"):
            pyautogui.moveTo(from_x, from_y)
            pyautogui.dragTo(to_x, to_y, duration=duration, button="left")

    # ------------------------------------------------------------ info
    def info(self) -> dict[str, Any]:
        w, h = self.screen_size()
        return {
            "platform": platform.system(),
            "platform_release": platform.release(),
            "screen": {"width": w, "height": h},
            "dry_run": self.dry_run,
            "failsafe": pyautogui.FAILSAFE,
            "pause_seconds": pyautogui.PAUSE,
            "rate_limit": {
                "max_actions_per_window": self._max_actions,
                "window_seconds": self._window_seconds,
            },
            "held_keys": sorted(self.held_keys),
        }


def platform_hints() -> str:
    """Desktop-specific advice the model needs and the agent code should not
    hard-code. It is served in the server's `instructions` (see server.py) so
    the SAME agent works against a Windows VM, a Mac, or a Linux box — the
    server tells it which keyboard it is holding."""
    system = platform.system()
    if system == "Windows":
        return (
            "This is a Windows desktop. Prefer keyboard shortcuts: Win+R then type an app "
            "name and press Enter to launch it (notepad, calc, mspaint, explorer, ...); "
            "Alt+Tab to switch windows; Ctrl+S save; Alt+F4 close; Win+E File Explorer; "
            "Win+D show desktop. Key names for tools: 'win', 'ctrl', 'alt', 'shift', "
            "'enter', 'esc', 'tab', 'backspace', 'delete', 'up'/'down'/'left'/'right', "
            "'f1'..'f12', letters and digits."
        )
    if system == "Darwin":
        return (
            "This is a macOS desktop. Prefer keyboard shortcuts: Cmd+Space opens Spotlight — "
            "type an app name and press Enter to launch it; Cmd+Tab switches apps; Cmd+S save; "
            "Cmd+W close window; Cmd+Q quit. Key names for tools: 'command', 'ctrl', "
            "'option', 'shift', 'enter', 'esc', 'tab', 'backspace', 'up'/'down'/'left'/'right', "
            "letters and digits."
        )
    return (
        "This is a Linux desktop. Launching apps depends on the desktop environment "
        "(often Super or Alt+F2 opens a launcher). Alt+Tab switches windows; Ctrl+S save; "
        "Alt+F4 close. Key names for tools: 'win' (Super), 'ctrl', 'alt', 'shift', 'enter', "
        "'esc', 'tab', 'backspace', 'up'/'down'/'left'/'right', letters and digits."
    )
