"""Objets locaux Windows à ACL explicites, sans secret ni signal de terminaison."""
import ctypes
from ctypes import wintypes
from contextlib import contextmanager
import os
import sys


class ErreurWindows(RuntimeError):
    pass


if sys.platform == 'win32':
    K = ctypes.WinDLL('kernel32', use_last_error=True)
    A = ctypes.WinDLL('advapi32', use_last_error=True)
    class Attributs(ctypes.Structure):
        _fields_ = [('length',wintypes.DWORD),('descriptor',ctypes.c_void_p),('inherit',wintypes.BOOL)]
    def signature(lib, name, arguments, result):
        fn = getattr(lib,name)
        fn.argtypes = arguments
        fn.restype = result
    signature(K,'GetCurrentProcess',[],wintypes.HANDLE)
    signature(K,'CloseHandle',[wintypes.HANDLE],wintypes.BOOL)
    signature(K,'LocalFree',[ctypes.c_void_p],ctypes.c_void_p)
    signature(K,'OpenProcess',[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD],wintypes.HANDLE)
    signature(K,'GetProcessTimes',[wintypes.HANDLE]+[ctypes.POINTER(wintypes.FILETIME)]*4,wintypes.BOOL)
    signature(K,'GetExitCodeProcess',[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)],wintypes.BOOL)
    signature(K,'CreateMutexW',[ctypes.POINTER(Attributs),wintypes.BOOL,wintypes.LPCWSTR],wintypes.HANDLE)
    signature(K,'ReleaseMutex',[wintypes.HANDLE],wintypes.BOOL)
    signature(K,'CreateEventW',[ctypes.POINTER(Attributs),wintypes.BOOL,wintypes.BOOL,wintypes.LPCWSTR],wintypes.HANDLE)
    signature(K,'OpenEventW',[wintypes.DWORD,wintypes.BOOL,wintypes.LPCWSTR],wintypes.HANDLE)
    signature(K,'SetEvent',[wintypes.HANDLE],wintypes.BOOL)
    signature(K,'WaitForSingleObject',[wintypes.HANDLE,wintypes.DWORD],wintypes.DWORD)
    signature(A,'OpenProcessToken',[wintypes.HANDLE,wintypes.DWORD,ctypes.POINTER(wintypes.HANDLE)],wintypes.BOOL)
    signature(A,'GetTokenInformation',[wintypes.HANDLE,ctypes.c_uint,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD)],wintypes.BOOL)
    signature(A,'ConvertSidToStringSidW',[ctypes.c_void_p,ctypes.POINTER(wintypes.LPWSTR)],wintypes.BOOL)
    signature(A,'ConvertStringSecurityDescriptorToSecurityDescriptorW',[wintypes.LPCWSTR,wintypes.DWORD,ctypes.POINTER(ctypes.c_void_p),ctypes.c_void_p],wintypes.BOOL)
    signature(A,'SetFileSecurityW',[wintypes.LPCWSTR,wintypes.DWORD,ctypes.c_void_p],wintypes.BOOL)


def sid_courant():
    if sys.platform != 'win32':
        raise ErreurWindows('WINDOWS_REQUIS')
    token = wintypes.HANDLE()
    if not A.OpenProcessToken(K.GetCurrentProcess(),8,ctypes.byref(token)):
        raise ErreurWindows('SID_INACCESSIBLE')
    value = wintypes.LPWSTR()
    try:
        length = wintypes.DWORD()
        A.GetTokenInformation(token,1,None,0,ctypes.byref(length))
        buffer = ctypes.create_string_buffer(length.value)
        if not A.GetTokenInformation(token,1,buffer,length.value,ctypes.byref(length)):
            raise ErreurWindows('SID_INACCESSIBLE')
        sid = ctypes.cast(buffer,ctypes.POINTER(ctypes.c_void_p))[0]
        if not A.ConvertSidToStringSidW(sid,ctypes.byref(value)):
            raise ErreurWindows('SID_INACCESSIBLE')
        return value.value
    finally:
        if value:
            K.LocalFree(ctypes.cast(value,ctypes.c_void_p))
        K.CloseHandle(token)


@contextmanager
def securite_locale(dossier=False):
    sid = sid_courant()
    flags = 'OICI' if dossier else ''
    rights = 'FA' if dossier else 'GA'
    descriptor = ctypes.c_void_p()
    sddl = f'D:P(A;{flags};{rights};;;SY)(A;{flags};{rights};;;{sid})'
    if not A.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl,1,ctypes.byref(descriptor),None):
        raise ErreurWindows('ACL_INDISPONIBLE')
    try:
        yield Attributs(ctypes.sizeof(Attributs),descriptor,False)
    finally:
        K.LocalFree(descriptor)


def proteger_dossier(chemin):
    with securite_locale(dossier=True) as security:
        if not A.SetFileSecurityW(str(chemin),0x80000004,security.descriptor):
            raise ErreurWindows('ACL_DOSSIER_REFUSEE')


def creation_processus(pid):
    handle = K.OpenProcess(0x1000,False,pid)
    if not handle:
        return None
    try:
        exit_code = wintypes.DWORD()
        if not K.GetExitCodeProcess(handle,ctypes.byref(exit_code)) or exit_code.value != 259:
            return None
        times = [wintypes.FILETIME() for _ in range(4)]
        if not K.GetProcessTimes(handle,*[ctypes.byref(t) for t in times]):
            return None
        return (times[0].dwHighDateTime<<32)|times[0].dwLowDateTime
    finally:
        K.CloseHandle(handle)


class MutexLocal:
    def __init__(self, name):
        self.handle = None
        self.name = name

    def __enter__(self):
        with securite_locale() as security:
            ctypes.set_last_error(0)
            handle = K.CreateMutexW(ctypes.byref(security),True,self.name)
            existing = ctypes.get_last_error()==183
        if not handle:
            raise ErreurWindows('VERROU_INACCESSIBLE')
        if existing:
            K.CloseHandle(handle)
            raise ErreurWindows('INSTANCE_EXISTANTE')
        self.handle = handle
        return self

    def __exit__(self,*args):
        if self.handle:
            K.ReleaseMutex(self.handle)
            K.CloseHandle(self.handle)
            self.handle = None


class EvenementLocal:
    def __init__(self, name, creer=False):
        self.handle = None
        if creer:
            with securite_locale() as security:
                ctypes.set_last_error(0)
                handle = K.CreateEventW(ctypes.byref(security),True,False,name)
                existing = ctypes.get_last_error()==183
            if existing:
                if handle:
                    K.CloseHandle(handle)
                raise ErreurWindows('EVENEMENT_EXISTANT')
        else:
            handle = K.OpenEventW(0x100002,False,name)
        if not handle:
            raise ErreurWindows('CANAL_CONTROLE_INACCESSIBLE')
        self.handle = handle

    def demander(self):
        if not K.SetEvent(self.handle):
            raise ErreurWindows('ARRET_NON_TRANSMIS')

    def attendre(self, milliseconds):
        code = K.WaitForSingleObject(self.handle,milliseconds)
        if code not in (0,258):
            raise ErreurWindows('CANAL_CONTROLE_INACCESSIBLE')
        return code==0

    def close(self):
        if self.handle:
            K.CloseHandle(self.handle)
            self.handle = None

    def __enter__(self):
        return self

    def __exit__(self,*args):
        self.close()
