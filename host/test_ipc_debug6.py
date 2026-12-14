import sys
import threading
import uuid
import time
import ctypes
from ctypes import wintypes
sys.path.insert(0, '.')
from aether_host.ipc_server import SecureNamedPipeServer, connect_named_pipe, MessageType, VERSION, FrameHeader, encode_frame, decode_frame, get_current_user_sid_str, build_owner_only_security_descriptor
from aether_host.win32 import kernel32, ERROR_IO_PENDING, ERROR_PIPE_CONNECTED, WAIT_OBJECT_0, INFINITE, OVERLAPPED, wintypes as win32_wintypes, SECURITY_ATTRIBUTES, PIPE_ACCESS_DUPLEX, FILE_FLAG_OVERLAPPED, FILE_FLAG_FIRST_PIPE_INSTANCE, PIPE_TYPE_BYTE, PIPE_READMODE_BYTE, PIPE_WAIT, PIPE_REJECT_REMOTE_CLIENTS, PIPE_UNLIMITED_INSTANCES, INVALID_HANDLE_VALUE

pipe_name = '\\\\.\\pipe\\aether-test-' + uuid.uuid4().hex[:10]
print('Pipe name:', repr(pipe_name))

def handler(conn):
    print('HANDLER: Thread started', flush=True)
    try:
        while True:
            print('HANDLER: calling recv_frame', flush=True)
            result = conn.recv_frame()
            print('HANDLER: recv_frame returned', result, flush=True)
            if result is None:
                print('HANDLER: EOF', flush=True)
                break
            header, payload = result
            print('HANDLER: got msg_type=', header.msg_type, flush=True)
            if header.msg_type == MessageType.HELLO:
                print('HANDLER: sending HELLO_ACK', flush=True)
                conn.send_frame(MessageType.HELLO_ACK, header.request_id, {'protocol_version': VERSION})
                print('HANDLER: sent HELLO_ACK', flush=True)
                break
    except Exception as e:
        print('HANDLER exception:', e, flush=True)
        import traceback
        traceback.print_exc()
    print('HANDLER: Thread exiting', flush=True)

# Manually test the accept logic
def test_accept():
    print('Creating security descriptor...', flush=True)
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

    print('Waiting for connection...', flush=True)
    connect_event = kernel32.CreateEventW(None, True, False, None)
    ov = OVERLAPPED()
    ov.hEvent = connect_event
    ok = kernel32.ConnectNamedPipe(h, ctypes.byref(ov))
    err = ctypes.get_last_error()
    print(f'ConnectNamedPipe ok={ok}, err={err}', flush=True)

    if not ok:
        if err == ERROR_IO_PENDING:
            print('ERROR_IO_PENDING - waiting...', flush=True)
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
        elif err == ERROR_PIPE_CONNECTED:
            print('ERROR_PIPE_CONNECTED - already connected synchronously', flush=True)
        else:
            print(f'Other error: {err}', flush=True)

    print('Connection established, testing client connection...', flush=True)
    kernel32.CloseHandle(connect_event)
    kernel32.CloseHandle(h)

test_accept()
print('Test complete')