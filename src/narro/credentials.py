"""Keys in the Credential Manager of Windows, as the keychain holds them on a Mac."""
import ctypes
from ctypes import wintypes

GENERIC = 1
ON_THIS_COMPUTER = 2


class Credential(ctypes.Structure):
    _fields_ = [
        ("flags", wintypes.DWORD),
        ("type", wintypes.DWORD),
        ("target", wintypes.LPWSTR),
        ("comment", wintypes.LPWSTR),
        ("written", wintypes.FILETIME),
        ("size", wintypes.DWORD),
        ("secret", ctypes.POINTER(ctypes.c_char)),
        ("persist", wintypes.DWORD),
        ("attribute_count", wintypes.DWORD),
        ("attributes", ctypes.c_void_p),
        ("alias", wintypes.LPWSTR),
        ("user", wintypes.LPWSTR),
    ]


store = ctypes.WinDLL("advapi32", use_last_error=True)
store.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(Credential))]
store.CredWriteW.argtypes = [ctypes.POINTER(Credential), wintypes.DWORD]
store.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
store.CredFree.argtypes = [ctypes.c_void_p]


def read(service: str) -> str:
    found = ctypes.POINTER(Credential)()
    if not store.CredReadW(service, GENERIC, 0, ctypes.byref(found)):
        return ""
    secret = ctypes.string_at(found.contents.secret, found.contents.size).decode()
    store.CredFree(found)
    return secret


def keep(service: str, user: str, secret: str) -> None:
    letters = secret.encode()
    credential = Credential(type=GENERIC, target=service, user=user, size=len(letters), secret=ctypes.create_string_buffer(letters, len(letters)), persist=ON_THIS_COMPUTER)
    store.CredWriteW(ctypes.byref(credential), 0)


def forget(service: str) -> None:
    store.CredDeleteW(service, GENERIC, 0)
