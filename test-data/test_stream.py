import requests
import json

body = {
    'node_id': 't1',
    'node_type': 'transformNode',
    'inputs': {'a': '10', 'b': '20'},
    'config': {
        'code': 'result = int(a) + int(b)\nfor i in range(5):\n    print("Step", i+1, "result =", result)\n    import time; time.sleep(0.3)\n    result += 1',
        'inputs': {'a': {'type': 'any', 'default': ''}, 'b': {'type': 'any', 'default': '42'}},
        'outputs': {'result': {'type': 'any'}}
    }
}

resp = requests.post('http://localhost:5000/api/node/execute-stream', json=body, stream=True, timeout=30)
print("Status:", resp.status_code)
for line in resp.iter_lines():
    if line:
        print("SSE:", line.decode())
