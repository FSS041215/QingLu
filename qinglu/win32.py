"""Win32 API 的 ctypes 封装（仅声明本项目用到的最小集合）。"""
from __future__ import annotations

import ctypes
import uuid
from ctypes import wintypes as wt

LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t
UINT = ctypes.c_uint
DWORD = ctypes.c_uint32
BOOL = ctypes.c_int
COLORREF = DWORD
HRESULT = ctypes.c_long

LRESULT_P = ctypes.POINTER(LRESULT)

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
msimg32 = ctypes.WinDLL("msimg32", use_last_error=True)
ole32 = ctypes.WinDLL("ole32", use_last_error=True)

WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, UINT, WPARAM, LPARAM)

# ---------------- 常量 ----------------
WM_CREATE = 0x0001
WM_DESTROY = 0x0002
WM_NCDESTROY = 0x0082
WM_SIZE = 0x0005
WM_SETFOCUS = 0x0007
WM_KILLFOCUS = 0x0008
WM_PAINT = 0x000F
WM_CLOSE = 0x0010
WM_ERASEBKGND = 0x0014
WM_SETCURSOR = 0x0020
WM_NCHITTEST = 0x0084
WM_SETICON = 0x0080
WM_NCLBUTTONDBLCLK = 0x00A3
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_CHAR = 0x0102
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_SYSCHAR = 0x0106
WM_COMMAND = 0x0111
WM_TIMER = 0x0113
WM_MOUSEMOVE = 0x0200
WM_MOUSEWHEEL = 0x020A
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_CAPTURECHANGED = 0x0215
WM_MOUSELEAVE = 0x02A3
WM_HOTKEY = 0x0312
WM_CTLCOLOREDIT = 0x0133
WM_CTLCOLORSTATIC = 0x0138
WM_APP = 0x8000

WA_INACTIVE = 0
HTNOWHERE = 0
HTCLIENT = 1
HTCAPTION = 2

SW_HIDE = 0
SW_SHOWNORMAL = 1
SW_SHOW = 5
SW_SHOWNOACTIVATE = 4
SW_RESTORE = 9

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040
SWP_NOOWNERZORDER = 0x0200

HWND_TOP = ctypes.c_void_p(0)
HWND_TOPMOST = ctypes.c_void_p(-1)
HWND_NOTOPMOST = ctypes.c_void_p(-2)

WS_OVERLAPPED = 0x00000000
WS_POPUP = 0x80000000
WS_CHILD = 0x40000000
WS_VISIBLE = 0x10000000
WS_TABSTOP = 0x00010000
WS_EX_APPWINDOW = 0x00040000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008

ES_LEFT = 0x0000
ES_CENTER = 0x0001
ES_AUTOHSCROLL = 0x0080
ES_NUMBER = 0x2000
ES_READONLY = 0x0800

CS_VREDRAW = 0x0001
CS_HREDRAW = 0x0002
CS_DROPSHADOW = 0x00020000

GWLP_WNDPROC = -4
GWL_STYLE = -16
GWL_EXSTYLE = -20

SM_CXSCREEN = 0
SM_CYSCREEN = 1
SM_CXSMICON = 49
SM_CYSMICON = 50
SM_CXICON = 11
SM_CYICON = 12

SPI_GETWORKAREA = 0x0030
MONITOR_DEFAULTTOPRIMARY = 1
MONITOR_DEFAULTTONEAREST = 2

TRANSPARENT = 1
PS_SOLID = 0
DIB_RGB_COLORS = 0
SRCCOPY = 0x00CC0020
BI_RGB = 0
HALFTONE = 4
AC_SRC_OVER = 0

DT_TOP = 0x00000000
DT_LEFT = 0x00000000
DT_CENTER = 0x00000001
DT_RIGHT = 0x00000002
DT_VCENTER = 0x00000004
DT_WORDBREAK = 0x00000010
DT_EDITCONTROL = 0x00002000
DT_SINGLELINE = 0x00000020
DT_CALCRECT = 0x00000400
DT_NOPREFIX = 0x00000800
DT_END_ELLIPSIS = 0x00008000
DT_PATH_ELLIPSIS = 0x00040000

