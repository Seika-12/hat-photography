#!/usr/bin/env python3
"""HAT Photography: add CMS-managed home pages and galleries without replacing current HTML layout.
Run from the project root: python setup_hat_cms.py --apply
First back up / commit any work and git pull --ff-only.
Standard library only. Idempotent for previously injected script references.
"""
from __future__ import annotations
import argparse
import html
import json
import re
from pathlib import Path

ROOT = Path.cwd()
CONFIG = ROOT / 'admin' / 'config.yml'
MARKER = '<script src="/cms-site.js"></script>'
GALLERIES = {
    'animal': 'animal_photography',
    'people': 'people_events',
    'landscape': 'landscape_photography',
    'drone': 'drone_aerial_photography',
}


def clean_html(x: str) -> str:
    x = re.sub(r'<br\s*/?>', ' ', x, flags=re.I)
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', x)).split())


def section(src: str, sec_id: str) -> str:
    m = re.search(r'<section\b[^>]*\bid\s*=\s*["\']' + re.escape(sec_id) + r'["\'][^>]*>(.*?)</section\s*>', src, re.S | re.I)
    return m.group(1) if m else ''


def first_tag_text(src: str, tag: str) -> str:
    m = re.search(r'<' + tag + r'\b[^>]*>(.*?)</' + tag + r'\s*>', src, re.S | re.I)
    return clean_html(m.group(1)) if m else ''


def tag_texts(src: str, tag: str) -> list[str]:
    return [clean_html(x) for x in re.findall(r'<' + tag + r'\b[^>]*>(.*?)</' + tag + r'\s*>', src, re.S | re.I)]


def first_img(src: str) -> str:
    m = re.search(r'<img\b[^>]*\bsrc\s*=\s*["\']([^"\']+)', src, re.I)
    return img_url(m.group(1)) if m else ''


def img_url(url: str) -> str:
    url = html.unescape(url.strip())
    if not url:
        return ''
    if re.match(r'https?://', url, re.I):
        return url
    return '/' + url.lstrip('./').lstrip('/')


def old_images(src: str) -> list[str]:
    return [img_url(x) for x in re.findall(r'\bdata-image\s*=\s*["\']([^"\']+)', src, re.I)]


def existing_json(path: Path) -> dict:
    if not path.exists():
        return {}
    parsed = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(parsed, dict):
        raise ValueError(f'{path}: must contain JSON object')
    return parsed


def save_json(path: Path, obj: dict, apply: bool):
    if not apply:
        print('  JSON:', path.relative_to(ROOT))
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('  Saved:', path.relative_to(ROOT))


def read_text(path: Path) -> str:
    return path.read_text(encoding='utf-8-sig')


def defaults_for_home(src: str, english: bool) -> dict:
    hero = section(src, 'home')
    about = section(src, 'about')
    portfolio = section(src, 'portfolio')
    services = section(src, 'services')
    contact = section(src, 'contact')
    # The first four <img> tags in the portfolio are the card thumbnails.
    portfolio_images = re.findall(r'<img\b[^>]*\bsrc\s*=\s*["\']([^"\']+)', portfolio, re.I)
    # Each service is a Bootstrap col-md-4 with an h5 and p.
    service_cards = re.findall(r'<div\b[^>]*class=["\'][^"\']*\bcol-md-4\b[^"\']*["\'][^>]*>(.*?)</div\s*>', services, re.S | re.I)
    def service_field(i, t):
        if i >= len(service_cards): return ''
        return first_tag_text(service_cards[i], t)
    contact_link = re.search(r'href\s*=\s*["\'](https?://[^"\']*instagram\.com[^"\']*)', contact, re.I)
    youtube_link = re.search(r'href\s*=\s*["\'](https?://[^"\']*youtube\.com[^"\']*)', src, re.I)
    bg_candidates = re.findall(r'\.contact\s*\{(.*?)\}', src, re.S)
    bg = ''
    if bg_candidates:
        bg_match = re.search(r'url\s*\(\s*["\']?([^"\')]+)', bg_candidates[0], re.I)
        if bg_match: bg = img_url(bg_match.group(1))
    p_about = tag_texts(about, 'p')
    p_hero = tag_texts(hero, 'p')
    p_contact = tag_texts(contact, 'p')
    result = {
        'title': first_tag_text(hero, 'h1'),
        'description': p_hero[0] if p_hero else '',
        'about_text': p_about[0] if p_about else '',
        'about_second_text': p_about[1] if len(p_about) > 1 else '',
        'contact_title': first_tag_text(contact, 'h2'),
        'contact_text': p_contact[0] if p_contact else '',
    }
    for i in range(3):
        result[f'service_{i+1}_title'] = service_field(i, 'h5')
        result[f'service_{i+1}_description'] = service_field(i, 'p')
    if english:
        result['hero_image'] = ''  # Preserve existing CSS background until editor uploads a photo.
        result['about_image'] = first_img(about)
        result['contact_image'] = bg
        for i, key in enumerate(GALLERIES):
            result[f'portfolio_{key}'] = img_url(portfolio_images[i]) if i < len(portfolio_images) else ''
        result['instagram_url'] = html.unescape(contact_link.group(1)) if contact_link else ''
        result['youtube_url'] = html.unescape(youtube_link.group(1)) if youtube_link else ''
    return result


