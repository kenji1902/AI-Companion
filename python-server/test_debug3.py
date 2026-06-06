"""Debug topological sort."""
import json
import sqlite3

db = sqlite3.connect('data/companion.db')
row = db.execute('SELECT data FROM flows WHERE id=?', ('flow-main',)).fetchone()
flow = json.loads(row[0])

from ai_companion.graph_resolver import build_graph, topological_sort

nodes = flow['nodes']
edges = flow['edges']
graph = build_graph(nodes, edges)

start = 'transformNode-1780736662431'
order = topological_sort(start, graph)

print("Topological order from test transform:")
for i, nid in enumerate(order):
    n = next((n for n in nodes if n['id'] == nid), None)
    label = n.get('data', {}).get('label', '?') if n else '?'
    ntype = n.get('type', '?') if n else '?'
    print(f"  {i}: {nid[-12:]} ({ntype}) [{label}]")

# Now simulate the first pass
print("\n=== Simulating first pass ===")
from ai_companion.nodes import get_executor
results = {}

for nid in order:
    n = next((n for n in nodes if n['id'] == nid), None)
    if not n:
        continue
    ntype = n.get('type')
    
    ex = get_executor(ntype)
    if not ex:
        continue
    
    from ai_companion.graph_resolver import is_part_of_branch, resolve_inputs, resolve_all_inputs
    
    if is_part_of_branch(nid, graph):
        print(f"  SKIP {nid[-12:]} ({ntype}) - part of branch")
        continue
    
    if ntype == 'joinNode':
        inp = resolve_all_inputs(nid, graph, results)
    else:
        inp = resolve_inputs(nid, graph, results)
    
    print(f"  EXEC {nid[-12:]} ({ntype}): inputs = {inp}")
    
    result = ex.execute(inp, n.get('config', {}))
    results[nid] = result
    print(f"       outputs = {result.get('outputs', {})}")
    
    if ntype == 'splitterNode':
        print("       -> running parallel branches")
        from collections import defaultdict
        entry = graph.get(nid)
        branches_by_handle = defaultdict(list)
        for edge in entry['downstream']:
            branches_by_handle[edge.get('sourceHandle', 'default')].append(edge)
        
        for handle, edges_list in branches_by_handle.items():
            for edge in edges_list:
                target_id = edge['target']
                tn = next((n for n in nodes if n['id'] == target_id), None)
                if not tn or tn.get('type') in ('joinNode', 'splitterNode'):
                    continue
                
                # Walk downstream
                stack = [(target_id, tn)]
                while stack:
                    cid, cn = stack.pop(0)
                    if cid in results:
                        continue
                    
                    tinp = resolve_inputs(cid, graph, results)
                    print(f"    BRANCH {cid[-12:]} ({cn.get('type')}): inputs = {tinp}")
                    
                    tex = get_executor(cn.get('type'))
                    if tex:
                        tresult = tex.execute(tinp, cn.get('config', {}))
                        results[cid] = tresult
                        print(f"            outputs = {tresult.get('outputs', {})}")
                    
                    c_entry = graph.get(cid)
                    if c_entry:
                        for cedge in c_entry['downstream']:
                            ctarget = cedge['target']
                            ctn = next((n for n in nodes if n['id'] == ctarget), None)
                            if ctn and ctn.get('type') not in ('joinNode', 'splitterNode'):
                                stack.append((ctarget, ctn))
    
    print()

print("=== Final results ===")
for nid, result in results.items():
    n = next((n for n in nodes if n['id'] == nid), None)
    ntype = n.get('type', '?') if n else '?'
    print(f"  {nid[-12:]} ({ntype}): outputs = {result.get('outputs', {})}")
