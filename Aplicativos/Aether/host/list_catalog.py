from aether_host.catalog import load_allowlist
catalog = load_allowlist('allowlist.json')
items = catalog.list_items()
for item in items:
    print(f'{item.item_id} ({item.item_type.value}): {item.display_name}')