class AutomationController:
    """
    Wrapper for tapping, injected straight into the Android guest via ADB
    (guest-pixel coordinates, works with the window backgrounded). There is
    no desktop fallback.
    """

    def __init__(self, adb):
        """Initialize automation controller."""
        if adb is None:
            raise ValueError("AutomationController requires a connected EmulatorAdb (ADB-only mode)")
        self.adb = adb

    # ┌── ⚠️ DO NOT MODIFY — docs/DO_NOT_TOUCH.md #2: the tap wrapper the bot calls
    # │ WHEN = TIMING. Fixed on purpose: taps run back to back and every wait is
    # │ a fixed number. NEVER add random delays, jitter or "human-like" pauses
    # │ here, or around any call to this code. That only hides automation from
    # │ Supercell's bot detection, breaks the Terms of Service and can get the
    # │ account banned. Not supported by this project.
    # └──
    def click(self, x, y=None):
        """
        Tap at coordinates (guest pixels). A single (x, y) tuple may also
        be passed.
        """
        if y is None:
            x, y = x
        if not self.adb.tap(int(x), int(y)):
            raise RuntimeError("ADB tap failed")
