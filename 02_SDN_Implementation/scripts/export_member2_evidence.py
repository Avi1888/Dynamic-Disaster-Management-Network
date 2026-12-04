"""Flatten recorded probe metrics to CSV; never substitute missing values."""
import argparse
import csv
import json
from pathlib import Path

METRIC_WORDS = ('throughput','mbps','loss','latency','rtt','utilization','duration','elapsed','recovery','convergence','route_calculation','queue_error','counter_delta','algorithm','status','rerouted','zero_loss')

def flatten(value, path=''):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from flatten(item, f'{path}.{key}' if path else str(key))
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from flatten(item, f'{path}[{i}]')
    elif value is not None and isinstance(value, (str, int, float, bool)):
        if any(word in path.lower() for word in METRIC_WORDS):
            yield path, value

def export(root, target):
    paths = sorted(root.rglob('*results.json'))
    target.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with target.open('w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['evidence_file','metric_path','recorded_value'])
        for p in paths:
            with p.open(encoding='utf-8') as source: data=json.load(source)
            for name, value in flatten(data):
                writer.writerow([str(p.relative_to(root)), name, value]); count+=1
    return count

if __name__ == '__main__':
    p=argparse.ArgumentParser(); p.add_argument('--root',type=Path,default=Path('evidence/phase9')); p.add_argument('--out',type=Path,default=Path('experiments/results/recorded_metrics.csv')); a=p.parse_args()
    print('Exported',export(a.root,a.out),'recorded fields to',a.out)
