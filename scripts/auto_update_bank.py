#!/usr/bin/env python3
"""
英语提分中心 V3.3.1-D4.2 免费可持续7模块自动更新与扩充脚本
功能：
  1. --fetch-candidates：突破固定50词限制，按日期轮换20大中考主题调用免费免密钥 Datamuse + FreeDictionaryAPI + MyMemory
     动态抓取词汇（vocab）与高频动词搭配（collocations），以 reviewed: false 写入 staging/。
  2. --scaffold <module|all>：为 readings / fills / grammar1 / grammar2 / daily_grammar 生成带自动递增ID与审核清单的
     待审核模板（reviewed: false）至 staging/<module>.json，支持7大模块持续扩充。
  3. 默认执行原子合并：遍历全部7个模块 staging/*.json，仅合并 reviewed === true 且通过全量跨模块校验的条目；
     所有未审核（reviewed !== true）及校验未通过条目完整保留在 staging/，先全量预校验再落盘，版本号严格单调递增。
"""
import argparse
import copy
import hashlib
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STAGING_DIR = ROOT / 'staging'
MANIFEST_PATH = ROOT / 'manifest.json'

sys.path.insert(0, str(ROOT))
import validate_bank as vb

ZHONGKAO_TOPICS = [
    'school', 'travel', 'science', 'nature', 'health',
    'culture', 'environment', 'technology', 'family', 'hobby',
    'history', 'society', 'future', 'reading', 'sports',
    'weather', 'food', 'art', 'music', 'safety'
]

CORE_COLLOC_VERBS = [
    'make', 'take', 'keep', 'put', 'turn',
    'look', 'get', 'give', 'come', 'go',
    'set', 'break', 'bring', 'carry', 'check'
]

FALLBACK_VOCAB_POOL = [
    'achieve', 'ambition', 'announce', 'apologize', 'approach', 'attitude',
    'aware', 'behaviour', 'biology', 'bother', 'branch', 'brighten', 'broad',
    'budget', 'calm', 'campaign', 'capture', 'career', 'caution', 'century',
    'ceremony', 'challenge', 'champion', 'chapter', 'character', 'charity',
    'cheerful', 'climate', 'collect', 'combine', 'command', 'comment',
    'commit', 'community', 'companion', 'compete', 'complete', 'complex',
    'concern', 'conclude', 'condition', 'confident', 'connect', 'consider'
]

MODULE_ID_PREFIX = {
    'vocab': 'WD-R-',
    'collocations': 'CL-R-',
    'readings': 'RD-R-',
    'fills': 'FL-R-',
    'grammar1': 'G1-R-',
    'grammar2': 'G2-R-',
    'daily_grammar': 'DG-R-',
}


def parse_ver(ver_str: str) -> tuple:
    parts = []
    for p in str(ver_str or '').split('.'):
        try:
            parts.append(int(p))
        except ValueError:
            parts.append(0)
    while len(parts) < 4:
        parts.append(0)
    return tuple(parts[:4])


def next_monotonic_version(existing_versions: list, today_tag: str) -> str:
    """保证版本号按整数元组严格单调递增，不受跨日/时区边界或两位序号影响。"""
    today_tuple = parse_ver(today_tag + '.0')[:3]
    valid_tuples = [parse_ver(v) for v in existing_versions if v]
    max_tuple = max(valid_tuples) if valid_tuples else (0, 0, 0, 0)
    if today_tuple > max_tuple[:3]:
        return f"{today_tag}.1"
    base_tag = f"{max_tuple[0]:04d}.{max_tuple[1]:02d}.{max_tuple[2]:02d}"
    return f"{base_tag}.{max_tuple[3] + 1}"


def item_fingerprint(mod_name: str, item: dict) -> str:
    if mod_name == 'vocab':
        return 'vocab:' + vb.norm_text(item.get('word', ''))
    if mod_name == 'collocations':
        return 'colloc:' + vb.norm_text(item.get('phrase', ''))
    if mod_name == 'readings':
        return 'reading:' + vb.norm_text(item.get('passage', ''))
    if mod_name == 'fills':
        return 'fill:' + vb.norm_text(''.join(item.get('parts') or []))
    if mod_name in ('grammar1', 'grammar2'):
        return f'{mod_name}:' + vb.norm_text(''.join(item.get('parts') or []))
    if mod_name == 'daily_grammar':
        return 'dg:' + vb.norm_text(item.get('question', ''))
    return ''


