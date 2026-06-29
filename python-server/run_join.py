import sys
sys.path.insert(0, '.')
from ai_companion.compiler import PipelineCompiler
from ai_companion.utils.flow_store import load_flow

flow = load_flow('flow-main')
start_id = 'transformNode-1780723881346'
options = flow.get('options', {})
print('Options:', options)

compiler = PipelineCompiler()
script = compiler.compile(start_id, flow['nodes'], flow['edges'], {**options, 'run_all': True})

ns = {}
exec(script, ns)

results = []
def on_node_start(nid):
    results.append(('start', nid))
def on_node_result(r):
    results.append(('result', r['node_id'], r.get('outputs', {}), r.get('error')))
def on_node_stdout(nid, line):
    if line.strip():
        results.append(('stdout', nid, line.strip()))

ns['compiled_flow'](
    results=None,
    _callbacks={
        'on_node_start': on_node_start,
        'on_node_result': on_node_result,
        'on_node_stdout': on_node_stdout,
    }
)

for r in results:
    if r[0] == 'start':
        print(f'[START] {r[1]}')
    elif r[0] == 'result':
        print(f'[RESULT] {r[1]} outputs={repr(r[2])[:150]} error={r[3]}')
    elif r[0] == 'stdout':
        print(f'[STDOUT] {r[1]}: {r[2]}')
