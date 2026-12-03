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

    def click(self, x, y=None):
        """
        Tap at coordinates (guest pixels). A single (x, y) tuple may also
        be passed.
        """
        if y is None:
            x, y = x
        if not self.adb.tap(int(x), int(y)):
            raise RuntimeError("ADB tap failed")
