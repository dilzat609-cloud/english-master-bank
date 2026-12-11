#!/usr/bin/env python3
"""Fail closed for new E2.1 inventory, while preserving the D4.2 baseline."""
import difflib
import itertools
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = {
    'vocab': ('WD-R-', 100), 'collocations': ('CL-R-', 60),
    'readings': ('RD-R-', 25), 'fills': ('FL-R-', 25),
    'grammar1': ('G1-D42-', 25), 'grammar2': ('G2-D42-', 25),
    'daily_grammar': ('DG-R-', 45),
}
LONG_FORM = {'readings', 'fills', 'grammar1', 'grammar2'}


def baseline(module, item_id):
    prefix, limit = BASELINE[module]
    suffix = item_id[len(prefix):] if item_id.startswith(prefix) else ''
    return suffix.isdigit() and 1 <= int(suffix) <= limit


def body(module, item):
    return item.get('passage', '') if module == 'readings' else ''.join(item.get('parts', []))


def norm(text):
    return ' '.join(re.findall(r'[a-z]+', text.lower()))


def check():
    total_new = 0
    for module in BASELINE:
        items = json.loads((ROOT/'modules'/f'{module}.json').read_text(encoding='utf-8'))['items']
        fresh = [x for x in items if not baseline(module, x['id'])]
        total_new += len(fresh)
        for x in fresh:
            source = x.get('source')
            assert isinstance(source, dict), f"{x['id']}: 缺少来源与权利元数据"
            assert source.get('kind') in ('original', 'licensed'), f"{x['id']}: 未知来源类型"
            assert source.get('basis') and source.get('rights'), f"{x['id']}: 缺少来源依据或权利状态"
            if source['kind'] == 'licensed':
                assert source.get('permission'), f"{x['id']}: 缺少公开转载授权凭证"
            assert x.get('reviewed') is True, f"{x['id']}: 未审核"
        if module not in LONG_FORM:
            continue
        normalized = [(x, norm(body(module, x))) for x in items]
        for (a, text_a), (b, text_b) in itertools.combinations(normalized, 2):
            if baseline(module, a['id']) and baseline(module, b['id']):
                continue  # Existing D4.2 pairs remain documented editorial debt.
            if len(text_a) < 100 or len(text_b) < 100:
                continue
            score = difflib.SequenceMatcher(None, text_a, text_b, autojunk=False).ratio()
            assert score < .84, f"{module}: {a['id']} 与 {b['id']} 近似重复 ({score:.3f})"
    print(f'[PASS] E2.1 新内容准入：{total_new} 项来源/权利/审核标记通过，新增长篇无近似重复')


if __name__ == '__main__':
    check()