def load_stage_items(mod_name: str) -> tuple[Path, list]:
    STAGING_DIR.mkdir(parents=True, exist_ok=True)
    stage_path = STAGING_DIR / f'{mod_name}.json'
    if not stage_path.exists():
        return stage_path, []
    raw = json.loads(stage_path.read_text(encoding='utf-8'))
    return stage_path, (raw if isinstance(raw, list) else raw.get('items', []))


def next_module_id(mod_name: str, existing_ids: set) -> str:
    prefix = MODULE_ID_PREFIX[mod_name]
    max_num = 0
    for iid in existing_ids:
        if isinstance(iid, str) and iid.startswith(prefix):
            tail = iid[len(prefix):]
            if tail.isdigit():
                max_num = max(max_num, int(tail))
    seq = max_num + 1
    while f"{prefix}{seq:03d}" in existing_ids:
        seq += 1
    return f"{prefix}{seq:03d}"


def collect_global_sets(working_modules: dict) -> tuple[set, set]:
    g_ids = set(vb.BUILTIN_IDS)
    g_fps = set(vb.BUILTIN_FPS)
    for mod_name, data in working_modules.items():
        for it in data.get('items', []):
            g_ids.add(str(it.get('id') or '').strip())
            fp = item_fingerprint(mod_name, it)
            if fp:
                g_fps.add(fp)
    return g_ids, g_fps


def http_get_json(url: str, timeout: int = 8):
    req = urllib.request.Request(url, headers={'User-Agent': 'EnglishMasterBankBot/3.3'})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode('utf-8'))


def translate_zh(text: str) -> str:
    url = f"https://api.mymemory.translated.net/get?q={urllib.parse.quote(text)}&langpair=en|zh-CN"
    data = http_get_json(url, timeout=8)
    return str(data.get('responseData', {}).get('translatedText') or '').strip()


def discover_dynamic_words(day_index: int) -> list[str]:
    """通过免费免密钥 Datamuse 主题词频 API + 随机词 API 动态获取无限候选词，避免固定50词上限。"""
    words = []
    topic = ZHONGKAO_TOPICS[day_index % len(ZHONGKAO_TOPICS)]
    next_topic = ZHONGKAO_TOPICS[(day_index + 7) % len(ZHONGKAO_TOPICS)]
    for tp in (topic, next_topic):
        try:
            url = f"https://api.datamuse.com/words?topics={urllib.parse.quote(tp)}&md=fp&max=60"
            rows = http_get_json(url, timeout=8)
            for r in rows:
                w = str(r.get('word', '')).lower().strip()
                if not re.fullmatch(r'[a-z]{4,12}', w):
                    continue
                freq = 0.0
                for tag in r.get('tags', []):
                    if isinstance(tag, str) and tag.startswith('f:'):
                        try:
                            freq = float(tag[2:])
                        except ValueError:
                            pass
                if freq >= 6.0 and w not in words:
                    words.append(w)
        except Exception as exc:
            print(f"[WARN] Datamuse 主题 {tp} 获取跳过: {exc}")

    if len(words) < 15:
        try:
            rand_words = http_get_json("https://random-word-api.herokuapp.com/word?number=20", timeout=6)
            for w in rand_words:
                wl = str(w).lower().strip()
                if re.fullmatch(r'[a-z]{4,11}', wl) and wl not in words:
                    words.append(wl)
        except Exception as exc:
            print(f"[WARN] RandomWordAPI 获取跳过: {exc}")

    for w in FALLBACK_VOCAB_POOL:
        if w not in words:
            words.append(w)
    return words