CLEARTYPE_QUALITY = 5
DEFAULT_CHARSET = 1
FW_NORMAL = 400
FW_MEDIUM = 500
FW_SEMIBOLD = 600
FW_BOLD = 700

IDC_ARROW = 32512
IDC_HAND = 32649
IDC_IBEAM = 32513

NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004
NIF_STATE = 0x00000008
NIF_INFO = 0x00000010
NIIF_INFO = 0x00000001
NIIF_NONE = 0x00000000

MF_STRING = 0x00000000
MF_SEPARATOR = 0x00000800
MF_CHECKED = 0x00000008
MF_ENABLED = 0x00000000
MF_GRAYED = 0x00000001
TPM_RIGHTBUTTON = 0x0002
TPM_BOTTOMALIGN = 0x0020
TPM_LEFTALIGN = 0x0000
TPM_NONOTIFY = 0x0080
TPM_RETURNCMD = 0x0100

IMAGE_ICON = 1
LR_LOADFROMFILE = 0x00000010
LR_DEFAULTSIZE = 0x00000040

ICON_SMALL = 0
ICON_BIG = 1

MB_OK = 0x00000000
MB_ICONERROR = 0x00000010
MB_ICONINFORMATION = 0x00000040
MB_SETFOREGROUND = 0x00010000
MB_TOPMOST = 0x00040000

IDCANCEL = 2
VK_ESCAPE = 0x1B
VK_RETURN = 0x0D
VK_TAB = 0x09
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_SHIFT = 0x10

TME_LEAVE = 0x00000002
DWM_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
ERROR_ALREADY_EXISTS = 183


# ---------------- 结构体 ----------------
class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [
        ("hdc", wt.HDC),
        ("fErase", BOOL),
        ("rcPaint", RECT),
        ("fRestore", BOOL),
        ("fIncUpdate", BOOL),
        ("rgbReserved", ctypes.c_byte * 32),
    ]


