from aether_host.desktop_ui.ipc_client import IpcClient
import time

client = IpcClient()
print('Connecting...')
client.connect()
time.sleep(2)
print(f'State: {client.state}')

# Test launch terminal
def on_launch(success, session_id, payload):
    print(f'Launch: success={success}, session_id={session_id}')
    if success:
        print('Attaching to session...')
        client.attach_session(session_id, callback=on_attach)

def on_attach(success, data, next_cursor, truncated):
    print(f'Attach: success={success}, cursor={next_cursor}, truncated={truncated}')
    if data:
        print(f'Data: {data[:200]}')
    if success:
        print('Sending input "dir\\n"...')
        client.send_input(session_id, b"dir\n", callback=on_input)

def on_input(success, written):
    print(f'Input: success={success}, written={written}')
    time.sleep(1)
    print('Getting output...')
    client.attach_session(session_id, cursor=next_cursor, callback=on_attach2)

def on_attach2(success, data, next_cursor, truncated):
    print(f'Attach2: success={success}, cursor={next_cursor}')
    if data:
        print(f'Data: {data[:500]}')
    print('Terminating session...')
    client.terminate_session(session_id, callback=on_terminate)

def on_terminate(success, exit_code):
    print(f'Terminate: success={success}, exit_code={exit_code}')
    print('Done')
    client.disconnect()

session_id = None

print('Launching cmd-terminal...')
client.launch_session('cmd-terminal', callback=on_launch)

# Keep alive
time.sleep(15)