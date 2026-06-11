"""Device enumeration and selection helpers for realtime audio."""
import sounddevice as sd


def list_input_devices():
    """Return list of input device names."""
    devices = []
    try:
        for d in sd.query_devices():
            if d["max_input_channels"] > 0:
                devices.append(d["name"])
    except Exception:
        pass
    return devices if devices else ["默认输入设备"]


def list_output_devices():
    """Return list of output device names."""
    devices = []
    try:
        for d in sd.query_devices():
            if d["max_output_channels"] > 0:
                devices.append(d["name"])
    except Exception:
        pass
    return devices if devices else ["默认输出设备"]


def find_input_device(name):
    """Find input device index by name (partial match). Returns None if not found."""
    try:
        for i, d in enumerate(sd.query_devices()):
            if name in d["name"] and d["max_input_channels"] > 0:
                return i
    except Exception:
        pass
    return None


def find_output_device(name):
    """Find output device index by name (partial match). Returns None if not found."""
    try:
        for i, d in enumerate(sd.query_devices()):
            if name in d["name"] and d["max_output_channels"] > 0:
                return i
    except Exception:
        pass
    return None


def get_default_input():
    """Return default input device index or None."""
    try:
        return sd.default.device[0]
    except Exception:
        return None


def get_default_output():
    """Return default output device index or None."""
    try:
        return sd.default.device[1]
    except Exception:
        return None