class TRACKMOUSEEVENT(ctypes.Structure):
    _fields_ = [
        ("cbSize", DWORD),
        ("dwFlags", DWORD),
        ("hwndTrack", wt.HWND),
        ("dwHoverTime", DWORD),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", ctypes.c_ushort),
        ("biBitCount", ctypes.c_ushort),
        ("biCompression", DWORD),
        ("biSizeImage", DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", DWORD),
        ("biClrImportant", DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", DWORD * 1)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def guid(text: str) -> GUID:
    return GUID.from_buffer_copy(uuid.UUID(text).bytes_le)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", UINT),
        ("style", UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wt.HINSTANCE),
        ("hIcon", wt.HANDLE),
        ("hCursor", wt.HANDLE),
        ("hbrBackground", wt.HANDLE),
        ("lpszMenuName", wt.LPCWSTR),
        ("lpszClassName", wt.LPCWSTR),
        ("hIconSm", wt.HANDLE),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", DWORD),
        ("hWnd", wt.HWND),
        ("uID", UINT),
        ("uFlags", UINT),
        ("uCallbackMessage", UINT),
        ("hIcon", wt.HANDLE),
        ("szTip", ctypes.c_wchar * 128),
        ("dwState", DWORD),
        ("dwStateMask", DWORD),
        ("szInfo", ctypes.c_wchar * 256),
        ("uVersion", UINT),
        ("szInfoTitle", ctypes.c_wchar * 64),
        ("dwInfoFlags", DWORD),
        ("guidItem", GUID),
        ("hBalloonIcon", wt.HANDLE),
    ]


class BROWSEINFOW(ctypes.Structure):
    _fields_ = [
        ("hwndOwner", wt.HWND),
        ("pidlRoot", ctypes.c_void_p),
        ("pszDisplayName", ctypes.c_wchar_p),
        ("lpszTitle", wt.LPCWSTR),
        ("ulFlags", UINT),
        ("lpfn", ctypes.c_void_p),
        ("lParam", LPARAM),
        ("iImage", ctypes.c_int),
    ]


# ---------------- 函数原型 ----------------
user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wt.ATOM
user32.CreateWindowExW.argtypes = [
    DWORD, wt.LPCWSTR, wt.LPCWSTR, DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wt.HWND, wt.HMENU, wt.HINSTANCE, ctypes.c_void_p,
]
user32.CreateWindowExW.restype = wt.HWND
user32.DefWindowProcW.argtypes = [wt.HWND, UINT, WPARAM, LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.SendMessageW.argtypes = [wt.HWND, UINT, WPARAM, LPARAM]
user32.SendMessageW.restype = LRESULT
user32.PostMessageW.argtypes = [wt.HWND, UINT, WPARAM, LPARAM]
user32.PostMessageW.restype = BOOL
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.ShowWindow.restype = BOOL
user32.UpdateWindow.argtypes = [wt.HWND]
user32.DestroyWindow.argtypes = [wt.HWND]
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, UINT, UINT]
user32.GetMessageW.restype = BOOL
user32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
user32.DispatchMessageW.restype = LRESULT
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsWindowVisible.restype = BOOL
user32.GetForegroundWindow.restype = wt.HWND
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.SetForegroundWindow.restype = BOOL
user32.BringWindowToTop.argtypes = [wt.HWND]
user32.SetFocus.argtypes = [wt.HWND]
user32.SetFocus.restype = wt.HWND
user32.GetFocus.restype = wt.HWND
user32.GetActiveWindow.restype = wt.HWND
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(RECT)]
user32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(RECT)]
user32.MoveWindow.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, BOOL]
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, UINT]
user32.SetWindowPos.restype = BOOL
user32.InvalidateRect.argtypes = [wt.HWND, ctypes.POINTER(RECT), BOOL]
user32.BeginPaint.argtypes = [wt.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.BeginPaint.restype = wt.HDC
user32.EndPaint.argtypes = [wt.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.SetCursor.argtypes = [wt.HANDLE]
user32.SetCursor.restype = wt.HANDLE
user32.LoadCursorW.argtypes = [wt.HINSTANCE, ctypes.c_void_p]
user32.LoadCursorW.restype = wt.HANDLE
user32.LoadImageW.argtypes = [wt.HINSTANCE, wt.LPCWSTR, UINT, ctypes.c_int, ctypes.c_int, UINT]
user32.LoadImageW.restype = wt.HANDLE
user32.SetTimer.argtypes = [wt.HWND, ctypes.c_size_t, UINT, ctypes.c_void_p]
user32.SetTimer.restype = ctypes.c_size_t
user32.KillTimer.argtypes = [wt.HWND, ctypes.c_size_t]
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.SystemParametersInfoW.argtypes = [UINT, UINT, ctypes.c_void_p, UINT]
user32.GetMonitorInfoW.argtypes = [wt.HANDLE, ctypes.c_void_p]
user32.MonitorFromPoint.argtypes = [wt.POINT, DWORD]
user32.MonitorFromPoint.restype = wt.HANDLE
user32.TrackMouseEvent.argtypes = [ctypes.POINTER(TRACKMOUSEEVENT)]
user32.SetCapture.argtypes = [wt.HWND]
user32.ReleaseCapture.restype = BOOL
user32.GetCapture.restype = wt.HWND
user32.MessageBoxW.argtypes = [wt.HWND, wt.LPCWSTR, wt.LPCWSTR, UINT]
user32.MessageBoxW.restype = ctypes.c_int
user32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
user32.FindWindowW.restype = wt.HWND
user32.CreatePopupMenu.restype = wt.HMENU
user32.AppendMenuW.argtypes = [wt.HMENU, UINT, ctypes.c_size_t, wt.LPCWSTR]
user32.AppendMenuW.restype = BOOL
user32.TrackPopupMenu.argtypes = [wt.HMENU, UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, ctypes.c_void_p]
user32.TrackPopupMenu.restype = BOOL
user32.DestroyMenu.argtypes = [wt.HMENU]
user32.GetKeyState.argtypes = [ctypes.c_int]
user32.GetKeyState.restype = ctypes.c_short
user32.SetWindowTextW.argtypes = [wt.HWND, wt.LPCWSTR]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.EnableWindow.argtypes = [wt.HWND, BOOL]
user32.RedrawWindow.argtypes = [wt.HWND, ctypes.c_void_p, ctypes.c_void_p, UINT]
user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wt.HWND, UINT, WPARAM, LPARAM]
user32.CallWindowProcW.restype = LRESULT
user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.DrawTextW.argtypes = [wt.HDC, wt.LPCWSTR, ctypes.c_int, ctypes.POINTER(RECT), UINT]
user32.DrawTextW.restype = ctypes.c_int
user32.FillRect.argtypes = [wt.HDC, ctypes.POINTER(RECT), wt.HANDLE]
user32.GetDpiForWindow.argtypes = [wt.HWND]
user32.GetDpiForWindow.restype = UINT
user32.GetDpiForSystem.restype = UINT
user32.GetDC.argtypes = [wt.HWND]
user32.GetDC.restype = wt.HDC
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
user32.ReleaseDC.restype = ctypes.c_int
user32.ScreenToClient.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
user32.ScreenToClient.restype = BOOL
user32.IsIconic.argtypes = [wt.HWND]
user32.IsIconic.restype = BOOL
user32.SendInput.argtypes = [UINT, ctypes.c_void_p, ctypes.c_int]
user32.SendInput.restype = UINT
user32.FlashWindow.argtypes = [wt.HWND, BOOL]
user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
user32.SetProcessDpiAwarenessContext.restype = BOOL
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long
user32.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_long]
user32.SetWindowLongW.restype = ctypes.c_long

gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
gdi32.CreateCompatibleBitmap.restype = wt.HBITMAP
gdi32.SelectObject.argtypes = [wt.HDC, wt.HANDLE]
gdi32.SelectObject.restype = wt.HANDLE
gdi32.DeleteObject.argtypes = [wt.HANDLE]
gdi32.DeleteObject.restype = BOOL
gdi32.DeleteDC.argtypes = [wt.HDC]
gdi32.BitBlt.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HDC, ctypes.c_int, ctypes.c_int, DWORD]
gdi32.CreateSolidBrush.argtypes = [COLORREF]
gdi32.CreateSolidBrush.restype = wt.HANDLE
gdi32.CreatePen.argtypes = [ctypes.c_int, ctypes.c_int, COLORREF]
gdi32.CreatePen.restype = wt.HANDLE
gdi32.RoundRect.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
gdi32.RoundRect.restype = BOOL
gdi32.Rectangle.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
gdi32.Ellipse.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
gdi32.MoveToEx.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
gdi32.LineTo.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
gdi32.Polyline.argtypes = [wt.HDC, ctypes.POINTER(wt.POINT), ctypes.c_int]
gdi32.SetTextColor.argtypes = [wt.HDC, COLORREF]
gdi32.SetBkColor.argtypes = [wt.HDC, COLORREF]
gdi32.SetBkMode.argtypes = [wt.HDC, ctypes.c_int]
gdi32.CreateFontW.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD, wt.LPCWSTR]
gdi32.CreateFontW.restype = wt.HANDLE
gdi32.GetTextExtentPoint32W.argtypes = [wt.HDC, wt.LPCWSTR, ctypes.c_int, ctypes.POINTER(wt.SIZE)]
gdi32.GetTextExtentPoint32W.restype = BOOL
gdi32.GetStockObject.argtypes = [ctypes.c_int]
gdi32.GetStockObject.restype = wt.HANDLE
gdi32.CreateDIBSection.argtypes = [wt.HDC, ctypes.POINTER(BITMAPINFO), UINT, ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, DWORD]
gdi32.CreateDIBSection.restype = wt.HBITMAP
gdi32.StretchDIBits.argtypes = [
    wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.c_void_p, ctypes.POINTER(BITMAPINFO), UINT, DWORD,
]
gdi32.StretchDIBits.restype = ctypes.c_int
gdi32.SetStretchBltMode.argtypes = [wt.HDC, ctypes.c_int]
gdi32.SetStretchBltMode.restype = ctypes.c_int
gdi32.SetBrushOrgEx.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
gdi32.SetBrushOrgEx.restype = BOOL
gdi32.Polygon.argtypes = [wt.HDC, ctypes.POINTER(wt.POINT), ctypes.c_int]
gdi32.Polygon.restype = BOOL
msimg32.AlphaBlend.argtypes = [
    wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    BLENDFUNCTION,
]
msimg32.AlphaBlend.restype = BOOL

