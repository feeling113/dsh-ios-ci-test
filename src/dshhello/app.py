"""
DSH Hello - Briefcase/Toga iOS CI smoke test.

- UI: Toga 0.6 native widgets (Pack uses margin / gap; `padding` no longer exists).
- Also calls one iOS SDK API (UIDevice) through Rubicon-ObjC, to prove Python
  can reach the native SDK.
"""

import toga
from toga.style import Pack
from toga.style.pack import COLUMN


def native_info() -> str:
    """Read UIDevice info from the iOS SDK; on non-iOS hosts return a note."""
    try:
        from rubicon.objc import ObjCClass

        UIDevice = ObjCClass("UIDevice")
        device = UIDevice.currentDevice
        return f"{device.systemName} {device.systemVersion}"
    except Exception as exc:  # Windows/macOS dev host
        return f"native SDK not available here ({exc})"


class DSHHello(toga.App):
    def startup(self):
        self.taps = 0
        info = toga.Label(f"Native SDK: {native_info()}", style=Pack(margin=8))
        self.status = toga.Label("Ready - tap the button.", style=Pack(margin=8))
        button = toga.Button("Tap me (Python)", on_press=self.on_press, style=Pack(margin=8))

        main_box = toga.Box(style=Pack(direction=COLUMN, margin=24, gap=8))
        main_box.add(info)
        main_box.add(self.status)
        main_box.add(button)

        self.main_window = toga.MainWindow(title=self.formal_name)
        self.main_window.content = main_box
        self.main_window.show()

    def on_press(self, widget):
        self.taps += 1
        self.status.text = f"Hello from Python on iOS! Taps: {self.taps}"


def main():
    return DSHHello()
