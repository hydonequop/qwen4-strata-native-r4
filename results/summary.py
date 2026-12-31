"""Summarize the shared requests without loading a model."""
import csv
from pathlib import Path
from grade import groups

common = [tasks for tasks in groups.values() if 'colors' not in tasks]
with Path(__file__).with_name('requests.csv').open(encoding='utf-8-sig') as source:
    data = list(csv.DictReader(source))
for run in ['desk-r3','desk-stock','guard-repeat','agent-stock','static-agent','host-check','host-repeat']:
    rows = {r['task']:r for r in data if r['run']==run}
    score = sum(all(rows[t]['strict']=='True' for t in tasks) for tasks in common)
    total = sum(float(rows[t]['seconds']) for tasks in common for t in tasks)
    print(f'{run:16} {score}/{len(common)}  {total:.4f} s')
