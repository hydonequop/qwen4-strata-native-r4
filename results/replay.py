"""Replay the homepage workload on your own local R4 server (Python 3.12 + Pillow)."""
import argparse
import csv
import hashlib
import http.client
import json
import os
from pathlib import Path
import tempfile
from time import perf_counter

from grade import check, groups
from workload import evaluate


def suite(ask, workdir):
    ask('math', 'What is 37 times 48? Give only the number.', 32, stream=True)
    evaluate(ask, True, workdir)
    ask('zh384', '请用中文详细解释推测解码的流程、优点和限制，分五点。', 384, stream=True)
    ask('code768', 'Write a thread-safe Python LRU cache with type hints, expiry and unit tests. Output only code.', 768, stream=True)
    lines = ['%04d: service-%d, rack=%d, version=%d' % (i, i%8, (i*53)%101, i%13) for i in range(270)]
    lines[223] += ', ticket=JUN-3864'
    ask('long_find', 'Search these records.\n' + '\n'.join(lines) +
        '\nOutput only the ticket on row 0223. No punctuation.', 32, stream=True)


def send(port, payload):
    headers = {'Content-Type': 'application/json'}
    if os.getenv('STRATA_API_KEY'):
        headers['Authorization'] = 'Bearer ' + os.environ['STRATA_API_KEY']
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=300)
    start = perf_counter()
    ttft = None
    try:
        conn.request('POST', '/v1/chat/completions', json.dumps(payload), headers)
        resp = conn.getresponse()
        if resp.status != 200:
            raise RuntimeError(f'Local API HTTP {resp.status}. Check port, model, key and vision support.')
        if not payload['stream']:
            result = json.load(resp)
            choice = result['choices'][0]
            return choice['message'], result['usage'], choice['finish_reason'], ttft, perf_counter()-start
        parts = []
        usage = finish = None
        for line in resp:
            if not line.startswith(b'data:'):
                continue
            data = line[5:].strip()
            if data == b'[DONE]':
                break
            packet = json.loads(data)
            usage = packet.get('usage') or usage
            for c in packet.get('choices', []):
                text = c['delta'].get('content') or ''
                if text and ttft is None:
                    ttft = perf_counter()-start
                parts.append(text)
                finish = c.get('finish_reason') or finish
        if not usage or not finish:
            raise RuntimeError('Incomplete response or missing stream usage')
        return dict(role='assistant', content=''.join(parts)), usage, finish, ttft, perf_counter()-start
    finally:
        conn.close()


def run(port, out, workdir):
    rows = {}
    writer = None

    def ask(task, msg, limit, effort='off', stream=False, **kwargs):
        nonlocal writer
        messages = [dict(role='user', content=msg)] if isinstance(msg, str) else msg
        payload = dict(model='r4-stock', messages=messages, max_tokens=limit, temperature=0,
                       reasoning_effort=effort, stream=stream, **kwargs)
        if stream:
            payload['stream_options'] = {'include_usage': True}
        msg, usage, finish, first, seconds = send(port, payload)
        content = msg.get('content') or ''
        if task in ('zh384', 'code768'):
            passed = None
        elif task == 'long_find':
            passed = content.strip() == 'JUN-3864' and finish == 'stop'
        else:
            passed = check(workdir, dict(task=task, output=content, finish=finish, tools=msg.get('tool_calls')))
        row = dict(task=task, prompt=usage['prompt_tokens'],
                   reused=(usage.get('prompt_tokens_details') or {}).get('cached_tokens'),
                   output=usage['completion_tokens'], ttft_s=None if first is None else round(first, 4),
                   seconds=round(seconds, 4), finish=finish, strict=passed,
                   body_sha256=hashlib.sha256(content.encode()).hexdigest())
        if writer is None:
            writer = csv.DictWriter(out, fieldnames=list(row))
            writer.writeheader()
        writer.writerow(row)
        out.flush()
        rows[task] = row
        print(f'{task:14} {seconds:7.2f} s   {finish:12}   strict={passed}', flush=True)
        return msg

    suite(ask, workdir)
    common = [g for g in groups.values() if 'colors' not in g]
    if any(t not in rows for g in common for t in g):
        raise RuntimeError('Missing tool or follow-up calls. No comparable total.')
    score = sum(all(rows[t]['strict'] for t in g) for g in common)
    total = sum(rows[t]['seconds'] for g in common for t in g)
    print(f'14 requests   {total:.2f} s   {score}/8 groups passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8095)
    parser.add_argument('--out', type=Path, default=Path('local-replay.csv'))
    opts = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp, opts.out.open('x', newline='', encoding='utf8') as out:
        run(opts.port, out, Path(temp))
