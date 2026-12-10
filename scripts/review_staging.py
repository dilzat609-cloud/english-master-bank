#!/usr/bin/env python3
"""
英语提分中心 V3.3 七模块待审核队列管理脚本
用法：
  python3 scripts/review_staging.py --list
  python3 scripts/review_staging.py --approve vocab WD-R-101,WD-R-102
  python3 scripts/review_staging.py --reject vocab WD-R-103
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STAGING_DIR = ROOT / 'staging'
sys.path.insert(0, str(ROOT))
import validate_bank as vb


def load_stage(mod_name: str) -> tuple[Path, list]:
    p = STAGING_DIR / f'{mod_name}.json'
    if not p.exists():
        return p, []
    raw = json.loads(p.read_text(encoding='utf-8'))
    return p, (raw if isinstance(raw, list) else raw.get('items', []))


def list_pending():
    total = 0
    for mod in vb.MODULE_FILES:
        _, items = load_stage(mod)
        pending = [it for it in items if isinstance(it, dict) and it.get('reviewed') is not True]
        if pending:
            print(f"\n[{mod}] 待审核 {len(pending)} 条：")
            for it in pending:
                preview = it.get('word') or it.get('phrase') or it.get('title') or it.get('question') or ''
                print(f"  - {it.get('id')}: {preview[:50]}")
                total += 1
    if total == 0:
        print("当前7个模块 staging/ 中暂无待审核条目。")


def approve_items(mod: str, ids: list[str]):
    if mod not in vb.MODULE_FILES:
        raise SystemExit(f"未知模块: {mod}")
    p, items = load_stage(mod)
    target_set = set(ids)
    mod_data = json.loads((ROOT / vb.MODULE_FILES[mod]).read_text(encoding='utf-8'))
    seen_ids = set(vb.BUILTIN_IDS) | {it.get('id') for it in mod_data['items']}
    seen_fps = set(vb.BUILTIN_FPS)

    changed = 0
    for it in items:
        if it.get('id') in target_set:
            probe = dict(mod_data, items=[dict(it, reviewed=True)])
            vb.validate_module(mod, probe, set(seen_ids), set(seen_fps))
            it['reviewed'] = True
            changed += 1
            print(f"[APPROVED] {mod} {it.get('id')} 已通过单条结构与去重校验并标记 reviewed=true")

    if changed:
        p.write_text(json.dumps({'items': items}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    else:
        print(f"[WARN] 未在 staging/{mod}.json 中找到匹配 ID: {ids}")


def reject_items(mod: str, ids: list[str]):
    if mod not in vb.MODULE_FILES:
        raise SystemExit(f"未知模块: {mod}")
    p, items = load_stage(mod)
    target_set = set(ids)
    kept = [it for it in items if it.get('id') not in target_set]
    removed = len(items) - len(kept)
    p.write_text(json.dumps({'items': kept}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"[REJECTED] 已从 staging/{mod}.json 移除 {removed} 条候选")


def main():
    parser = argparse.ArgumentParser(description='7模块待审核队列管理工具')
    parser.add_argument('--list', action='store_true', help='列出所有未审核条目')
    parser.add_argument('--approve', nargs=2, metavar=('MODULE', 'IDS'), help='校验并批准条目（逗号分隔ID）')
    parser.add_argument('--reject', nargs=2, metavar=('MODULE', 'IDS'), help='驳回并删除条目（逗号分隔ID）')
    args = parser.parse_args()

    if args.list:
        list_pending()
    elif args.approve:
        approve_items(args.approve[0], [x.strip() for x in args.approve[1].split(',') if x.strip()])
    elif args.reject:
        reject_items(args.reject[0], [x.strip() for x in args.reject[1].split(',') if x.strip()])
    else:
        parser.print_help()


if __name__ == '__main__':
    main()
