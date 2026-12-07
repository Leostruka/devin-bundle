"""Process-liveness helpers for owned computer-use daemons."""
import os


def pid_alive(pid):
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(
            0x1000 | 0x00100000, False, pid)
        if not h:
            return False
        try:
            rc = ctypes.windll.kernel32.WaitForSingleObject(h, 0)
        finally:
            ctypes.windll.kernel32.CloseHandle(h)
        return rc == 0x102
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False
