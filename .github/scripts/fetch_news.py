#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""همگام‌سازی پست‌های کانال بله (Bale) گیم‌لند با news.json.

کانال در پیام‌رسان بله است، نه تلگرام؛ صفحه‌ی عمومی ble.ir فقط مشخصات کانال
را نشان می‌دهد و پست‌ها را ندارد. بنابراین از API رسمی ربات بله استفاده می‌کنیم:
    https://tapi.bale.ai/bot<TOKEN>/METHOD_NAME
ربات باید ادمین کانال باشد تا «channel_post»های آن را در getUpdates ببیند.

توکن ربات از متغیر محیطی BALE_BOT_TOKEN خوانده می‌شود (در گیت‌هاب: Secret).
شماره‌ی آخرین آپدیت خوانده‌شده در .github/scripts/offset.txt ذخیره می‌شود تا
پست‌ها دوباره پردازش نشوند. بله آپدیت‌ها را فقط ۲۴ ساعت نگه می‌دارد، پس اجرای
هر ۳۰ دقیقه کاملاً کافی است.
"""
import datetime
import html as htmllib
import io
import json
import os
import re
import urllib.parse
import urllib.request

API = 'https://tapi.bale.ai/bot%s/%s'
CHANNEL_ID = 5511348185          # شناسه‌ی عددی کانال
CHANNEL_USER = 'game_lande'      # نام کاربری کانال
CHANNEL_LINK = 'https://ble.ir/' + CHANNEL_USER
OUT = 'news.json'
IMG_DIR = 'images'
OFFSET_FILE = os.path.join('.github', 'scripts', 'offset.txt')
KEEP = 120                       # حداکثر تعداد پست‌هایی که نگه داشته می‌شود

GAME_WORDS = ['بازی', 'گیم', 'گیمر', 'پلی‌استیشن', 'پلی استیشن', 'playstation', 'ps5', 'ps4', 'xbox',
              'ایکس‌باکس', 'نینتندو', 'nintendo', 'switch', 'استیم', 'steam', 'کنسول', 'gaming',
              'esport', 'ای‌اسپورت', 'پچ', 'آپدیت بازی', 'gameplay', 'dlc', 'شطرنج', 'پادکست بازی']
APP_WORDS = ['اپلیکیشن', 'اپلیکیشن‌ها', 'برنامه', 'نرم‌افزار', 'اندروید', 'android', 'ios', 'آیفون',
             'اپل', 'apple', 'ویندوز', 'windows', 'تلگرام', 'telegram', 'واتساپ', 'whatsapp',
             'اپ استور', 'google play', 'کافه‌بازار', 'مایکت', 'apk', 'app']


def api(token, method, params=None):
    """فراخوانی یک متد API بله؛ params به‌صورت کوئری‌استرینگ فرستاده می‌شود."""
    url = API % (token, method)
    if params:
        url += '?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={'User-Agent': 'gameland-sync/1.0'})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.loads(r.read().decode('utf-8'))
    if not data.get('ok'):
        raise RuntimeError('API %s failed: %s' % (method, data))
    return data.get('result')


def download_file(token, file_id, path):
    """دانلود یک فایل (عکس) از سرور بله با getFile."""
    info = api(token, 'getFile', {'file_id': file_id})
    fp = info.get('file_path')
    if not fp:
        raise RuntimeError('no file_path for %s' % file_id)
    url = 'https://tapi.bale.ai/file/bot%s/%s' % (token, fp)
    req = urllib.request.Request(url, headers={'User-Agent': 'gameland-sync/1.0'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def save_image(token, pid, file_id):
    try:
        data = download_file(token, file_id, None)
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


def post_text(p):
    """متن پست: text یا caption."""
    return strip_tags(p.get('text') or p.get('caption') or '')


def post_photo_id(p):
    """بزرگ‌ترین عکس پست را برمی‌گرداند."""
    ph = p.get('photo')
    if isinstance(ph, list) and ph:
        return ph[-1].get('file_id')
    return None


def is_our_channel(p):
    chat = p.get('chat') or {}
    if chat.get('id') == CHANNEL_ID:
        return True
    cu = (chat.get('username') or '').lstrip('@').lower()
    return cu == CHANNEL_USER.lower()


def main():
    token = os.environ.get('BALE_BOT_TOKEN', '').strip()
    if not token:
        print('BALE_BOT_TOKEN تنظیم نشده است.')
        print('در گیت‌هاب: Settings → Secrets and variables → Actions → New repository secret')
        print('نام سکرت: BALE_BOT_TOKEN — مقدار: توکن ربات ساخته‌شده با @BotFather در بله')
        print('و ربات باید ادمین کانال @game_lande باشد.')
        return

    os.makedirs(IMG_DIR, exist_ok=True)

    offset = 0
    if os.path.exists(OFFSET_FILE):
        try:
            offset = int(open(OFFSET_FILE).read().strip() or 0)
        except ValueError:
            offset = 0

    # آپدیت‌های در انتظار؛ بله تا ۲۴ ساعت نگه می‌دارد
    updates = api(token, 'getUpdates', {'offset': offset, 'limit': 100, 'timeout': 0}) or []
    print('updates received:', len(updates))

    old = {'updated': None, 'items': []}
    if os.path.exists(OUT):
        try:
            old = json.load(open(OUT, encoding='utf-8'))
        except Exception:
            pass
    old_items = {str(i.get('id')): i for i in old.get('items', [])}

    new_posts = []
    max_update_id = offset
    for u in updates:
        uid = u.get('update_id')
        if isinstance(uid, int) and uid >= max_update_id:
            max_update_id = uid + 1
        p = u.get('channel_post') or u.get('edited_channel_post')
        if not p or not is_our_channel(p):
            continue
        pid = str(p.get('message_id') or '')
        if not pid:
            continue
        text = post_text(p)
        date = None
        if p.get('date'):
            date = datetime.datetime.fromtimestamp(
                p['date'], datetime.timezone.utc).isoformat()
        img = None
        fid = post_photo_id(p)
        if fid:
            img = save_image(token, pid, fid)
        title, summary = split_title(text)
        new_posts.append({
            'id': pid,
            'title': title,
            'link': CHANNEL_LINK,
            'source': 'گیم‌لند',
            'category': classify(text),
            'summary': summary,
            'image': img,
            'date': date,
            'views': None,
        })

    print('channel posts found:', len(new_posts))

    if not new_posts and offset == 0 and not updates:
        print('هیچ آپدیتی دریافت نشد. بررسی کنید: ربات ادمین کانال است؟')
        print('و آیا در ۲۴ ساعت گذشته پستی در کانال رفته است؟')

    merged = {p['id']: p for p in new_posts}
    merged.update(old_items)  # پست‌های قدیمی‌تر حفظ می‌شوند
    items = sorted(merged.values(), key=lambda x: int(x['id']), reverse=True)[:KEEP]

    if new_posts or offset != max_update_id:
        kept_imgs = {i['image'] for i in items if i.get('image')}
        for f in os.listdir(IMG_DIR):
            p = os.path.join(IMG_DIR, f).replace(os.sep, '/')
            if p not in kept_imgs:
                try:
                    os.remove(p)
                except OSError:
                    pass

    if max_update_id != offset:
        with open(OFFSET_FILE, 'w') as f:
            f.write(str(max_update_id))

    if new_posts or offset != max_update_id:
        data = {'updated': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'items': items}
        with open(OUT, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        print('wrote %d items' % len(items))
    else:
        print('nothing new; keeping existing news.json')


if __name__ == '__main__':
    main()
