#!/usr/bin/env python3
"""將鼎 工作週報產生器

讀 LINE 每日清單網站的「歷史清單」（每週資料夾＋每日早晚快照），
算出每週完成、待辦、消失未打勾、拖延事項，輸出一頁手機好讀的 HTML。

用法：
  python3 build.py <清單網址 https://…/s/<token>> <輸出.html> [--notes-file notes.json] [--note 週次=一段話 ...]
只用 Python 標準函式庫。網址含私人代碼，不要寫進程式庫。
"""
import sys, re, json, html, difflib, urllib.request, datetime as dt
from collections import OrderedDict

def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'weekly-report'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode('utf-8')

def strip(s):
    return html.unescape(re.sub(r'<[^>]+>', '', s)).strip()

def norm(s):
    s = re.sub(r'^👤\S*\s*', '', s)
    return re.sub(r'[\s，、：:（）()「」\-–]', '', s)

# ---------- 讀主頁的歷史清單 ----------
def parse_weeks(page, base):
    weeks = []
    hist = page[page.find('class="hist"'):]
    for m in re.finditer(r'<details class="week"><summary>(.*?)</summary>(.*?)</p></details>', hist, re.S):
        title = strip(m.group(1)).replace('📁', '').strip()
        body = m.group(2)
        n = re.search(r'第(\d+)週', title)
        rng = re.search(r'(\d+)/(\d+)[–-](\d+)/(\d+)', title)
        done = [strip(x).lstrip('✅').strip() for x in re.findall(r'<li class="done">(.*?)</li>', body, re.S)]
        snaps = [(int(i), strip(lbl)) for i, lbl in re.findall(r'<a href="[^"]*/(\d+)\?h=1">(.*?)</a>', body)]
        snaps.sort()
        weeks.append({'n': int(n.group(1)), 'title': title, 'rng': [int(x) for x in rng.groups()],
                      'done': done, 'snaps': snaps})
    weeks.sort(key=lambda w: w['n'])
    return weeks

# ---------- 讀一張快照 ----------
def parse_snap(s):
    todo = s[:s.find('class="hist"')]
    items = OrderedDict()
    for m in re.finditer(r'<li( class="[^"]*")?><label><input type="checkbox"[^>]*data-t="([^"]*)"[^>]*>([^<]*)', todo):
        cls = m.group(1) or ''
        site, _, text = html.unescape(m.group(2)).partition('｜')
        if site.startswith('@assign'):
            site, text = '交辦同事', html.unescape(m.group(3)).strip()
        elif not text:
            site, text = '雜項', site
        items[(site, text)] = {'site': site, 'text': text, 'tracked': 'tracked' in cls}
    i = todo.find('✅ 已完成')
    done = [strip(x).lstrip('✅').strip() for x in re.findall(r'<li class="done">(.*?)</li>', todo[i:], re.S)] if i >= 0 else []
    note = re.search(r'<p class="note">(.*?)</p>', todo, re.S)
    return {'items': items, 'done': done, 'note': strip(note.group(1)).lstrip('💬').strip() if note else ''}

def key(site, text):
    return norm(text if site in ('雜項', '💡靈感') else site + text)

def similar(a, b):
    if a == b or (len(a) > 3 and (a in b or b in a)):
        return True
    if difflib.SequenceMatcher(None, a, b).ratio() >= 0.75:
        return True
    return len(a) > 5 and difflib.SequenceMatcher(None, sorted(a), sorted(b)).ratio() >= 0.9

def find(k, keys):
    for x in keys:
        if similar(k, x):
            return x
    return None

def week_days(w, year):
    m1, d1, m2, d2 = w['rng']
    y1 = year - 1 if m1 > m2 else year
    a = dt.date(y1, m1, d1)
    return [a + dt.timedelta(days=i) for i in range(7)]

