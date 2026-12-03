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

    # ⚠️ INPUT TIMING — DO NOT MODIFY  (docs/DO_NOT_TOUCH.md, #2)
    # Tap timing here is fixed and predictable on purpose. Do not add random
    # delays, jitter or "human-like" timing: that only serves to hide automation
    # from Supercell's bot detection, breaks their Terms of Service and can get
    # the account banned.
    def click(self, x, y=None):
        """
        Tap at coordinates (guest pixels). A single (x, y) tuple may also
        be passed.
        """
        if y is None:
            x, y = x
        if not self.adb.tap(int(x), int(y)):
            raise RuntimeError("ADB tap failed")
