"""Windows volume ejection. Refuse to force a busy volume."""
import ctypes
import os
import re
from ctypes import wintypes
from detect import detect
from pathlib import Path

def eject(device):
    if os.name!="nt":
        raise OSError("Windows required")
    drive=str(device).rstrip("\\/")
    if not re.fullmatch(r"[A-Za-z]:",drive):
        raise ValueError("Expected a drive letter")
    if Path(drive+"\\").resolve() not in [Path(p).resolve() for p in detect()]:
        raise ValueError("No recognized iPod at this drive")
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    k.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    k.CreateFileW.restype=wintypes.HANDLE
    k.DeviceIoControl.argtypes=[wintypes.HANDLE,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD),ctypes.c_void_p]
    k.DeviceIoControl.restype=wintypes.BOOL
    k.CloseHandle.argtypes=[wintypes.HANDLE]
    k.CloseHandle.restype=wintypes.BOOL
    h=k.CreateFileW("\\\\.\\"+drive,0xC0000000,3,None,3,0,None)
    if h==ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    def control(code):
        returned=wintypes.DWORD()
        if not k.DeviceIoControl(h,code,None,0,None,0,ctypes.byref(returned),None):
            raise ctypes.WinError(ctypes.get_last_error())
    try:
        control(0x00090018) # FSCTL_LOCK_VOLUME
        control(0x00090020) # FSCTL_DISMOUNT_VOLUME
        control(0x002D4808) # IOCTL_STORAGE_EJECT_MEDIA
    finally:
        k.CloseHandle(h)
    return "Volume eject accepted by Windows. Follow Windows safe-removal notification before unplugging."
