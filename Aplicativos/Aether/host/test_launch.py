from aether_host.desktop_ui.ipc_client import IpcClient
import time

client = IpcClient()
print('Connecting...')
client.connect()
time.sleep(2)
print(f'State: {client.state}')

# Test launch terminal
def on_launch(success, session_id, payload):
    print(f'Launch: success={success}, session_id={session_id}, payload={payload}')

print('Launching cmd-terminal...')
client.launch_session('cmd-terminal', callback=on_launch)
time.sleep(5)
print('Done')
client.disconnect()