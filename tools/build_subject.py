#!/usr/bin/env python3
"""把一個整理好的照片資料夾變成遊戲裡的一個科目。

照片資料夾的樣子（第二層資料夾的名字就是答案）：
    <照片資料夾>/<分類>/<答案>/[<時期或細項>/...]/*.heic|jpg|jpeg|png

用法（在 repo 根目錄執行；--src 可以給好幾個資料夾）：
    python tools/build_subject.py --src "D:/題庫練習/寄生蟲相簿/顯微鏡照片" --id parasite --name "寄生蟲學實驗"

subjects/<id>/source/ 底下的設定檔（都可以不放）：
    answers.csv  folder,stage,ans,acc,zh,notes —— 改寫某個答案資料夾的正確答案；
                 stage 有填時只套用在那個時期；acc 與 notes 用 ; 分隔多個；ans 寫 - 代表整個資料夾不出題。
                 資料夾有好幾層時（例如 Plasmodium spp/Plasmodium vivax），最深一層有寫在這裡的就當答案。
    cats.csv     folder,key,label —— 第一層分類資料夾 → 分類代號與中文名稱
    exclude.txt  一行一個相對路徑（相對照片資料夾），不放進題庫
    masks.json   {"相對路徑": [[x0,y0,x1,y1], ...]} —— 額外塗黑的區域（0–1 的比例座標）

會產生：subjects/<id>/img/*.jpg、cards.json、species.json、meta.json，並更新 subjects/index.json。
另外在 build/<id>/review/ 放縮圖和 review_list.txt，方便逐張檢查（太糊、空白、答案沒遮乾淨）。

需要：pip install pillow pillow-heif opencv-python-headless ；以及 tesseract（含 chi_tra 語言包）。
"""
import argparse, csv, json, os, re, shutil, subprocess, sys
from concurrent.futures import ProcessPoolExecutor

from PIL import Image, ImageDraw, ImageOps

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except ImportError:
    pillow_heif = None

EXT = ('.heic', '.heif', '.jpg', '.jpeg', '.png', '.webp')
STAGE_ZH = {'egg': '蟲卵', 'adult': '成蟲', 'fertilized egg': '受精卵', 'unfertilized egg': '未受精卵',
            'r form': '桿狀幼蟲', 'f form': '絲狀幼蟲', 'cysticercus': '囊尾蚴', 'hydatid sand': '包蟲砂',
            'larva': '幼蟲', 'cyst': '囊體', 'trophozoite': '營養體', 'tachizoite': '速殖子', 'tachyzoite': '速殖子',
            'promastigote': '前鞭毛體', 'rediae': '雷氏幼蟲', 'metacercariae': '囊狀幼蟲', 'cercariae': '尾動幼蟲',
            'female adult': '雌蟲', 'male adult': '雄蟲'}


def slug(s):
    s = re.sub(r'[^0-9a-zA-Z\u3400-\u9fff]+', '-', s.strip().lower()).strip('-')
    return s or 'x'


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def lev(a, b):
    p = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        q = [i]
        for j in range(1, len(b) + 1):
            q.append(min(p[j] + 1, q[j - 1] + 1, p[j - 1] + (a[i - 1] != b[j - 1])))
        p = q
    return p[-1]