def fetch_vocab_candidates(limit: int, day_index: int) -> int:
    vocab_data = json.loads((ROOT / vb.MODULE_FILES['vocab']).read_text(encoding='utf-8'))
    stage_path, stage_items = load_stage_items('vocab')

    existing_ids = set(vb.BUILTIN_IDS)
    existing_fps = set(vb.BUILTIN_FPS)
    for it in vocab_data['items'] + stage_items:
        existing_ids.add(str(it.get('id') or '').strip())
        fp = item_fingerprint('vocab', it)
        if fp:
            existing_fps.add(fp)

    added = 0
    for word in discover_dynamic_words(day_index):
        if added >= limit:
            break
        fp = 'vocab:' + vb.norm_text(word)
        if fp in existing_fps:
            continue
        try:
            entries = http_get_json(f"https://api.dictionaryapi.dev/api/v2/entries/en/{urllib.parse.quote(word)}", timeout=8)
            meaning_obj = entries[0]['meanings'][0]
            pos_raw = meaning_obj.get('partOfSpeech', 'noun')
            pos_map = {'noun': 'n.', 'verb': 'v.', 'adjective': 'adj.', 'adverb': 'adv.', 'preposition': 'prep.'}
            pos = pos_map.get(pos_raw, pos_raw[:4] + '.')
            defn = meaning_obj['definitions'][0]
            ex = defn.get('example') or f"Students can use the word '{word}' naturally in Grade 9 writing."
            zh_meaning = translate_zh(word) or defn.get('definition', '')
            zh_ex = translate_zh(ex) or '（待人工校对译文）'
            new_id = next_module_id('vocab', existing_ids)

            stage_items.append({
                'id': new_id,
                'type': 'vocab',
                'word': word,
                'pos': pos,
                'meaning': zh_meaning,
                'example': ex,
                'exampleZh': zh_ex,
                'difficulty': '中考',
                'knowledgePoint': f'动态词库候选（主题：{ZHONGKAO_TOPICS[day_index % len(ZHONGKAO_TOPICS)]}，待审核）',
                'reviewed': False,
            })
            existing_ids.add(new_id)
            existing_fps.add(fp)
            added += 1
        except Exception as exc:
            print(f"[WARN] 抓取候选词 {word} 跳过: {exc}")
            continue

    if added > 0:
        stage_path.write_text(json.dumps({'items': stage_items}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(f"[FETCHED] vocab 新增 {added} 条候选至 staging/vocab.json（reviewed: false）")
    return added


def fetch_colloc_candidates(limit: int, day_index: int) -> int:
    colloc_data = json.loads((ROOT / vb.MODULE_FILES['collocations']).read_text(encoding='utf-8'))
    stage_path, stage_items = load_stage_items('collocations')

    existing_ids = set(vb.BUILTIN_IDS)
    existing_fps = set(vb.BUILTIN_FPS)
    for it in colloc_data['items'] + stage_items:
        existing_ids.add(str(it.get('id') or '').strip())
        fp = item_fingerprint('collocations', it)
        if fp:
            existing_fps.add(fp)

    verb = CORE_COLLOC_VERBS[day_index % len(CORE_COLLOC_VERBS)]
    added = 0
    try:
        rows = http_get_json(f"https://api.datamuse.com/words?rel_bgb={urllib.parse.quote(verb)}&md=f&max=40", timeout=8)
        for r in rows:
            if added >= limit:
                break
            tail = str(r.get('word', '')).lower().strip()
            if not re.fullmatch(r'[a-z]{2,10}', tail):
                continue
            phrase = f"{verb} {tail}"
            fp = 'colloc:' + vb.norm_text(phrase)
            if fp in existing_fps:
                continue
            zh_meaning = translate_zh(phrase)
            if not zh_meaning:
                continue
            new_id = next_module_id('collocations', existing_ids)
            stage_items.append({
                'id': new_id,
                'type': 'collocation',
                'phrase': phrase,
                'meaning': zh_meaning,
                'example': f"Please remember to {phrase} when practising English.",
                'difficulty': '中考',
                'knowledgePoint': f'{verb} 高频搭配候选（待人工补全地道例句并审核）',
                'reviewed': False,
            })
            existing_ids.add(new_id)
            existing_fps.add(fp)
            added += 1
    except Exception as exc:
        print(f"[WARN] 动态获取短语搭配 {verb} 跳过: {exc}")

    if added > 0:
        stage_path.write_text(json.dumps({'items': stage_items}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(f"[FETCHED] collocations 新增 {added} 条候选至 staging/collocations.json（reviewed: false）")
    return added


def scaffold_module_templates(target: str) -> int:
    """为其余5个结构化模块生成可直接编辑审核的待审核草稿骨架（reviewed: false）。"""
    working_modules = {m: json.loads((ROOT / rel).read_text(encoding='utf-8')) for m, rel in vb.MODULE_FILES.items()}
    g_ids, _ = collect_global_sets(working_modules)
    targets = ['readings', 'fills', 'grammar1', 'grammar2', 'daily_grammar'] if target == 'all' else [target]
    created = 0
    for mod in targets:
        if mod not in MODULE_ID_PREFIX:
            continue
        stage_path, stage_items = load_stage_items(mod)
        for it in stage_items:
            g_ids.add(str(it.get('id') or '').strip())
        nid = next_module_id(mod, g_ids)
        tpl = None
        if mod == 'readings':
            tpl = {
                'id': nid, 'type': 'reading', 'title': '【待编写标题】',
                'passage': '【待编写不少于40词的初三/新疆中考难度英文短文】',
                'zh': '【待编写全文中文译文】',
                'difficulty': '中考', 'knowledgePoint': '阅读理解（待审核）',
                'qs': [{'q': '【题干】', 'choices': ['A', 'B', 'C', 'D'], 'answer': 0, 'why': '【解析】'}],
                'reviewed': False
            }
        elif mod == 'fills':
            tpl = {
                'id': nid, 'type': 'fill', 'title': '【待编写选词填空标题】',
                'parts': ['【第一段 ', ' 结尾。】'], 'answers': ['example'],
                'bank': ['example', 'option2', 'option3'], 'why': ['【第1空解析】'],
                'difficulty': '中考', 'knowledgePoint': '选词填空（待审核）',
                'zh': '【待编写全文中文译文】', 'reviewed': False
            }
        elif mod in ('grammar1', 'grammar2'):
            tpl = {
                'id': nid, 'type': mod, 'title': '【待编写 D4.2 语法填空标题】',
                'qualityProfile': 'D4.2', 'formatVersion': 2,
                'parts': ['【语境句首 ', ' 句中 ', ' 句中 ', ' 句中 ', ' 句尾。】'],
                'blanks': [
                    ['visit', ['visit', 'visited', 'visiting', 'has visited'], 1, '【结合时间标志解释动词时态】', {'skill': 'past_tense'}],
                    ['help', ['help', 'helping', 'to help', 'helped'], 2, '【解释不定式或动名词规则】', {'skill': 'infinitive'}],
                    ['careful', ['careful', 'carefully', 'care', 'more careful'], 1, '【解释词形变化及句法位置】', {'skill': 'word_formation'}],
                    ['share', ['share', 'shared', 'were shared', 'sharing'], 2, '【解释语态或时态】', {'skill': 'passive_voice'}]
                ],
                'difficulty': '中考', 'knowledgePoint': 'D4.2 原形提示·时态·非谓语·词形变化（待审核）',
                'zh': '【待编写全文中文译文】', 'reviewed': False
            }
        elif mod == 'daily_grammar':
            tpl = {
                'id': nid, 'type': 'daily_grammar', 'topic': '【语法专题】',
                'rule': '【核心规则】', 'example': '【例句】', 'exampleZh': '【例句译文】',
                'tip': '【中考易错点】', 'question': '【单选题目】',
                'difficulty': '中考', 'knowledgePoint': '每日语法（待审核）',
                'choices': ['A', 'B', 'C', 'D'], 'answer': 0, 'why': '【解析】',
                'reviewed': False
            }
        if tpl:
            stage_items.append(tpl)
            g_ids.add(nid)
            stage_path.write_text(json.dumps({'items': stage_items}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            created += 1
            print(f"[SCAFFOLD] 已生成 {mod} 待审核模板 {nid} -> staging/{mod}.json")
    return created


def atomic_merge_and_validate() -> bool:
    bj_tz = timezone(timedelta(hours=8))
    now_iso = datetime.now(bj_tz).strftime('%Y-%m-%dT%H:%M:%S+08:00')
    today_tag = datetime.now(bj_tz).strftime('%Y.%m.%d')

    working_modules = {m: json.loads((ROOT / rel).read_text(encoding='utf-8')) for m, rel in vb.MODULE_FILES.items()}
    global_ids, global_fps = collect_global_sets(working_modules)

    pending_writes_staging = {}
    changed_modules = set()
    cur_manifest = json.loads(MANIFEST_PATH.read_text(encoding='utf-8')) if MANIFEST_PATH.exists() else {}
    cur_bank_ver = cur_manifest.get('bankVersion', '')

    if STAGING_DIR.exists():
        for mod_name in vb.MODULE_FILES:
            stage_file = STAGING_DIR / f'{mod_name}.json'
            if not stage_file.exists():
                continue
            raw_stage = json.loads(stage_file.read_text(encoding='utf-8'))
            stage_items = raw_stage if isinstance(raw_stage, list) else raw_stage.get('items', [])
            if not stage_items:
                continue

            keep_in_staging = []
            merged_count = 0
            candidate_mod = copy.deepcopy(working_modules[mod_name])

            for it in stage_items:
                if not isinstance(it, dict) or it.get('reviewed') is not True:
                    keep_in_staging.append(it)
                    continue

                item_id = str(it.get('id') or '').strip()
                fp = item_fingerprint(mod_name, it)
                if not item_id or item_id in global_ids or (fp and fp in global_fps):
                    print(f"[SKIP] {mod_name} 重复或空 ID/内容（已跳过合并）: {item_id}")
                    continue

                probe = copy.deepcopy(candidate_mod)
                probe['items'] = [it]
                try:
                    vb.validate_module(mod_name, probe, set(global_ids), set(global_fps))
                except AssertionError as err:
                    print(f"[HOLD] {mod_name} {item_id} 校验未通过，保留在 staging 等待修正: {err}")
                    keep_in_staging.append(it)
                    continue

                candidate_mod['items'].append(it)
                global_ids.add(item_id)
                if fp:
                    global_fps.add(fp)
                merged_count += 1

            if merged_count > 0:
                candidate_mod['version'] = next_monotonic_version([candidate_mod.get('version', ''), cur_bank_ver], today_tag)
                candidate_mod['updatedAt'] = now_iso
                working_modules[mod_name] = candidate_mod
                changed_modules.add(mod_name)
                pending_writes_staging[stage_file] = keep_in_staging
                print(f"[READY] {mod_name}: 拟合并 {merged_count} 条，保留未审核 {len(keep_in_staging)} 条")

    if not changed_modules:
        print("[INFO] 暂存区无新的已审核通过条目，跳过改写并保持全量一致。")
        return False

    seen_ids = set(vb.BUILTIN_IDS)
    seen_fps = set(vb.BUILTIN_FPS)
    manifest_modules = {}
    serialized_modules = {}
    all_mod_versions = [cur_bank_ver]
    for mod_name, rel_path in vb.MODULE_FILES.items():
        data = working_modules[mod_name]
        vb.validate_module(mod_name, data, seen_ids, seen_fps)
        all_mod_versions.append(data.get('version', ''))
        raw_text = json.dumps(data, ensure_ascii=False, indent=2) + '\n'
        serialized_modules[ROOT / rel_path] = raw_text
        manifest_modules[mod_name] = {
            'version': data['version'],
            'url': rel_path,
            'count': len(data['items']),
            'sha256': hashlib.sha256(raw_text.encode('utf-8')).hexdigest(),
        }

    next_bank_ver = next_monotonic_version(all_mod_versions, today_tag)
    manifest = {
        'schemaVersion': 1,
        'bankVersion': next_bank_ver,
        'updatedAt': now_iso,
        'minAppVersion': '3.2',
        'notes': '初三及新疆中考英语远程增量题库（7模块全量校验已审核发布）',
        'modules': manifest_modules,
    }

    for path_obj, raw_text in serialized_modules.items():
        path_obj.write_text(raw_text, encoding='utf-8')
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for stage_file, keep_items in pending_writes_staging.items():
        stage_file.write_text(json.dumps({'items': keep_items}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    print(f"[COMMITTED] 已通过全量校验并更新 {len(changed_modules)} 个模块，manifest 版本升至 {next_bank_ver}")
    return True


def main():
    parser = argparse.ArgumentParser(description='英语提分中心 V3.3 7模块自动更新与扩充工具')
    parser.add_argument('--fetch-candidates', action='store_true', help='从免费公开API动态抓取词汇与短语候选至 staging/')
    parser.add_argument('--limit', type=int, default=3, help='每次抓取候选条目上限')
    parser.add_argument('--scaffold', type=str, default='', help='为指定模块或 all 生成待审核模板至 staging/')
    args = parser.parse_args()

    bj_tz = timezone(timedelta(hours=8))
    day_index = datetime.now(bj_tz).timetuple().tm_yday

    if args.fetch_candidates:
        fetch_vocab_candidates(limit=max(1, args.limit), day_index=day_index)
        fetch_colloc_candidates(limit=max(1, min(2, args.limit)), day_index=day_index)
        for mod in ('readings', 'fills', 'grammar1', 'grammar2', 'daily_grammar'):
            _, existing_stage = load_stage_items(mod)
            if not any(isinstance(x, dict) and x.get('reviewed') is not True for x in existing_stage):
                scaffold_module_templates(mod)
    if args.scaffold:
        scaffold_module_templates(args.scaffold)

    atomic_merge_and_validate()


if __name__ == '__main__':
    main()
