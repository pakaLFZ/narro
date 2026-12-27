"""What Windows does in another way than macOS and Linux: locks, processes, files in use and names of files."""
import os
import re
import shlex
import signal
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

WINDOWS = os.name == "nt"
PROGRAM = ".exe" if WINDOWS else ""
BUSY_SECONDS = 2

if WINDOWS:
    import _winapi
    import ctypes
    import msvcrt
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    SYNCHRONIZE = 0x00100000
    ACCESS_DENIED = 5
    STILL_RUNNING = 0x102
    GENERIC_READ = 0x80000000
    SHARE_ALL = 0x7
    OPEN_EXISTING = 3
    NO_HANDLE = wintypes.HANDLE(-1).value
    NOT_IN_NAMES = r'[<>"|?*\\/:\x00-\x1f]+'
    GENTLY = {
        "creationflags": subprocess.BELOW_NORMAL_PRIORITY_CLASS,
    }
    APART = {
        "creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
    }
else:
    import fcntl

    NOT_IN_NAMES = r"[/:\x00-\x1f]+"
    GENTLY = {}
    APART = {
        "start_new_session": True,
    }


def nice(steps: int = 10) -> list:
    """What goes in front of a command that gives way to others. Windows has GENTLY for it."""
    return [] if WINDOWS else ["nice", "-n", str(steps)]


@contextmanager
def locked(path: Path):
    """Only one holds the lock of that file at a time, in this process or another."""
    with open(path, "a") as file:
        if not WINDOWS:
            fcntl.flock(file, fcntl.LOCK_EX)
            yield
            return
        while True:
            file.seek(0)
            try:
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                time.sleep(0.01)
        try:
            yield
        finally:
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)


def alive(process: int) -> bool:
    if WINDOWS:
        handle = kernel.OpenProcess(SYNCHRONIZE, False, process)
        if not handle:
            return ctypes.get_last_error() == ACCESS_DENIED
        running = kernel.WaitForSingleObject(handle, 0) == STILL_RUNNING
        kernel.CloseHandle(handle)
        return running
    try:
        os.kill(process, 0)
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def stop(process: int) -> None:
    """On Windows a process does not take along what it started, so all of it is ended."""
    if WINDOWS:
        subprocess.run(["taskkill", "/PID", str(process), "/T", "/F"], capture_output=True)
    else:
        os.kill(process, signal.SIGTERM)


def replace(part: Path, path: Path) -> None:
    """Puts a file or folder in its place. Windows refuses while somebody still reads one of them, which takes a moment."""
    until = time.monotonic() + BUSY_SECONDS
    while True:
        try:
            part.replace(path)
            return
        except PermissionError:
            if not WINDOWS or time.monotonic() > until:
                raise
            time.sleep(0.02)


def open_to_send(path: Path):
    """A file to read from that can be renamed and thrown away meanwhile, as everywhere but on Windows."""
    if not WINDOWS:
        return open(path, "rb")
    handle = kernel.CreateFileW(str(path), GENERIC_READ, SHARE_ALL, None, OPEN_EXISTING, 0, None)
    if handle == NO_HANDLE:
        raise ctypes.WinError(ctypes.get_last_error())
    return os.fdopen(msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY), "rb")


def allowed_name(name: str) -> str:
    """Windows takes no dot or space at the end of a name, and keeps some names for its devices."""
    if not WINDOWS:
        return name
    name = name.rstrip(". ")
    return f"_{name}" if re.match(r"(con|prn|aux|nul|com\d|lpt\d)(\.|$)", name, re.I) else name


def put_link(place: Path, folder: Path) -> None:
    """A folder that is another one, made without the rights a symbolic link asks for on Windows."""
    if os.path.lexists(place):
        os.rmdir(place)
    _winapi.CreateJunction(str(folder), str(place))


def quoted(word: str) -> str:
    """A word as a command line takes it. Double quotes mean the same to cmd, PowerShell and Git Bash."""
    if not WINDOWS:
        return shlex.quote(word)
    return word if re.fullmatch(r"[\w@%+=:,./-]+", word) else f'"{word}"'


def in_utf8() -> None:
    """Python on Windows reads and writes in the country's letters unless it was started in UTF-8, so the command starts itself again."""
    if WINDOWS and not sys.flags.utf8_mode:
        os.environ["PYTHONUTF8"] = "1"
        sys.exit(subprocess.run([sys.executable, "-m", "narro.cli", *sys.argv[1:]]).returncode)
