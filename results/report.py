"""Recompute the public comparison using only the standard library."""
from pathlib import Path
import csv
import json
import statistics
from grade import groups

root = Path(__file__).resolve().parent
core = {name: tasks for name, tasks in groups.items() if 'colors' not in tasks}
tasks = [t for g in core.values() for t in g]
engines = ('Native', 'R4')


def rows(filename):
    with (root / filename).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def load():
    data = rows('paired.csv')
    samples = rows('memory.csv')
    sessions = json.loads((root / 'sessions.json').read_text(encoding='utf8'))
    assert len(data) == 38 and len(set(tasks)) == 14
    assert sessions['R4']['server_sha256'] == sessions['Native']['server_sha256']
    assert sessions['R4']['profile_sha256'] == sessions['Native']['profile_sha256']
    results = {}
    for engine in engines:
        by = {r['task']: r for r in data if r['engine'] == engine}
        assert set(by) == set(tasks + ['math', 'colors', 'zh384', 'code768', 'long_find'])
        for r in by.values():
            assert int(r['fresh']) + int(r['reuse']) == int(r['prompt'])
            assert int(r['accepted']) <= int(r['proposed'])
        results[engine] = by
    return results, samples, sessions


def metric(by, subset):
    batch = [by[t] for t in subset]
    def total(k):
        return sum(float(r[k]) for r in batch)
    return dict(seconds=total('seconds'), pp=total('fresh')*1000/total('prefill_ms'),
                decode=total('output')*1000/total('decode_ms'), output=int(total('output')),
                fresh=int(total('fresh')), prefill_s=total('prefill_ms')/1000,
                decode_s=total('decode_ms')/1000, accepted=int(total('accepted')),
                proposed=int(total('proposed')))


def summary(by):
    first = [float(by[t]['ttft_s']) for t in tasks if by[t]['ttft_s']]
    assert len(first) == 7
    failed = [g for g, subset in core.items() if not all(by[t]['strict']=='True' for t in subset)]
    return dict(**metric(by, tasks), ttft=statistics.median(first), score=8-len(failed), failed=failed)


def footprint(samples, engine):
    data = [s for s in samples if s['engine'] == engine]
    peaks = {k: max(int(r[k+'_bytes']) for r in data)/2**30 for k in ('ws','dedicated','shared')}
    return dict(**peaks, min_available=min(int(r['available_mib']) for r in data)/1024, samples=len(data))


def main():
    results, samples, sessions = load()
    for name in engines:
        print(name, 'ready (s)', sessions[name]['ready_s'])
        print('14 calls', summary(results[name]))
        print('Memory (GiB)', footprint(samples, name))
    print('Batch              Old (s)   R4 (s)    Time saved    PP tok/s         Decode tok/s')
    batches = {'all':tasks, **core, 'vision':['colors'], 'zh384':['zh384'], 'code768':['code768'],
               'find':['find'], 'restore':['restore'], 'long_find':['long_find']}
    for k, subset in batches.items():
        a,b = [metric(results[e], subset) for e in engines]
        print(f"{k:17}  {a['seconds']:7.3f}  {b['seconds']:7.3f}  {1-b['seconds']/a['seconds']:+9.1%}  "
              f"{a['pp']:7.2f}→{b['pp']:7.2f}  {a['decode']:7.2f}→{b['decode']:7.2f}")


if __name__ == '__main__':
    main()
