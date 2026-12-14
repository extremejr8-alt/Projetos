import sys
import threading
import uuid
import time
import ctypes
from ctypes import wintypes
sys.path.insert(0, '.')
from aether_host.ipc_server import SecureNamedPipeServer, connect_named_pipe, MessageType, VERSION, FrameHeader, encode_frame, decode_frame, get_current_user_sid_str, build_owner_only_security_descriptor
from aether_host.win32 import kernel32, ERROR_IO_PENDING, ERROR_PIPE_CONNECTED, WAIT_OBJECT_0, INFINITE, OVERLAPPED, wintypes as win32_wintypes, SECURITY_ATTRIBUTES, PIPE_ACCESS_DUPLEX, FILE_FLAG_OVERLAPPED, FILE_FLAG_FIRST_PIPE_INSTANCE, PIPE_TYPE_BYTE, PIPE_READMODE_BYTE, PIPE_WAIT, PIPE_REJECT_REMOTE_CLIENTS, PIPE_UNLIMITED_INSTANCES, INVALID_HANDLE_VALUE

# ERROR_PIPE_CONNECTED = 535 (0x217)
ERROR_PIPE_CONNECTED = 535

pipe_name = '\\\\.\\pipe\\aether-test-' + uuid.uuid4().hex[:10]
print('Pipe name:', repr(pipe_name))

# Test with client connecting BEFORE server waits (race condition scenario)
def test_accept():
    print('Creating server pipe FIRST...', flush=True)
    sd_ptr, _ = build_owner_only_security_descriptor(get_current_user_sid_str())
    try:
        sa = SECURITY_ATTRIBUTES()
        sa.nLength = ctypes.sizeof(SECURITY_ATTRIBUTES)
        sa.lpSecurityDescriptor = sd_ptr
        sa.bInheritHandle = False
        open_mode = PIPE_ACCESS_DUPLEX | FILE_FLAG_OVERLAPPED | FILE_FLAG_FIRST_PIPE_INSTANCE
        pipe_mode = PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_WAIT | PIPE_REJECT_REMOTE_CLIENTS
        h = kernel32.CreateNamedPipeW(
            pipe_name,
            open_mode,
            pipe_mode,
            PIPE_UNLIMITED_INSTANCES,
            65536,
            65536,
            0,
            ctypes.byref(sa),
        )
        print(f'CreateNamedPipeW returned handle: {h}', flush=True)
        if h == INVALID_HANDLE_VALUE or not h:
            err = ctypes.get_last_error()
            print(f'CreateNamedPipeW failed: {err}', flush=True)
            return
    finally:
        kernel32.LocalFree(sd_ptr)

    print('Pipe created, now starting client...', flush=True)
    client_connected = threading.Event()
    client_handle = [None]

    def client_connect():
        time.sleep(0.1)
        print('CLIENT: Connecting...', flush=True)
        for _ in range(10):
            h_client = kernel32.CreateFileW(
                pipe_name,
                0x80000000 | 0x40000000,  # GENERIC_READ | GENERIC_WRITE
                0,
                None,
                3,  # OPEN_EXISTING
                FILE_FLAG_OVERLAPPED,
                None,
            )
            if h_client != INVALID_HANDLE_VALUE and h_client != 0:
                print('CLIENT: Connected!', flush=True)
                client_handle[0] = h_client
                client_connected.set()
                return
            err = ctypes.get_last_error()
            if err != 231:  # ERROR_PIPE_BUSY
                print(f'CLIENT: CreateFile failed: {err}', flush=True)
                return
            if not kernel32.WaitNamedPipeW(pipe_name, 2000):
                wait_err = ctypes.get_last_error()
                if wait_err != 231:
                    print(f'CLIENT: WaitNamedPipe failed: {wait_err}', flush=True)
                    return
        print('CLIENT: Failed to connect', flush=True)

    client_thread = threading.Thread(target=client_connect)
    client_thread.start()

    # Wait for client to connect first
    client_connected.wait(timeout=5.0)
    time.sleep(0.2)  # Let connection fully establish

    print('Client connected, now calling ConnectNamedPipe with OVERLAPPED...', flush=True)
    connect_event = kernel32.CreateEventW(None, True, False, None)
    ov = OVERLAPPED()
    ov.hEvent = connect_event

    # Try ConnectNamedPipe WITH overlapped - check error BEFORE and AFTER
    print('ctypes.get_last_error() BEFORE:', ctypes.get_last_error(), flush=True)
    print('kernel32.GetLastError() BEFORE:', kernel32.GetLastError(), flush=True)
    ok = kernel32.ConnectNamedPipe(h, ctypes.byref(ov))
    print('ctypes.get_last_error() AFTER:', ctypes.get_last_error(), flush=True)
    print('kernel32.GetLastError() AFTER:', kernel32.GetLastError(), flush=True)
    err = ctypes.get_last_error()
    print(f'ConnectNamedPipe (with overlapped) ok={ok}, err={err}', flush=True)

    # Also try without overlapped
    print('\\nTrying without overlapped...', flush=True)
    print('ctypes.get_last_error() BEFORE:', ctypes.get_last_error(), flush=True)
    print('kernel32.GetLastError() BEFORE:', kernel32.GetLastError(), flush=True)
    ok2 = kernel32.ConnectNamedPipe(h, None)
    print('ctypes.get_last_error() AFTER:', ctypes.get_last_error(), flush=True)
    print('kernel32.GetLastError() AFTER:', kernel32.GetLastError(), flush=True)
    err2 = ctypes.get_last_error()
    print(f'ConnectNamedPipe (no overlapped) ok={ok2}, err={err2}', flush=True)

    if ok:
        print('Connected synchronously!', flush=True)
    elif err == ERROR_PIPE_CONNECTED:
        print('ERROR_PIPE_CONNECTED - client already connected', flush=True)
    elif err == ERROR_IO_PENDING:
        print('ERROR_IO_PENDING - wait on event', flush=True)
        wait_res = kernel32.WaitForSingleObject(connect_event, 5000)
        print(f'WaitForSingleObject returned {wait_res}', flush=True)
        if wait_res == WAIT_OBJECT_0:
            dummy = wintypes.DWORD(0)
            if kernel32.GetOverlappedResult(h, ctypes.byref(ov), ctypes.byref(dummy), False):
                print('GetOverlappedResult succeeded - connected!', flush=True)
            else:
                print('GetOverlappedResult failed', flush=True)
        else:
            print('Wait timed out or failed', flush=True)
    else:
        print(f'Other error: {err}', flush=True)

    print('Connection established', flush=True)
    kernel32.CloseHandle(connect_event)
    kernel32.CloseHandle(h)
    client_thread.join()
    if client_handle[0]:
        kernel32.CloseHandle(client_handle[0])
    print('Test complete')

test_accept()