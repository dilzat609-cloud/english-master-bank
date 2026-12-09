#!/usr/bin/env python3
"""
英语提分中心 V3.3-C 远程题库校验与清单生成工具
用法：python3 validate_bank.py
"""
import hashlib
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODULES_DIR = ROOT / 'modules'
MANIFEST_PATH = ROOT / 'manifest.json'

ALLOWED_DIFFICULTY = {'基础', '中考', '拔高'}
MODULE_FILES = {
    'vocab': 'modules/vocab.json',
    'collocations': 'modules/collocations.json',
    'readings': 'modules/readings.json',
    'fills': 'modules/fills.json',
    'grammar1': 'modules/grammar1.json',
    'grammar2': 'modules/grammar2.json',
    'daily_grammar': 'modules/daily_grammar.json',
}

def norm_text(s):
    return ' '.join(str(s or '').lower().split())

def validate_module(mod_name, data, seen_ids, seen_fingerprints):
    assert isinstance(data, dict), f"{mod_name}: 根节点必须为对象"
    assert data.get('schemaVersion') == 1, f"{mod_name}: schemaVersion 必须为 1"
    assert isinstance(data.get('minAppVersion'), str) and data['minAppVersion'].strip(), f"{mod_name}: 缺少 minAppVersion"
    assert data.get('module') == mod_name, f"{mod_name}: module 字段不匹配"
    assert isinstance(data.get('version'), str) and data['version'].strip(), f"{mod_name}: 缺少 version"
    items = data.get('items')
    assert isinstance(items, list) and len(items) > 0, f"{mod_name}: items 必须为非空数组"

    for idx, item in enumerate(items):
        prefix = f"{mod_name}[{idx}]"
        assert isinstance(item, dict), f"{prefix}: 题目必须为对象"
        item_id = item.get('id')
        assert isinstance(item_id, str) and item_id.strip(), f"{prefix}: 缺少唯一 id"
        assert item_id not in seen_ids, f"{prefix}: 重复 id -> {item_id}"
        seen_ids.add(item_id)

        assert item.get('reviewed') is True, f"{prefix} ({item_id}): 未通过人工审核 (reviewed !== true)"
        assert item.get('difficulty') in ALLOWED_DIFFICULTY, f"{prefix} ({item_id}): difficulty 非法"
        assert isinstance(item.get('knowledgePoint'), str) and item['knowledgePoint'].strip(), f"{prefix} ({item_id}): 缺少 knowledgePoint"

        fp = ''
        if mod_name == 'vocab':
            assert isinstance(item.get('word'), str) and item['word'].strip(), f"{prefix}: 缺少 word"
            assert isinstance(item.get('meaning'), str) and item['meaning'].strip(), f"{prefix}: 缺少 meaning"
            assert isinstance(item.get('example'), str) and item['example'].strip(), f"{prefix}: 缺少 example"
            assert isinstance(item.get('exampleZh'), str) and item['exampleZh'].strip(), f"{prefix}: 缺少 exampleZh"
            fp = 'vocab:' + norm_text(item['word'])
        elif mod_name == 'collocations':
            assert isinstance(item.get('phrase'), str) and item['phrase'].strip(), f"{prefix}: 缺少 phrase"
            assert isinstance(item.get('meaning'), str) and item['meaning'].strip(), f"{prefix}: 缺少 meaning"
            assert isinstance(item.get('example'), str) and item['example'].strip(), f"{prefix}: 缺少 example"
            fp = 'colloc:' + norm_text(item['phrase'])
        elif mod_name == 'readings':
            assert isinstance(item.get('title'), str) and item['title'].strip(), f"{prefix}: 缺少 title"
            assert isinstance(item.get('passage'), str) and len(item['passage'].strip()) > 30, f"{prefix}: passage 不完整"
            assert isinstance(item.get('zh'), str) and item['zh'].strip(), f"{prefix}: 缺少中文译文 zh"
            qs = item.get('qs')
            assert isinstance(qs, list) and len(qs) >= 1, f"{prefix}: 缺少题目 qs"
            for qi, q in enumerate(qs):
                assert isinstance(q.get('q'), str) and q['q'].strip(), f"{prefix}.qs[{qi}]: 缺少题干"
                ch = q.get('choices')
                ans = q.get('answer')
                assert isinstance(ch, list) and len(ch) >= 2, f"{prefix}.qs[{qi}]: 选项不足"
                assert isinstance(ans, int) and 0 <= ans < len(ch), f"{prefix}.qs[{qi}]: answer 越界"
                assert isinstance(q.get('why'), str) and q['why'].strip(), f"{prefix}.qs[{qi}]: 缺少解析 why"
            fp = 'reading:' + norm_text(item['passage'])
        elif mod_name == 'fills':
            parts = item.get('parts')
            answers = item.get('answers')
            bank = item.get('bank')
            why = item.get('why')
            assert isinstance(parts, list) and isinstance(answers, list), f"{prefix}: 缺少 parts 或 answers"
            assert len(parts) == len(answers) + 1, f"{prefix}: parts 与 answers 数量不匹配"
            assert isinstance(bank, list) and all(a in bank for a in answers), f"{prefix}: 词库 bank 未包含全部答案"
            assert isinstance(why, list) and len(why) == len(answers) and all(isinstance(w, str) and w.strip() for w in why), f"{prefix}: why 解析数量或内容缺失"
            assert isinstance(item.get('zh'), str) and item['zh'].strip(), f"{prefix}: 缺少中文译文 zh"
            fp = 'fill:' + norm_text(''.join(parts))
        elif mod_name in ('grammar1', 'grammar2'):
            parts = item.get('parts')
            blanks = item.get('blanks')
            assert isinstance(parts, list) and isinstance(blanks, list), f"{prefix}: 缺少 parts 或 blanks"
            assert len(parts) == len(blanks) + 1, f"{prefix}: parts 与 blanks 数量不匹配"
            for bi, b in enumerate(blanks):
                assert isinstance(b, list) and len(b) == 4, f"{prefix}.blanks[{bi}]: 格式应为 [提示, 选项数组, 答案索引, 解析]"
                assert isinstance(b[1], list) and len(b[1]) >= 2, f"{prefix}.blanks[{bi}]: 选项不足"
                assert isinstance(b[2], int) and 0 <= b[2] < len(b[1]), f"{prefix}.blanks[{bi}]: 答案索引越界"
                assert isinstance(b[3], str) and b[3].strip(), f"{prefix}.blanks[{bi}]: 缺少解析"
            assert isinstance(item.get('zh'), str) and item['zh'].strip(), f"{prefix}: 缺少中文译文 zh"
            fp = f'{mod_name}:' + norm_text(''.join(parts))
        elif mod_name == 'daily_grammar':
            for k in ('topic', 'rule', 'example', 'exampleZh', 'tip', 'question', 'why'):
                assert isinstance(item.get(k), str) and item[k].strip(), f"{prefix}: 缺少 {k}"
            ch = item.get('choices')
            ans = item.get('answer')
            assert isinstance(ch, list) and len(ch) >= 2, f"{prefix}: 选项不足"
            assert isinstance(ans, int) and 0 <= ans < len(ch), f"{prefix}: answer 越界"
            fp = 'dg:' + norm_text(item['question'])

        assert fp not in seen_fingerprints, f"{prefix} ({item_id}): 检测到重复内容（仅修改ID的重复题）"
        seen_fingerprints.add(fp)

