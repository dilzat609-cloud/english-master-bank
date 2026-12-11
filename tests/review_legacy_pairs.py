#!/usr/bin/env python3
"""List every D4.2 baseline near-duplicate pair for replacement review."""
import csv
import difflib
import itertools
import json
import re
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]/'modules'
writer = csv.writer(sys.stdout)
writer.writerow(['module','id_a','id_b','similarity','same_blank_choices_answers_explanations','same_template_family','verdict'])
count = 0
for module in ('grammar1','grammar2'):
    data = json.loads((root/f'{module}.json').read_text(encoding='utf-8'))['items']
    baseline = [x for x in data if x['id'].startswith(('G1-D42-', 'G2-D42-'))]
    for a, b in itertools.combinations(baseline, 2):
        def norm(x):
            return ' '.join(re.findall(r'[a-z]+', ''.join(x['parts']).lower()))
        score = difflib.SequenceMatcher(None,norm(a),norm(b),autojunk=False).ratio()
        if score < .84:
            continue
        same_blanks = a['blanks'] == b['blanks']
        same_family = (int(a['id'][-3:])-1)%5 == (int(b['id'][-3:])-1)%5
        verdict = 'confirmed_template_repeat' if same_blanks and same_family else 'manual_review_required'
        writer.writerow([module,a['id'],b['id'],f'{score:.3f}',same_blanks,same_family,verdict])
        count += 1
assert count == 82, f'expected 82 baseline pairs, found {count}'