shell32.Shell_NotifyIconW.argtypes = [DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
shell32.Shell_NotifyIconW.restype = BOOL
shell32.SHBrowseForFolderW.argtypes = [ctypes.POINTER(BROWSEINFOW)]
shell32.SHBrowseForFolderW.restype = ctypes.c_void_p
shell32.SHGetPathFromIDListW.argtypes = [ctypes.c_void_p, wt.LPWSTR]
shell32.SHGetPathFromIDListW.restype = BOOL
shell32.SHCreateItemFromParsingName.argtypes = [wt.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
shell32.SHCreateItemFromParsingName.restype = HRESULT

ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, DWORD]
ole32.CoInitializeEx.restype = HRESULT
ole32.CoCreateInstance.argtypes = [ctypes.POINTER(GUID), ctypes.c_void_p, DWORD, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
ole32.CoCreateInstance.restype = HRESULT
ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]

kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
kernel32.GetModuleHandleW.restype = wt.HMODULE
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.CloseHandle.restype = BOOL
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, BOOL, wt.LPCWSTR]
kernel32.CreateMutexW.restype = wt.HANDLE

dwmapi.DwmSetWindowAttribute.argtypes = [wt.HWND, DWORD, ctypes.c_void_p, DWORD]
dwmapi.DwmSetWindowAttribute.restype = HRESULT


# ---------------- 辅助函数 ----------------
def rgb(hex_color: str) -> int:
    text = hex_color.lstrip("#")
    r, g, b = int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)
    return r | (g << 8) | (b << 16)


def loword(value: int) -> int:
    return value & 0xFFFF


def hiword(value: int) -> int:
    return (value >> 16) & 0xFFFF


def signed_xy(lparam: int) -> tuple[int, int]:
    x = lparam & 0xFFFF
    y = (lparam >> 16) & 0xFFFF
    if x >= 0x8000:
        x -= 0x10000
    if y >= 0x8000:
        y -= 0x10000
    return x, y


def set_text(hwnd: int, text: str) -> None:
    user32.SetWindowTextW(hwnd, text)


def get_text(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def load_icon(path: str, width: int = 0, height: int = 0) -> int:
    flags = LR_LOADFROMFILE | (LR_DEFAULTSIZE if (width == 0 and height == 0) else 0)
    return int(user32.LoadImageW(None, path, IMAGE_ICON, width, height, flags) or 0)


def enable_dpi_awareness() -> None:
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def center_window_rect(width: int, height: int, anchor: tuple[int, int] | None = None) -> tuple[int, int]:
    """把窗口居中到光标所在显示器（或主显示器）的工作区。"""
    pt = wt.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    hmon = user32.MonitorFromPoint(pt, MONITOR_DEFAULTTONEAREST)
    info = (ctypes.c_uint32 * 10)()  # MONITORINFO: cbSize(4) + rcMonitor(16) + rcWork(16)...
    info[0] = ctypes.sizeof(info)
    left = top = 0
    work_w, work_h = user32.GetSystemMetrics(SM_CXSCREEN), user32.GetSystemMetrics(SM_CYSCREEN)
    if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
        # rcWork: DWORD[1..4] as signed 32-bit
        vals = [ctypes.c_int(info[i]).value for i in (1, 2, 3, 4, 5, 6, 7, 8)]
        mono_l, mono_t, mono_r, mono_b, work_l, work_t, work_r, work_b = vals
        left, top, work_w, work_h = work_l, work_t, work_r - work_l, work_b - work_t
    return left + max(0, (work_w - width) // 2), top + max(0, (work_h - height) // 2)


def or_work_area() -> tuple[int, int, int, int]:
    rc = RECT()
    if user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rc), 0):
        return rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top
    return 0, 0, user32.GetSystemMetrics(SM_CXSCREEN), user32.GetSystemMetrics(SM_CYSCREEN)


# ---------------- 现代文件夹选择框（IFileOpenDialog） ----------------
FOS_NOCHANGEDIR = 0x00000008
FOS_PICKFOLDERS = 0x00000020
FOS_FORCEFILESYSTEM = 0x00000040
FOS_PATHMUSTEXIST = 0x00000800
SIGDN_FILESYSPATH = 0x80058000

