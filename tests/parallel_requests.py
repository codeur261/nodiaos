"""Observe scheduler counters inside the offline profile guest."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from threading import Barrier
import time


def request(path, body=None):
    conn = HTTPConnection('127.0.0.1', 8080, timeout=60)
    try:
        if body is None:
            conn.request('GET', path)
        else:
            conn.request('POST', path, json.dumps(body), {'Content-Type': 'application/json'})
        res = conn.getresponse()
        data = res.read()
        assert res.status == 200, (res.status, data[:200])
        return data
    finally:
        conn.close()


def counters():
    return {key: float(value) for key, value in
            (line.split() for line in request('/metrics').decode().splitlines() if line.startswith('llamacpp:'))}


gate = Barrier(4, timeout=10)


def generate(i):
    gate.wait()
    result = json.loads(request('/completion', {'prompt': f'Question {i}', 'ignore_eos': True}))
    assert result['tokens_predicted'] == 128, result['tokens_predicted']
    actual = result['generation_settings']
    assert actual['top_k'] == 17 and actual['n_predict'] == 128
    return result['id_slot']


with ThreadPoolExecutor(max_workers=3) as executor:
    jobs = [executor.submit(generate, i) for i in range(3)]
    gate.wait()
    seen = set()
    deadline = time.monotonic() + 55
    while time.monotonic() < deadline and not all(j.done() for j in jobs):
        sample = counters()
        seen.add((sample['llamacpp:requests_processing'], sample['llamacpp:requests_deferred']))
        if (2, 1) in seen:
            break
        time.sleep(.03)
    slots = [j.result() for j in jobs]
    assert (2, 1) in seen and set(slots) == {0, 1}, (seen, slots)
    final = counters()
    assert final['llamacpp:requests_processing'] == final['llamacpp:requests_deferred'] == 0
    print('T37_OK: processing=2 queued=1; 3 x 128 tokens; top_k=17; slots:', slots)