def main():
    seen_ids = set()
    seen_fingerprints = set()
    bj_tz = timezone(timedelta(hours=8))
    now_iso = datetime.now(bj_tz).strftime('%Y-%m-%dT%H:%M:%S+08:00')
    today_tag = datetime.now(bj_tz).strftime('%Y.%m.%d')

    manifest_modules = {}
    for mod_name, rel_path in MODULE_FILES.items():
        file_path = ROOT / rel_path
        raw = file_path.read_text(encoding='utf-8')
        data = json.loads(raw)
        validate_module(mod_name, data, seen_ids, seen_fingerprints)
        sha256 = hashlib.sha256(raw.encode('utf-8')).hexdigest()
        manifest_modules[mod_name] = {
            'version': data['version'],
            'url': rel_path,
            'count': len(data['items']),
            'sha256': sha256
        }

    manifest = {
        'schemaVersion': 1,
        'bankVersion': today_tag + '.1',
        'updatedAt': now_iso,
        'minAppVersion': '3.2',
        'notes': '初三及新疆中考英语远程增量测试题库（已审核）',
        'modules': manifest_modules
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"[PASS] 全部 {len(manifest_modules)} 个模块校验通过（共 {len(seen_ids)} 条已审核题目），已生成 {MANIFEST_PATH.name}")

if __name__ == '__main__':
    main()
