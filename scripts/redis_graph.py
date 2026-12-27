"""Draw the restaurant data in Redis as an interactive graph (redis_graph.html)."""
import json
import webbrowser
from pathlib import Path

import redis

db = redis.Redis(host="localhost", port=6379, db=0, decode_responses=True)
nodes, edges = {}, []

def node(node_id, label, group):
    nodes[node_id] = {"id": node_id, "label": label, "group": group}

def records(prefix, set_name):
    for record_id in db.smembers(set_name):
        data = db.hgetall(f"{prefix}:{record_id}")
        if data:
            yield record_id, data

for pid, p in records("product", "products"):
    node(f"p{pid}", p.get("name", pid), "product")
for cid, c in records("customer", "customers"):
    node(f"c{cid}", c.get("name", cid), "customer")
for uid, u in records("user", "users"):  # password hashes are never exported
    node(f"u{uid}", f"{u.get('username', uid)}\n{u.get('role', '')}", "user")

for oid in db.zrange("orders:timeline", 0, -1):
    order = db.hgetall(f"order:{oid}")
    if not order:
        continue
    node(f"o{oid}", f"Order {oid}", "order")
    status = order.get("status", "unknown")
    node(f"s{status}", status, "status")
    edges.append({"from": f"o{oid}", "to": f"s{status}", "dashes": True})
    edges.append({"from": f"c{order['customer_id']}", "to": f"o{oid}", "label": "placed"})
    for item in json.loads(order.get("items", "[]")):
        product = f"p{item['product_id']}"
        if product not in nodes:  # deleted from the menu since the order
            node(product, item["name"], "product")
        edges.append({"from": f"o{oid}", "to": product, "label": f"x{item['quantity']}"})

graph = json.dumps({"nodes": list(nodes.values()), "edges": edges}).replace("</", "<\\/")
page = f"""<!DOCTYPE html>
<meta charset="utf-8"><title>Redis graph</title>
<style>body{{margin:0}}#graph{{height:100vh}}</style>
<div id="graph"></div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/vis-network/9.1.2/standalone/umd/vis-network.min.js"></script>
<script>
new vis.Network(document.getElementById("graph"), {graph},
  {{nodes: {{shape: "dot", size: 16}}, edges: {{arrows: "to"}}}});
</script>"""

output = Path(__file__).resolve().parent.parent / "redis_graph.html"
output.write_text(page, encoding="utf-8")
print(f"{len(nodes)} nodes, {len(edges)} links -> {output}")
webbrowser.open(output.as_uri())
