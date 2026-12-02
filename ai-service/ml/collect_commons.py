"""Wikimedia Commons에서 신규 과일 5종의 실사진을 라이선스 기록과 함께 모음(학습 데이터 보강용).

저장소 밖 폴더에만 저장하고, 파일마다 출처·작성자·라이선스·SHA-256을 metadata.csv에 남긴다.
허용 라이선스: CC0, Public domain, CC BY, CC BY-SA. 그 외(비자유·불명)는 건너뛴다.
"""
import argparse
import csv
import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = 'https://commons.wikimedia.org/w/api.php'
USER_AGENT = 'MealFitDatasetBuilder/0.1 (educational research)'
QUERIES = {
    'apple': ['red apples fruit', 'apples in box fruit', 'apples market stall', 'apples basket', 'fuji apple fruit',
              'apples on table', 'apple fruit closeup'],
    'pear': ['nashi pear fruit', 'asian pear fruit', 'korean pear', 'pears fruit market', 'pyrus pyrifolia fruit',
             'pears basket', 'pear fruit closeup'],
    'banana': ['bananas fruit bunch', 'bananas market', 'bananas supermarket', 'banana fruit peel', 'bananas table',
               'banana fruit closeup'],
    'strawberry': ['strawberries fruit', 'strawberries punnet', 'strawberries market', 'strawberries bowl',
                   'strawberry fruit closeup', 'strawberries basket'],
    'mandarin': ['mandarin oranges fruit', 'tangerines fruit', 'satsuma fruit', 'jeju tangerine', 'clementines fruit',
                 'mandarins market', 'tangerine peeled'],
}
LICENSE_OK = re.compile(r'^(cc0|public domain|pd|cc by(-sa)? [0-9.]+)', re.I)
EXCLUDE_TITLE = re.compile(r'painting|drawing|illustration|logo|icon|map|diagram|stamp|svg|engraving|museum|'
                           r'poster|label|cider|juice|tree|blossom|flower|orchard|leaf|leaves|cake|pie|tart|jam|'
                           r'dessert|smoothie|salad|plant|field|farm|garden', re.I)


def license_allowed(name):
    return bool(name) and bool(LICENSE_OK.match(name.strip()))


def title_allowed(title):
    return title.lower().endswith(('.jpg', '.jpeg', '.png')) and not EXCLUDE_TITLE.search(title)


def _get(url):
    request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def search(query, limit):
    params = {'action': 'query', 'format': 'json', 'generator': 'search', 'gsrsearch': query + ' filetype:bitmap',
              'gsrnamespace': 6, 'gsrlimit': min(50, limit), 'prop': 'imageinfo',
              'iiprop': 'url|extmetadata|size|mime', 'iiurlwidth': 512}
    results, offset = [], 0
    while len(results) < limit:
        params['gsroffset'] = offset
        data = json.loads(_get(API + '?' + urllib.parse.urlencode(params)))
        pages = sorted(data.get('query', {}).get('pages', {}).values(), key=lambda p: p.get('index', 0))
        if not pages:
            break
        results.extend(pages)
        if 'continue' not in data:
            break
        offset = data['continue'].get('gsroffset', offset + len(pages))
        time.sleep(0.5)
    return results[:limit]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--per-query', type=int, default=80)
    parser.add_argument('--per-class', type=int, default=260)
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(Path(__file__).resolve().parents[2]):
        raise ValueError('데이터는 저장소 밖에 저장해야 함')
    args.output.mkdir(parents=True, exist_ok=True)
    meta_path = args.output / 'metadata.csv'
    rows = list(csv.DictReader(meta_path.open(encoding='utf-8-sig'))) if meta_path.exists() else []
    seen_titles = {row['title'] for row in rows}
    seen_hashes = {row['sha256'] for row in rows}
    for class_name, queries in QUERIES.items():
        folder = args.output / class_name
        folder.mkdir(exist_ok=True)
        count = sum(row['class_name'] == class_name for row in rows)
        for query in queries:
            if count >= args.per_class:
                break
            try:
                pages = search(query, args.per_query)
            except Exception as error:
                print('search failed', query, type(error).__name__, flush=True)
                continue
            for page in pages:
                if count >= args.per_class:
                    break
                title = page.get('title', '')
                info = (page.get('imageinfo') or [{}])[0]
                meta = info.get('extmetadata', {})
                license_name = meta.get('LicenseShortName', {}).get('value', '')
                if (title in seen_titles or not title_allowed(title) or not license_allowed(license_name)
                        or info.get('width', 0) < 300 or info.get('height', 0) < 300 or not info.get('thumburl')):
                    continue
                try:
                    data = _get(info['thumburl'])
                except Exception:
                    continue
                digest = hashlib.sha256(data).hexdigest()
                if digest in seen_hashes:
                    continue
                path = folder / f'commons_{page["pageid"]}.jpg'
                path.write_bytes(data)
                artist = re.sub(r'<[^>]+>', '', meta.get('Artist', {}).get('value', ''))[:200]
                rows.append({'class_name': class_name, 'path': f'{class_name}/{path.name}', 'title': title,
                             'pageid': page['pageid'], 'source_url': info.get('descriptionurl', ''),
                             'license': license_name, 'artist': ' '.join(artist.split()), 'query': query,
                             'sha256': digest})
                seen_titles.add(title)
                seen_hashes.add(digest)
                count += 1
                time.sleep(0.15)
        print(class_name, count, flush=True)
        with meta_path.open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


if __name__ == '__main__':
    main()
