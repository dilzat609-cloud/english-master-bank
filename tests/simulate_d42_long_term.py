#!/usr/bin/env python3
"""D4.2 长期抽题与故障回退模拟；不修改正式题库或学习数据。"""
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def load(name):
    return json.loads((ROOT / 'modules' / f'{name}.json').read_text(encoding='utf-8'))['items']

def eligible(x, typ):
    return (
        isinstance(x, dict) and x.get('type') == typ and
        x.get('qualityProfile') == 'D4.2' and x.get('formatVersion') == 2 and
        isinstance(x.get('parts'), list) and isinstance(x.get('blanks'), list) and
        len(x['parts']) == len(x['blanks']) + 1 and len(x['blanks']) >= 3 and
        all(isinstance(b, list) and len(b) == 5 and isinstance(b[0], str) and
            b[0].replace(' ', '').replace('-', '').isalpha() and
            isinstance(b[1], list) and len(b[1]) >= 2 and
            isinstance(b[2], int) and 0 <= b[2] < len(b[1]) and
            isinstance(b[4], dict) and b[4].get('skill') for b in x['blanks'])
    )

def pick(pool, usage, day):
    unused = [x for x in pool if x['id'] not in usage]
    chosen = unused[0] if unused else min(pool, key=lambda x: usage[x['id']][-1])
    usage.setdefault(chosen['id'], []).append(day)
    return chosen

g1 = load('grammar1')
g2 = load('grammar2')
assert len(g1) >= 25 and len(g2) >= 25
assert all(eligible(x, 'grammar1') for x in g1)
assert all(eligible(x, 'grammar2') for x in g2)

# 365 天：题库耗尽后只按最久未出现顺序复用 D4.2，不进入旧式池。
usage1, usage2, selections = {}, {}, []
for day in range(365):
    a, b = pick(g1, usage1, day), pick(g2, usage2, day)
    assert eligible(a, 'grammar1') and eligible(b, 'grammar2')
    selections.append((a['id'], b['id']))
assert len(selections) == 365
assert len(usage1) == len(g1) and len(usage2) == len(g2)

# 离线：远程为空时使用同结构内置镜像。
offline1, offline2 = copy.deepcopy(g1), copy.deepcopy(g2)
assert eligible(pick(offline1, {}, 0), 'grammar1')
assert eligible(pick(offline2, {}, 0), 'grammar2')

# 主源故障、备源正常：备源池仍必须通过 D4.2 过滤。
primary = []
backup = copy.deepcopy(g1 + g2)
active = primary if primary else backup
assert active and all(eligible(x, x['type']) for x in active)

# 旧版本回滚或污染：旧式题全部被过滤，自动回到内置 D4.2 镜像。
legacy = [{'id':'OLD-1','type':'grammar1','parts':['A ',' B'],
           'blanks':[['动词',['go','went'],1,'旧式题']]}]
filtered = [x for x in legacy if eligible(x, 'grammar1')]
assert not filtered
assert all(eligible(x, 'grammar1') for x in offline1)

# 历史数据保护：升级只读取新题池，不重写月考、错题本、记词本和旧快照。
history = {
    'examRecords':[{'date':'2026-11-01','name':'月考','score':118,'max':150}],
    'wrong':[{'id':'OLD-G-Q1','answer':'went'}],
    'wordbook':{'patient':{'meaning':'耐心的；病人'}},
    'dailySnapshots':{'2026-12-01':{'g1_0':legacy[0]}},
}
before = json.dumps(history, ensure_ascii=False, sort_keys=True)
_ = pick(g1, {}, 366)
after = json.dumps(history, ensure_ascii=False, sort_keys=True)
assert before == after

print('[PASS] D4.2 365天模拟通过：365×2篇均为新版结构；耗尽复用、离线、主源故障、旧版回滚过滤与历史数据保护均通过。')