_CLSID_FILE_OPEN_DIALOG = guid("DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7")
_IID_IFILE_OPEN_DIALOG = guid("d57c7288-d4ad-4768-be02-9d969532d960")
_IID_ISHELL_ITEM = guid("43826d1e-e718-42ee-bc55-a1e261c37bfe")


def _com_fn(ptr: int, index: int, restype, *argtypes):
    vtable = ctypes.cast(ctypes.c_void_p(ptr), ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    prototype = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return prototype(vtable[index])


def _com_release(ptr: int) -> None:
    if ptr:
        _com_fn(ptr, 2, ctypes.c_ulong)(ptr)


def pick_folder(hwnd: int, initial: str = "") -> str | None:
    """弹出系统文件夹选择框；取消返回 None。优先使用现代 IFileOpenDialog。"""
    try:
        result = _pick_folder_modern(hwnd, initial)
        if result is not _FALLBACK:
            return result
    except Exception:
        pass
    return _pick_folder_legacy(hwnd, initial)


_FALLBACK = object()


def _pick_folder_modern(hwnd: int, initial: str) -> object:
    ole32.CoInitializeEx(None, 0x2)  # COINIT_APARTMENTTHREADED
    dialog = ctypes.c_void_p()
    hr = ole32.CoCreateInstance(ctypes.byref(_CLSID_FILE_OPEN_DIALOG), None, 1, ctypes.byref(_IID_IFILE_OPEN_DIALOG), ctypes.byref(dialog))
    if hr != 0 or not dialog.value:
        return _FALLBACK
    ptr = dialog.value
    try:
        options = DWORD(0)
        get_options = _com_fn(ptr, 10, HRESULT, ctypes.POINTER(DWORD))
        set_options = _com_fn(ptr, 9, HRESULT, DWORD)
        set_title = _com_fn(ptr, 17, HRESULT, wt.LPCWSTR)
        set_folder = _com_fn(ptr, 12, HRESULT, ctypes.c_void_p)
        show = _com_fn(ptr, 3, HRESULT, wt.HWND)
        get_result = _com_fn(ptr, 20, HRESULT, ctypes.POINTER(ctypes.c_void_p))
        if get_options(ptr, ctypes.byref(options)) == 0:
            set_options(ptr, options.value | FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM | FOS_PATHMUSTEXIST | FOS_NOCHANGEDIR)
        set_title(ptr, "选择录像保存位置")
        if initial:
            item = ctypes.c_void_p()
            if shell32.SHCreateItemFromParsingName(initial, None, ctypes.byref(_IID_ISHELL_ITEM), ctypes.byref(item)) == 0 and item.value:
                set_folder(ptr, item.value)
                _com_release(item.value)
        hr = show(ptr, hwnd)
        if hr != 0:  # 用户取消或失败
            return None
        item = ctypes.c_void_p()
        if get_result(ptr, ctypes.byref(item)) != 0 or not item.value:
            return None
        try:
            get_name = _com_fn(item.value, 5, HRESULT, DWORD, ctypes.POINTER(ctypes.c_void_p))
            name_ptr = ctypes.c_void_p()
            if get_name(item.value, SIGDN_FILESYSPATH, ctypes.byref(name_ptr)) != 0 or not name_ptr.value:
                return None
            try:
                return ctypes.wstring_at(name_ptr.value)
            finally:
                ole32.CoTaskMemFree(name_ptr.value)
        finally:
            _com_release(item.value)
    finally:
        _com_release(ptr)


def _pick_folder_legacy(hwnd: int, initial: str) -> str | None:
    buf = ctypes.create_unicode_buffer(260)
    bi = BROWSEINFOW()
    bi.hwndOwner = hwnd
    bi.pszDisplayName = ctypes.cast(buf, ctypes.c_wchar_p)
    bi.lpszTitle = "选择录像保存位置"
    bi.ulFlags = 0x0001 | 0x0010 | 0x0040  # RETURNONLYFSDIRS | EDITBOX | NEWDIALOGSTYLE
    pidl = shell32.SHBrowseForFolderW(ctypes.byref(bi))
    if not pidl:
        return None
    try:
        path_buf = ctypes.create_unicode_buffer(1024)
        if shell32.SHGetPathFromIDListW(pidl, path_buf):
            return path_buf.value
        return None
    finally:
        ole32.CoTaskMemFree(pidl)