def field(name: str, label: str, widget='string', optional=True) -> str:
    # Indented under `fields:` for file collection.
    s = f'          - label: "{label}"\n            name: "{name}"\n            widget: "{widget}"\n'
    if optional: s += '            required: false\n'
    return s


def home_fields(english: bool) -> str:
    fields = [
        ('title', 'Main Title / メインタイトル', 'string'),
        ('description', 'Hero Description / トップの説明', 'text'),
        ('about_text', 'About Me Text / 自己紹介', 'text'),
        ('about_second_text', 'About Me Additional Text / 追加文章', 'text'),
        ('contact_title', 'Contact Title / お問い合わせ見出し', 'string'),
        ('contact_text', 'Contact Description / お問い合わせ説明', 'text'),
    ]
    for i in range(1, 4):
        fields.append((f'service_{i}_title', f'Service {i} Title / サービス{i}名', 'string'))
        fields.append((f'service_{i}_description', f'Service {i} Description / サービス{i}説明', 'text'))
    if english:
        fields += [
            ('hero_image', 'Hero Background Photo / メイン背景', 'image'),
            ('about_image', 'About Photo / 自己紹介写真', 'image'),
            ('contact_image', 'Contact Background Photo / お問い合わせ背景', 'image'),
            ('instagram_url', 'Instagram URL', 'string'),
            ('youtube_url', 'YouTube URL', 'string'),
        ]
        for key in GALLERIES:
            fields.append((f'portfolio_{key}', f'Portfolio Cover: {key.title()}', 'image'))
    return ''.join(field(*item) for item in fields)


def gallery_entry(key: str) -> str:
    return f'''      - label: "{key.title()} Gallery / ギャラリー"
        name: "{key}"
        file: "content/galleries/{key}.json"
        fields:
''' + ''.join(field(*f) for f in [
        ('title_en', 'Title (English)', 'string'),
        ('title_jp', 'Title (Japanese)', 'string'),
        ('description_en', 'Description (English)', 'text'),
        ('description_jp', 'Description (Japanese)', 'text')
    ]) + '''          - label: "Photos / 写真の追加・削除・並び替え"
            name: "images"
            widget: "list"
            summary: "{{fields.image}}"
            fields:
              - label: "Photo"
                name: "image"
                widget: "image"
              - label: "Alt text / 写真の説明"
                name: "alt"
                widget: "string"
                required: false
'''


def config_yaml(site_id: str) -> str:
    return f'''backend:
  name: turbo-github
  turbo_site_id: {site_id}

media_folder: "img"
public_folder: "/img"

collections:
  - name: "pages"
    label: "Website Editor / サイト編集"
    files:
      - label: "Home Page (English)"
        name: "home"
        file: "content/home.json"
        fields:
''' + home_fields(True) + '''      - label: "Home Page (Japanese)"
        name: "home_jp"
        file: "content/home-jp.json"
        fields:
''' + home_fields(False) + ''.join(gallery_entry(key) for key in GALLERIES)