def analyse(w, snaps, prev_last, today):
    days = week_days(w, today.year if w['rng'][2] <= today.month else today.year - 1)
    sites = set()
    for s in snaps:
        for it in s['items'].values():
            if it['site'] != '雜項':
                sites.add(it['site'])
    first, info = OrderedDict(), {}
    for (sid, label), s in snaps_with_labels(w, snaps):
        day = label.split(' ')[0]
        for it in s['items'].values():
            k = key(it['site'], it['text'])
            if k not in first:
                first[k] = day
            info[k] = it
    prev_keys = [key(i['site'], i['text']) for i in prev_last['items'].values()] if prev_last else []
    done_keys = [norm(d) for d in w['done']]

    def site_of_done(d):
        if d.startswith('👤'):
            return '交辦同事'
        for st in sorted(sites, key=len, reverse=True):
            if d.replace(' ', '').startswith(st.replace(' ', '')):
                return st
        hit = find(norm(d), list(info))
        if hit and info[hit]['site'] != '雜項':
            return info[hit]['site']
        return '雜項／內業'

    done_by = OrderedDict()
    for d in w['done']:
        st = site_of_done(d)
        text = d
        if st not in ('雜項／內業', '交辦同事') and d.startswith(st):
            text = d[len(st):].strip()
        done_by.setdefault(st, []).append(text)

    # 每天完成數（同一天各快照的已完成取聯集）
    per_day = OrderedDict((f'{x.month}/{x.day}', set()) for x in days)
    for (sid, label), s in snaps_with_labels(w, snaps):
        day = label.split(' ')[0]
        if day in per_day:
            per_day[day].update(s['done'])
    # 每天最後一張快照的待辦數
    pend_day = OrderedDict((d, None) for d in per_day)
    for (sid, label), s in snaps_with_labels(w, snaps):
        day = label.split(' ')[0]
        if day in pend_day:
            pend_day[day] = len(s['items'])

    last = snaps[-1]
    pending = OrderedDict()
    for it in last['items'].values():
        k = key(it['site'], it['text'])
        if find(k, done_keys):
            continue
        since = first.get(k)
        carried = bool(prev_keys and find(k, prev_keys))
        pending.setdefault(it['site'], []).append({'text': it['text'], 'since': since, 'carried': carried, 'tracked': it['tracked']})
    last_keys = [key(i['site'], i['text']) for i in last['items'].values()]
    vanished = []
    for k, it in info.items():
        if find(k, last_keys) or find(k, done_keys):
            continue
        if any(similar(k, v['k']) for v in vanished):
            continue
        vanished.append({'k': k, 'site': it['site'], 'text': it['text'], 'since': first[k]})
    new = [k for k in first if not (prev_keys and find(k, prev_keys))]

    # 下週有日期的事項
    end = days[-1]
    upcoming = []
    for st, lst in pending.items():
        for p in lst:
            m = re.search(r'(\d{1,2})/(\d{1,2})', p['text'])
            if m:
                try:
                    d = dt.date(end.year if int(m.group(1)) >= end.month else end.year + 1, int(m.group(1)), int(m.group(2)))
                except ValueError:
                    continue
                if end < d <= end + dt.timedelta(days=14):
                    upcoming.append({'date': f'{d.month}/{d.day}', 'site': st, 'text': p['text'], 'ord': d.isoformat()})
    upcoming.sort(key=lambda x: x['ord'])

    def age(p):
        if not p['since']:
            return 0
        m, d = map(int, p['since'].split('/'))
        y = end.year if m <= end.month else end.year - 1
        return (end - dt.date(y, m, d)).days
    oldest = sorted([dict(p, site=st, age=age(p)) for st, l in pending.items() for p in l if st != '💡靈感'],
                    key=lambda p: (-p['carried'], -p['age']))[:6]

    return {
        'n': w['n'], 'title': w['title'],
        'done_total': len(w['done']), 'done_by': done_by,
        'pending_total': sum(len(v) for v in pending.values()), 'pending': pending,
        'vanished': vanished, 'new': len(new),
        'per_day': [[d, len(v), '一二三四五六日'[days[i].weekday()]] for i, (d, v) in enumerate(per_day.items())],
        'pend_day': [[d, v] for d, v in pend_day.items()],
        'upcoming': upcoming, 'oldest': oldest,
        'snap_count': len(snaps), 'notes': [s['note'] for s in snaps if s['note']],
    }

def snaps_with_labels(w, snaps):
    return list(zip(w['snaps'], snaps))

def main():
    args = sys.argv[1:]
    url, out = args[0].rstrip('/'), args[1]
    notes = {}
    if '--notes-file' in args:
        try:
            notes.update({int(k): v for k, v in json.load(open(args[args.index('--notes-file') + 1], encoding='utf-8')).items()})
        except FileNotFoundError:
            pass
    if '--note' in args:
        for a in args[args.index('--note') + 1:]:
            if a.startswith('--'):
                break
            n, _, t = a.partition('=')
            notes[int(n)] = t
    base = url.split('/s/')[0]
    page = get(url)
    weeks = parse_weeks(page, base)
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    # 做到今天為止已到最後一天的週（週日早上就出本週週報）
    done_weeks = []
    for w in weeks:
        days = week_days(w, today.year if w['rng'][2] <= today.month else today.year - 1)
        if days[-1] <= today:
            done_weeks.append(w)
    if '--include-current' in args:
        done_weeks = weeks
    reports = []
    prev_last = None
    for w in done_weeks:
        snaps = [parse_snap(get(f"{url}/{sid}?h=1")) for sid, _ in w['snaps']]
        if not snaps:
            continue
        r = analyse(w, snaps, prev_last, today)
        r['note'] = notes.get(w['n'], '')
        reports.append(r)
        prev_last = snaps[-1]
    reports.reverse()
    tpl = open(__file__.rsplit('/', 1)[0] + '/template.html', encoding='utf-8').read()
    data = json.dumps(reports, ensure_ascii=False).replace('</', '<\\/')
    gen = dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
    page = tpl.replace('/*DATA*/[]', data).replace('{{GEN}}', gen.strftime('%Y/%m/%d %H:%M'))
    open(out, 'w', encoding='utf-8').write(page)
    json.dump(reports, open(out + '.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('weeks:', [r['n'] for r in reports])

if __name__ == '__main__':
    main()
