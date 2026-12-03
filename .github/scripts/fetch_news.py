#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""همگام‌سازی پست‌های کانال تلگرام گیم‌لند با news.json.

صفحه‌ی عمومی کانال (t.me/s/<CHANNEL>) را می‌خواند، پست‌ها را استخراج و
دسته‌بندی می‌کند، تصویر هر پست را در پوشه‌ی images/ ذخیره می‌کند و
news.json را به‌روز می‌کند. فقط با کتابخانه‌ی استاندارد پایتون (به‌جز Pillow که اختیاری است).
"""
import datetime
import html as htmllib
import io
import json
import os
import re
import urllib.request

CHANNEL = 'game_lande'         # نام کاربری کانال
CHANNEL_ID = '5511348185'      # شناسه‌ی عددی کانال
BASE = 'https://t.me/s/' + CHANNEL
OUT = 'news.json'
IMG_DIR = 'images'
KEEP = 120                     # حداکثر تعداد پست‌هایی که نگه داشته می‌شود

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36',
    'Accept-Language': 'fa,en;q=0.8',
}

GAME_WORDS = ['بازی', 'گیم', 'گیمر', 'پلی‌استیشن', 'پلی استیشن', 'playstation', 'ps5', 'ps4', 'xbox',
              'ایکس‌باکس', 'نینتندو', 'nintendo', 'switch', 'استیم', 'steam', 'کنسول', 'gaming',
              'esport', 'ای‌اسپورت', 'پچ', 'آپدیت بازی', 'gameplay', 'dlc', 'شطرنج', 'پادکست بازی']
APP_WORDS = ['اپلیکیشن', 'اپلیکیشن‌ها', 'برنامه', 'نرم‌افزار', 'اندروید', 'android', 'ios', 'آیفون',
             'اپل', 'apple', 'ویندوز', 'windows', 'تلگرام', 'telegram', 'واتساپ', 'whatsapp',
             'اپ استور', 'google play', 'کافه‌بازار', 'مایکت', 'apk', 'app']


def fetch(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read()


def strip_tags(s):
    s = re.sub(r'<br\s*/?>', '\n', s)
    s = re.sub(r'<[^>]+>', '', s)
    s = htmllib.unescape(s)
    s = re.sub(r'[ \t]+', ' ', s)
    s = re.sub(r'\n{2,}', '\n', s)
    return s.strip()


def split_title(text):
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    if not lines:
        return 'بدون عنوان', ''
    title = lines[0]
    if len(title) > 90:
        cut = title[:90].rsplit(' ', 1)[0]
        title = cut + '…'
    rest = ' '.join(lines[1:]) if len(lines) > 1 else ''
    if not rest and len(lines[0]) > 90:
        rest = text[len(title):].strip()
    if len(rest) > 240:
        rest = rest[:240].rsplit(' ', 1)[0] + '…'
    return title, rest


def classify(text):
    low = text.lower()
    g = sum(1 for w in GAME_WORDS if w in low)
    a = sum(1 for w in APP_WORDS if w in low)
    if a > g:
        return 'برنامه'
    return 'گیم'


def parse_views(s):
    s = (s or '').strip().upper().replace(',', '')
    m = re.match(r'([\d.]+)\s*([KM]?)', s)
    if not m:
        return None
    v = float(m.group(1))
    if m.group(2) == 'K':
        v *= 1000
    elif m.group(2) == 'M':
        v *= 1000000
    return int(v)


def save_image(pid, url):
    try:
        data = fetch(url)
        path = os.path.join(IMG_DIR, pid + '.jpg')
        try:
            from PIL import Image
            im = Image.open(io.BytesIO(data))
            im = im.convert('RGB')
            if im.width > 1000:
                im = im.resize((1000, int(im.height * 1000 / im.width)), Image.LANCZOS)
            im.save(path, 'JPEG', quality=80, progressive=True)
        except ImportError:
            with open(path, 'wb') as f:
                f.write(data)
        return path.replace(os.sep, '/')
    except Exception as e:
        print('image %s failed: %s' % (pid, e))
        return None


def main():
    os.makedirs(IMG_DIR, exist_ok=True)
    raw = fetch(BASE).decode('utf-8', 'replace')

    old = {'updated': None, 'items': []}
    if os.path.exists(OUT):
        try:
            old = json.load(open(OUT, encoding='utf-8'))
        except Exception:
            pass
    old_items = {str(i.get('id')): i for i in old.get('items', [])}

    blocks = re.split(r'<div class="tgme_widget_message_wrap', raw)[1:]
    posts = []
    for b in blocks:
        mid = re.search(r'data-post="' + CHANNEL + r'/(\d+)"', b)
        if not mid:
            continue
        pid = mid.group(1)

        t = re.search(r'<time[^>]*datetime="([^"]+)"', b)
        date = t.group(1) if t else None

        text = ''
        mt = re.search(r'tgme_widget_message_text[^>]*>(.*?)<div class="tgme_widget_message_footer', b, re.S)
        if mt:
            text = strip_tags(mt.group(1))

        img = None
        mp = re.search(r'message_photo_wrap[^>]*?url\(\'([^\']+)\'\)', b)
        if mp:
            img = save_image(pid, mp.group(1))

        v = re.search(r'tgme_widget_message_views[^>]*>([^<]+)<', b)
        views = parse_views(v.group(1)) if v else None

        title, summary = split_title(text)
        posts.append({
            'id': pid,
            'title': title,
            'link': 'https://t.me/%s/%s' % (CHANNEL, pid),
            'source': 'گیم‌لند',
            'category': classify(text),
            'summary': summary,
            'image': img,
            'date': date,
            'views': views,
        })

    if not posts:
        # عیب‌یابی: اگر هیچ پستی پیدا نشد، در لاگ بنویس صفحه چه داشته است
        print('no posts parsed; keeping existing news.json')
        print('page length:', len(raw))
        print('has message blocks:', raw.count('tgme_widget_message'))
        print('has data-post:', raw.count('data-post='))
        title = re.search(r'<title>([^<]*)</title>', raw)
        print('page title:', title.group(1) if title else '(none)')
        snippet = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', raw))[:300]
        print('page snippet:', snippet)
        return

    merged = {p['id']: p for p in posts}
    merged.update(old_items)  # پست‌های قدیمی‌تر که در صفحه‌ی اول نیستند حفظ می‌شوند
    items = sorted(merged.values(), key=lambda x: int(x['id']), reverse=True)[:KEEP]

    kept_imgs = {i['image'] for i in items if i.get('image')}
    for f in os.listdir(IMG_DIR):
        p = os.path.join(IMG_DIR, f).replace(os.sep, '/')
        if p not in kept_imgs:
            try:
                os.remove(p)
            except OSError:
                pass

    data = {'updated': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'items': items}
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print('wrote %d items' % len(items))


if __name__ == '__main__':
    main()