JS = r'''/* HAT Photography CMS bridge: loads JSON data, keeps the original Bootstrap layout. */
(() => {
  'use strict';
  const page = window.location.pathname.split('/').pop() || 'index.html';
  const isJP = page.endsWith('-jp.html');
  const galleryNames = {
    'animal_photography': 'animal',
    'people_events': 'people',
    'landscape_photography': 'landscape',
    'drone_aerial_photography': 'drone'
  };
  const prefix = page.replace(/-jp\.html$|\.html$/i, '');
  const galleryKey = galleryNames[prefix];

  async function readJSON(url) {
    const response = await fetch(url, {cache: 'no-cache'});
    if (!response.ok) throw new Error('CMS data missing: ' + url + ' (' + response.status + ')');
    return response.json();
  }
  function text(sel, value) {
    if (typeof value !== 'string' || !value.trim()) return;
    const el = document.querySelector(sel);
    if (el) el.textContent = value;
  }
  function image(sel, value) {
    if (typeof value !== 'string' || !value) return;
    const el = document.querySelector(sel);
    if (el) el.src = value;
  }
  function background(sel, value, gradient) {
    if (typeof value !== 'string' || !value) return;
    const el = document.querySelector(sel);
    if (el) el.style.backgroundImage = `${gradient}, url(${JSON.stringify(value)})`;
  }
  function safeSocial(value, site) {
    try {
      const u = new URL(value);
      return u.protocol === 'https:' && (u.hostname === site || u.hostname === 'www.' + site) ? u.href : null;
    } catch { return null; }
  }

  async function setHome() {
    const english = await readJSON('/content/home.json');
    const copy = isJP ? await readJSON('/content/home-jp.json') : english;
    text('.hero h1', copy.title);
    text('.hero p', copy.description);
    text('#about p:nth-of-type(1)', copy.about_text);
    text('#about p:nth-of-type(2)', copy.about_second_text);
    image('#about img', english.about_image);
    background('.hero', english.hero_image, 'linear-gradient(to right, rgba(0,0,0,0.6), transparent)');
    background('.contact', english.contact_image, 'linear-gradient(rgba(0,0,0,0.35), rgba(0,0,0,0.45))');

    // Bootstrap portfolio cards live in separate columns, so select in DOM order.
    const covers = [...document.querySelectorAll('#portfolio .portfolio-item img')];
    ['animal','people','landscape','drone'].forEach((key, idx) => {
      const value = english['portfolio_' + key];
      if (covers[idx] && value) covers[idx].src = value;
    });

    const serviceCards = [...document.querySelectorAll('#services .row > .col-md-4')];
    serviceCards.forEach((card, idx) => {
      const n = idx + 1;
      const h = card.querySelector('h5');
      const p = card.querySelector('p');
      if (h && typeof copy[`service_${n}_title`] === 'string' && copy[`service_${n}_title`].trim()) h.textContent = copy[`service_${n}_title`];
      if (p && typeof copy[`service_${n}_description`] === 'string' && copy[`service_${n}_description`].trim()) p.textContent = copy[`service_${n}_description`];
    });
    text('#contact h2', copy.contact_title);
    text('#contact p', copy.contact_text);
    const instagram = safeSocial(english.instagram_url, 'instagram.com');
    const youtube = safeSocial(english.youtube_url, 'youtube.com');
    if (instagram) document.querySelectorAll('a[href*="instagram.com"]').forEach(a => a.href = instagram);
    if (youtube) document.querySelectorAll('a[href*="youtube.com"]').forEach(a => a.href = youtube);
  }

  async function setGallery() {
    const data = await readJSON(`/content/galleries/${galleryKey}.json`);
    const language = isJP ? 'jp' : 'en';
    text('section.container.text-center.py-5 h1', data['title_' + language]);
    text('section.container.text-center.py-5 p', data['description_' + language]);
    if (!Array.isArray(data.images)) return;
    const grid = document.querySelector('section.container.pb-5 .row.g-3');
    if (!grid) return;
    const fragment = document.createDocumentFragment();
    data.images.forEach((entry, i) => {
      if (!entry || typeof entry.image !== 'string' || !entry.image.trim()) return;
      const col = document.createElement('div');
      col.className = 'col-6 col-lg-4';
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'gallery-item d-block w-100 p-0 border-0 bg-transparent';
      button.setAttribute('data-bs-toggle', 'modal');
      button.setAttribute('data-bs-target', '#photoModal');
      button.dataset.image = entry.image;
      const ratio = document.createElement('div');
      ratio.className = 'ratio ratio-4x3';
      const img = document.createElement('img');
      img.className = 'gallery-image';
      img.src = entry.image;
      img.alt = entry.alt || `${galleryKey} photo ${i+1}`;
      ratio.append(img);
      button.append(ratio);
      button.addEventListener('click', () => {
        const modal = document.getElementById('modalImage');
        if (modal) { modal.src = entry.image; modal.alt = img.alt; }
      });
      col.append(button);
      fragment.append(col);
    });
    grid.replaceChildren(fragment);
  }

  (galleryKey ? setGallery() : setHome())
    .catch(error => console.error('HAT CMS:', error));
})();
'''


