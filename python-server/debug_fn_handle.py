"""Debug: Check if fn-handle execution is happening correctly."""
import sys
sys.path.insert(0, '.')
from ai_companion.compiler import PipelineCompiler

c = PipelineCompiler()

script = c.compile('n2', [
    {'id':'n1','type':'transformNode','data':{'label':'Node1'},'config':{
        'code': "result = 'hello from node1'",
        'inputs': {},
        'outputs': {'result': {'type': 'any'}},
        'asyncMode': False,
    }},
    {'id':'n2','type':'transformNode','data':{'label':'Node2'},'config':{
        'code': 'import time\nimport asyncio\nfor i in range(2):\n    print(i)\n    time.sleep(1)\nresult = str(fn1)',
        'inputs': {},
        'outputs': {'result': {'type': 'any'}},
        'asyncMode': False,
    }},
    {'id':'n3','type':'transformNode','data':{'label':'Node3'},'config':{
        'code': 'import asyncio\nasync def fetch_data():\n    print("Starting data fetch...")\n    await asyncio.sleep(2)\n    print("Data fetched!")\n    return {"status": "success"}\nasync def main():\n    res = await fetch_data()\n    return res\nout1 = main()',
        'inputs': {},
        'outputs': {'out1': {'type': 'any'}},
        'asyncMode': True,
    }},
], [
    {'source':'n1','target':'n2','sourceHandle':'out-result','targetHandle':'var-input_text'},
    {'source':'n3','target':'n2','sourceHandle':'output-async','targetHandle':'fn-fn1'},
])

# Show all lines mentioning n3
lines = script.split('\n')
print("=== Lines mentioning n3 ===")
for i, line in enumerate(lines):
    if "'n3'" in line:
        for j in range(max(0,i-2), min(len(lines), i+4)):
            print(f'{j:4d}: {lines[j]}')
        print('---')

print()
print("=== Lines mentioning fn1 ===")
for i, line in enumerate(lines):
    if 'fn1' in line or '_fn_result' in line:
        for j in range(max(0,i-2), min(len(lines), i+4)):
            print(f'{j:4d}: {lines[j]}')
        print('---')

print()
print("=== Lines mentioning n2 execution (the consumer) ===")
for i, line in enumerate(lines):
    if "'n2'" in line or "n2" in line.replace('_', ''):
        if any(x in line for x in ['def', 'results', 'outputs', 'execution', 'callback']):
            for j in range(max(0,i-2), min(len(lines), i+4)):
                print(f'{j:4d}: {lines[j]}')
            print('---')