def make_bad(vocab_lat, vocab_zh):
    def bad(t):
        t = t.strip()
        if not t:
            return False
        if any(z and z in t for z in vocab_zh):
            return True
        w = re.sub(r'[^a-z]', '', t.lower())
        if len(w) < 4:
            return False
        for v in vocab_lat:
            if w == v or (len(w) >= 5 and len(v) >= 5 and lev(w, v) <= max(1, len(v) // 5)) or (len(w) >= 6 and v in w):
                return True
        return False
    return bad


def job(a):
    src, out_img, out_thumb, boxes_extra, vocab_lat, vocab_zh, green, ocr = a
    im = ImageOps.exif_transpose(Image.open(src)).convert('RGB')
    im.thumbnail((1600, 1600))
    boxes = []
    if ocr and shutil.which('tesseract'):
        bad = make_bad(vocab_lat, vocab_zh)
        tmp = out_img + '.ocr.png'
        im.save(tmp)
        for lang in ('eng', 'chi_tra+eng'):
            for psm in ('11', '3'):
                out = subprocess.run(['tesseract', tmp, '-', '-l', lang, '--psm', psm, 'tsv'],
                                     capture_output=True, text=True).stdout
                lines = {}
                for r in (x.split('\t') for x in out.splitlines()[1:]):
                    if len(r) >= 12 and r[0] == '5':
                        lines.setdefault((r[2], r[3], r[4]), []).append(r)
                for ws in lines.values():
                    if any(bad(r[11]) and float(r[10]) > 20 for r in ws):
                        xs = [int(r[6]) for r in ws]; ys = [int(r[7]) for r in ws]
                        xe = [int(r[6]) + int(r[8]) for r in ws]; ye = [int(r[7]) + int(r[9]) for r in ws]
                        boxes.append([min(xs), min(ys), max(xe), max(ye)])
        os.remove(tmp)
    d = ImageDraw.Draw(im)
    W, H = im.size
    for b in boxes:
        p = max(6, (b[3] - b[1]) // 2)
        d.rectangle([b[0] - p, b[1] - p, b[2] + p, b[3] + p], fill=(40, 36, 28))
    for x0, y0, x1, y1 in boxes_extra:
        d.rectangle([int(x0 * W), int(y0 * H), int(x1 * W), int(y1 * H)], fill=(40, 36, 28))
    web = im.copy(); web.thumbnail((900, 900))
    if green:  # 在 900px 的圖上找綠色標題條（參數是在寄生蟲圖卡上調好的）
        import cv2, numpy as np
        a2 = cv2.cvtColor(np.array(web), cv2.COLOR_RGB2BGR)
        hsv = cv2.cvtColor(a2, cv2.COLOR_BGR2HSV)
        m = cv2.morphologyEx(cv2.inRange(hsv, (35, 45, 110), (90, 255, 255)), cv2.MORPH_CLOSE, np.ones((5, 25), np.uint8))
        for c in cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            x, y, w, h = cv2.boundingRect(c)
            if w >= 60 and 8 <= h <= 70 and w > 2.5 * h and cv2.contourArea(c) / (w * h + 1) > 0.5:
                cv2.rectangle(a2, (x - 4, y - 4), (x + w + 4, y + h + 4), (28, 36, 40), -1)
        web = Image.fromarray(cv2.cvtColor(a2, cv2.COLOR_BGR2RGB))
    web.save(out_img, quality=80)
    th = web.copy(); th.thumbnail((640, 640)); th.save(out_thumb, quality=78)
    return len(boxes)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--src', required=True, action='append', help='整理好的照片資料夾（可以給好幾次；超過一個時，設定檔裡的路徑要加上資料夾名稱開頭）')
    ap.add_argument('--id', required=True, help='科目代號（英文小寫，例如 parasite、histology）')
    ap.add_argument('--name', required=True, help='科目名稱（例如 寄生蟲學實驗）')
    ap.add_argument('--prompt', default='打出完整學名，Enter 送出', help='作答框提示字')
    ap.add_argument('--unit', default='個答案', help='答案的量詞（例如 種蟲、個構造）')
    ap.add_argument('--note', default='照片上印的答案已經遮掉。')
    ap.add_argument('--no-ocr', action='store_true', help='不要自動塗黑照片上的答案文字')
    ap.add_argument('--green', action='store_true', help='另外塗黑綠色標題條（寄生蟲圖卡用）')
    args = ap.parse_args()

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sub = os.path.join(root, 'subjects', args.id)
    cfg = os.path.join(sub, 'source')
    os.makedirs(cfg, exist_ok=True)
    over = {}
    for r in read_csv(os.path.join(cfg, 'answers.csv')):
        over[(r['folder'].strip(), (r.get('stage') or '').strip())] = r
    cats_cfg = {r['folder'].strip(): r for r in read_csv(os.path.join(cfg, 'cats.csv'))}
    excl = set()
    if os.path.exists(os.path.join(cfg, 'exclude.txt')):
        excl = {l.strip().replace('\\', '/') for l in open(os.path.join(cfg, 'exclude.txt'), encoding='utf-8') if l.strip() and not l.startswith('#')}
    masks = {}
    if os.path.exists(os.path.join(cfg, 'masks.json')):
        masks = {k.replace('\\', '/'): v for k, v in json.load(open(os.path.join(cfg, 'masks.json'), encoding='utf-8')).items()}

    files, srcmap = [], {}
    multi = len(args.src) > 1
    for src in args.src:
        base = os.path.basename(os.path.normpath(src))
        for d, _, fs in os.walk(src):
            for f in fs:
                if f.lower().endswith(EXT):
                    r0 = os.path.relpath(os.path.join(d, f), src).replace('\\', '/')
                    if len(r0.split('/')) >= 3:
                        key = base + '/' + r0 if multi else r0
                        files.append(key); srcmap[key] = (os.path.join(src, r0), r0)
    files.sort()
    if any(f.lower().endswith(('.heic', '.heif')) for f in files) and not pillow_heif:
        sys.exit('有 HEIC 照片，請先 pip install pillow-heif')

    species, cards, cats, todo, skipped = {}, [], {}, [], []
    for rel in files:
        if rel in excl or rel.rsplit('.', 1)[0] in excl:
            skipped.append(rel); continue
        parts = srcmap[rel][1].split('/')
        catf, mid = parts[0], parts[1:-1]
        known = {f for f, _ in over}
        ai = max([i for i, x in enumerate(mid) if x in known], default=0)  # 最深一層有寫在 answers.csv 的資料夾就是答案
        folder, stage_parts = mid[ai], mid[ai + 1:]
        stage = stage_parts[-1] if stage_parts else ''
        o = over.get((folder, stage)) or over.get((folder, ''))
        if o is not None and (o.get('ans') or '').strip() == '-':
            skipped.append(rel); continue
        ans = (o and o.get('ans') or folder).strip()
        k = slug(ans)
        cc = cats_cfg.get(catf, {})
        ck = (cc.get('key') or slug(catf)).strip()
        cats.setdefault(ck, (cc.get('label') or catf).strip())
        if k not in species:
            species[k] = {'k': k, 'ans': ans,
                          'acc': [x.strip() for x in ((o and o.get('acc')) or '').split(';') if x.strip()],
                          'zh': ((o and o.get('zh')) or '').strip(), 'cat': ck,
                          'id': [x.strip() for x in ((o and o.get('notes')) or '').split(';') if x.strip()]}
        n = f'p{len(cards) + 1:03d}'
        cards.append({'id': n, 'sp': k, 'img': f'img/{n}.jpg', 'st': STAGE_ZH.get(stage.lower(), stage), '_rel': rel})

    vocab_lat, vocab_zh = set(), set()
    for s in species.values():
        for nm in [s['ans']] + s['acc']:
            for w in re.split(r'[\s/_]+', nm):
                if len(w) >= 4 and w.isascii():
                    vocab_lat.add(w.lower())
        if s['zh']:
            vocab_zh.add(s['zh'].split('（')[0])
    for rel in files:
        for w in re.split(r'[\s/_]+', srcmap[rel][1].rsplit('/', 1)[0]):
            if len(w) >= 4 and w.isascii():
                vocab_lat.add(w.lower())
    vocab_lat -= {'egg', 'eggs', 'adult', 'larva', 'form'}

    img_dir = os.path.join(sub, 'img')
    shutil.rmtree(img_dir, ignore_errors=True); os.makedirs(img_dir)
    rev = os.path.join(root, 'build', args.id, 'review')
    shutil.rmtree(rev, ignore_errors=True); os.makedirs(rev)
    jobs = [(srcmap[c['_rel']][0], os.path.join(img_dir, c['id'] + '.jpg'), os.path.join(rev, c['id'] + '.jpg'),
             masks.get(c['_rel'], []), sorted(vocab_lat), sorted(vocab_zh), args.green, not args.no_ocr) for c in cards]
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 0)) as ex:
        masked = sum(1 for k in ex.map(job, jobs) if k)

    with open(os.path.join(rev, 'review_list.txt'), 'w', encoding='utf-8') as f:
        for c in cards:
            f.write(f"{os.path.join(rev, c['id'] + '.jpg')}\t{c['_rel']}\t答案：{species[c['sp']]['ans']}\n")
    for c in cards:
        c.pop('_rel')
    meta = {'name': args.name, 'prompt': args.prompt, 'unit': args.unit, 'note': args.note,
            'cats': sorted([[k, v] for k, v in cats.items()],
                           key=lambda kv: next((i for i, r in enumerate(cats_cfg.values()) if (r.get('key') or '').strip() == kv[0]), 99))}
    json.dump(meta, open(os.path.join(sub, 'meta.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(list(species.values()), open(os.path.join(sub, 'species.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    json.dump(cards, open(os.path.join(sub, 'cards.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    idx_p = os.path.join(root, 'subjects', 'index.json')
    idx = json.load(open(idx_p, encoding='utf-8')) if os.path.exists(idx_p) else []
    idx = [x for x in idx if x['id'] != args.id] + [{'id': args.id, 'name': args.name}]
    json.dump(idx, open(idx_p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'{args.name}：{len(cards)} 張照片、{len(species)} 個答案、{len(cats)} 個分類；'
          f'自動塗黑 {masked} 張，略過 {len(skipped)} 張。逐張檢查清單：{os.path.join(rev, "review_list.txt")}')


if __name__ == '__main__':
    main()