def gallery_defaults(key: str, slug: str) -> dict:
    en = ROOT / f'{slug}.html'
    jp = ROOT / f'{slug}-jp.html'
    src_en = read_text(en) if en.exists() else ''
    src_jp = read_text(jp) if jp.exists() else ''
    def head(src: str) -> tuple[str,str]:
        section_match = re.search(r'<section\b[^>]*class\s*=\s*["\'][^"\']*\btext-center\b[^"\']*["\'][^>]*>(.*?)</section>', src, re.S|re.I)
        part = section_match.group(1) if section_match else src
        return first_tag_text(part, 'h1'), first_tag_text(part, 'p')
    te, de = head(src_en)
    tj, dj = head(src_jp)
    return {'title_en': te or key.title(), 'title_jp': tj or te or key.title(),
            'description_en': de, 'description_jp': dj,
            'images': [{'image': url, 'alt': f'{te or key.title()} {i+1}'}
                       for i, url in enumerate(old_images(src_en))]}


def install(apply: bool) -> None:
    if not CONFIG.exists():
        raise FileNotFoundError('admin/config.yml not found. Run from the photographer_introduction_github folder.')
    base = read_text(CONFIG)
    match = re.search(r'\bturbo_site_id\s*:\s*([0-9a-fA-F-]{36})', base)
    if not match:
        raise ValueError('This tool expects existing Decap Turbo site ID in admin/config.yml; no changes made.')
    if not (ROOT / 'index.html').exists():
        raise FileNotFoundError('Root index.html missing. Check current working folder.')

    print('Project:', ROOT)
    content = ROOT / 'content'
    source_en = read_text(ROOT / 'index.html')
    source_jp = read_text(ROOT / 'index-jp.html') if (ROOT / 'index-jp.html').exists() else ''
    for filename, defaults in (
        ('home.json', defaults_for_home(source_en, True)),
        ('home-jp.json', defaults_for_home(source_jp, False)),
    ):
        location = content / filename
        obj = existing_json(location)
        for k, v in defaults.items(): obj.setdefault(k, v)
        save_json(location, obj, apply)
    for key, slug in GALLERIES.items():
        location = content / 'galleries' / (key + '.json')
        obj = existing_json(location)
        for k, v in gallery_defaults(key, slug).items(): obj.setdefault(k, v)
        save_json(location, obj, apply)

    for page in ['index.html', 'index-jp.html'] + [
        x + suf + '.html' for x in GALLERIES.values() for suf in ['', '-jp']
    ]:
        path = ROOT / page
        if not path.exists():
            print('  Skipped missing page:', page)
            continue
        src = read_text(path)
        if MARKER in src:
            print('  Already connected:', page)
            continue
        match_body = re.search(r'</body\s*>', src, re.I)
        if not match_body:
            print('  Skipped page without </body>:', page)
            continue
        updated = src[:match_body.start()] + '\n' + MARKER + '\n' + src[match_body.start():]
        if apply:
            path.write_text(updated, encoding='utf-8')
        print('  Connected:', page)

    if apply:
        CONFIG.write_text(config_yaml(match.group(1)), encoding='utf-8')
        (ROOT / 'cms-site.js').write_text(JS, encoding='utf-8')
    print('  ' + ('Saved' if apply else 'Would generate') + ': admin/config.yml and cms-site.js')
    print('Finished. ' + ('Review git diff and publish using git.' if apply else 'Nothing changed; add --apply to make changes.'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Write changes to files (otherwise preview only)')
    opts = parser.parse_args()
    install(opts.apply)
