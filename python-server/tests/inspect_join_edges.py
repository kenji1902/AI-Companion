import sys, os, json, sqlite3
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'companion.db')
conn = sqlite3.connect(DB_PATH)
row = conn.execute('SELECT data FROM flows WHERE id=?', ('flow-main',)).fetchone()
conn.close()
flow = json.loads(row[0])
nodes = flow.get('nodes', [])
edges = flow.get('edges', [])

# Find the join and its upstream edges
for edge in edges:
    if edge['target'] == 'joinNode-1780819379646':
        print(f"  {edge['source']} --({edge.get('sourceHandle','?')})--> {edge['target']} --({edge.get('targetHandle','?')})")
