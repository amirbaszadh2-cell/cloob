#!/usr/bin/env python3
# جمع‌آوری اخبار گیم، هوش مصنوعی و انیمیشن برای سایت گیم‌لند
# هر بار اجرا، فیدها را می‌خواند، تکراری‌ها را حذف می‌کند و news.json را به‌روز می‌کند.
import json, re, html, os, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

NEWS_FILE = os.path.join(os.path.dirname(__file__), '..', '..', 'news.json')
MAX_ITEMS = 150

def gnews(q):
    return 'https://news.google.com/rss/search?q=' + urllib.parse.quote(q) + '&hl=fa&gl=IR&ceid=IR:fa'

FEEDS = [
    {'cat': 'بازی',        'url': gnews('بازی ویدیویی OR گیم')},
    {'cat': 'هوش مصنوعی',  'url': gnews('هوش مصنوعی')},
    {'cat': 'انیمیشن',     'url': gnews('انیمیشن OR پویانمایی')},
    {'cat': 'بازی',        'url': 'https://www.zoomit.ir/game/rss/'},
    {'cat': 'بازی',        'url': 'https://digiato.com/game/feed'},
]

# وزن کلیدواژه‌ها برای تشخیص خبر مهم
KW = {
    3: ['رسمی', 'معرفی شد', 'تریلر', 'رکورد', 'فروش', 'فروخت', 'فوت', 'درگذشت',
        'لغو', 'انحصاری', 'عرضه شد', 'خریداری', 'استقبال', 'جایزه', 'افتتاح', 'شکست'],
    2: ['انتشار', 'به‌روزرسانی', 'آپدیت', 'ریمیک', 'رمیک', 'افزونه', 'بتا', 'دمو',
        'شایعه', 'گزارش', 'افزایش', 'کاهش', 'قرارداد', 'همکاری'],
}

def score(text):
    s = 0
    for w, words in KW.items():
        for k in words:
            if k in text:
                s += w
    return s

def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'GameLand-News/1.0'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()

def strip_html(s):
    s = re.sub(r'<[^>]+>', ' ', s or '')
    return re.sub(r'\s+', ' ', html.unescape(s)).strip()

def find_img(desc):
    m = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', desc or '')
    return m.group(1) if m else None

def load_existing():
    try:
        with open(NEWS_FILE, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {'updated': None, 'items': []}

def main():
    data = load_existing()
    old = {it.get('link') for it in data.get('items', [])}
    old |= {re.sub(r'\s+', ' ', it.get('title', '')) for it in data.get('items', [])}
    items = list(data.get('items', []))

    for feed in FEEDS:
        try:
            root = ET.fromstring(fetch(feed['url']))
        except Exception as e:
            print('feed failed:', feed['url'], e)
            continue
        for it in root.iter('item'):
            title = strip_html(it.findtext('title') or '')
            link = (it.findtext('link') or '').strip()
            if not title or not link:
                continue
            if link in old or title in old:
                continue
            desc_raw = it.findtext('description') or ''
            src = it.findtext('source') or ''
            try:
                date = parsedate_to_datetime(it.findtext('pubDate')).isoformat()
            except Exception:
                date = None
            summary = strip_html(desc_raw)[:400]
            t = title + ' ' + summary
            items.append({
                'id': link[-40:] or title[:40],
                'title': title,
                'link': link,
                'source': strip_html(src) or feed['cat'],
                'category': feed['cat'],
                'summary': summary,
                'image': find_img(desc_raw),
                'date': date,
                'score': score(t),
            })
            old.add(link)
            old.add(title)

    # حذف موارد بدون تاریخ و مرتب‌سازی
    items = [it for it in items if it.get('date')]
    items.sort(key=lambda x: x['date'], reverse=True)
    items = items[:MAX_ITEMS]

    # علامت‌گذاری خبرهای مهم
    for it in items:
        it['important'] = it.get('score', 0) >= 4
    if items and not any(it['important'] for it in items):
        for it in sorted(items, key=lambda x: x.get('score', 0), reverse=True)[:3]:
            it['important'] = True

    data = {'updated': datetime.now().astimezone().isoformat(), 'items': items}
    path = os.path.abspath(NEWS_FILE)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print('saved', len(items), 'items ->', path)

if __name__ == '__main__':
    main()
