with open('aether_host/ipc_server.py', 'r') as f:
    lines = f.readlines()
    for i, line in enumerate(lines[583:620], start=584):
        print(f"{i}: {line.rstrip()}")