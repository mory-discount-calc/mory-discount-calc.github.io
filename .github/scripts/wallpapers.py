#!/usr/bin/env python3
"""Keep cmix/wallpapers.json in step with the pictures in cmix/walls.

Runs on every push that touches cmix/walls/**. For each wallpaper picture that has no
entry yet it makes a 1440px-wide thumbnail next to it and appends an entry, and it re-makes
any thumbnail that is narrower than the size it now makes. A picture that
was deleted from cmix/walls loses its entry, its thumbnail goes with it, and the rest are
renumbered so the list is always w1..wN with no gaps, in the same order. Renumbering is
idempotent: when nothing changed, nothing is written and nothing is committed.

Each entry also carries a "seq": its place in the upload order, never reused and never renumbered.
The app puts the pictures whose seq is above the release's own baseline on top of the grid, newest
first, and leaves everything else in the order this file has.
"""
import json
import os
import re
import subprocess
import sys

from PIL import Image

try:  # iPhone photos arrive as HEIC; this lets Pillow open them
    import pillow_heif
    pillow_heif.register_heif_opener()
except Exception:  # pragma: no cover - the workflow installs it, this is only a safety net
    print('pillow-heif not available; HEIC uploads will be skipped')

WALLS = 'cmix/walls'
JSON_PATH = 'cmix/wallpapers.json'
BASE = 'https://mory-discount-calc.github.io/cmix/walls/'
THUMB_WIDTH = 1440
IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.webp', '.heic', '.heif'}
ID_RE = re.compile(r'^w(\d+)$')


def url_for(name):
    """Absolute URL with the filename percent-encoded, spaces and non-ASCII included."""
    from urllib.parse import quote
    return BASE + quote(name, safe='')


def is_thumb(name):
    return os.path.splitext(name)[0].endswith('_thumb')


def added_at(path):
    """Unix time of the commit that first added this file, so new pictures keep push order."""
    try:
        out = subprocess.run(['git', 'log', '--diff-filter=A', '--format=%ct', '--', path],
                             capture_output=True, text=True, check=False).stdout.split()
        return int(out[-1]) if out else 0
    except Exception:
        return 0


def main():
    if not os.path.isdir(WALLS):
        print('no %s directory, nothing to do' % WALLS)
        return 0

    try:
        with open(JSON_PATH, 'r', encoding='utf-8') as fh:
            doc = json.load(fh)
    except Exception:
        doc = {'items': []}
    if not isinstance(doc, dict) or not isinstance(doc.get('items'), list):
        doc = {'items': []}
    items = doc['items']

    # 0a. one time: every entry gets its place in the upload order, so a picture added after the
    # release can sit on top of the list without the pictures already there ever moving. The next
    # number is kept in the document, so a deleted picture's number is never handed to another one.
    next_seq = doc.get('next_seq')
    if not isinstance(next_seq, int):
        next_seq = max([it.get('seq', 0) for it in items if isinstance(it, dict)] + [0]) + 1
    changed_seq = False
    for i, it in enumerate(items):
        if isinstance(it, dict) and not isinstance(it.get('seq'), int):
            it['seq'] = i + 1
            changed_seq = True

    known = {it.get('full') for it in items if isinstance(it, dict)}

    files = sorted(os.listdir(WALLS))
    pictures = [f for f in files
                if os.path.splitext(f)[1].lower() in IMAGE_EXTS and not is_thumb(f)]

    # 0. a picture deleted from cmix/walls loses its entry, and its thumbnail goes with it
    on_disk = {url_for(f) for f in pictures}
    kept = [it for it in items if not isinstance(it, dict) or it.get('full') in on_disk]
    gone = [it for it in items if isinstance(it, dict) and it.get('full') not in on_disk]
    dropped_thumbs = set()
    for it in gone:
        print('dropped entry %s: %s is no longer in %s' % (it.get('id'), it.get('full'), WALLS))
    still_used = {k.get('thumb') for k in kept}
    for it in gone:
        thumb = it.get('thumb')
        if not thumb or thumb in still_used:
            continue
        from urllib.parse import unquote
        name = unquote(thumb.rsplit('/', 1)[-1])
        path = os.path.join(WALLS, name)
        if os.path.exists(path):
            try:
                os.remove(path)
                dropped_thumbs.add(name)
                print('removed its thumbnail %s' % name)
            except OSError as e:
                print('could not remove %s: %s' % (name, e))
    items = kept

    # 1. repair a missing thumbnail for any entry that is already listed
    for it in items:
        if not isinstance(it, dict) or not it.get('thumb'):
            continue
        thumb_name = it['thumb'].rsplit('/', 1)[-1]
        try:
            from urllib.parse import unquote
            thumb_name = unquote(thumb_name)
        except Exception:
            pass
        thumb_path = os.path.join(WALLS, thumb_name)
        full_name = unquote(it['full'].rsplit('/', 1)[-1])
        full_path = os.path.join(WALLS, full_name)
        if not os.path.exists(full_path):
            continue
        missing = not os.path.exists(thumb_path)
        if missing or thumb_too_small(thumb_path):
            try:
                make_thumb(full_path, thumb_path)
                print('%s thumbnail for existing entry %s'
                      % ('made missing' if missing else 're-made too small', it.get('id')))
            except Exception as e:
                print('could not make a thumbnail for %s: %s' % (full_name, e))

    # 2. append entries for pictures that have none
    known = {it.get('full') for it in items if isinstance(it, dict)}
    new = [f for f in pictures if url_for(f) not in known]
    new.sort(key=lambda f: (added_at(os.path.join(WALLS, f)), f))

    if not new:
        print('nothing new in %s' % WALLS)

    for name in new:
        stem = os.path.splitext(name)[0]
        thumb_name = stem + '_thumb.jpg'
        thumb_path = os.path.join(WALLS, thumb_name)
        if not os.path.exists(thumb_path):
            try:
                make_thumb(os.path.join(WALLS, name), thumb_path)
            except Exception as e:
                print('could not read %s, skipped: %s' % (name, e))
                continue
        items.append({
            'id': '',
            'thumb': url_for(thumb_name),
            'full': url_for(name),
            'seq': next_seq,
        })
        print('added %s (seq %d)' % (name, next_seq))
        next_seq += 1

    # 3. renumber so the list is w1..wN with no gaps, in the order it already has
    changed = bool(new) or bool(gone) or bool(dropped_thumbs) or changed_seq
    for i, it in enumerate(items):
        want = 'w%d' % (i + 1)
        if it.get('id') != want:
            print('renumbered %s -> %s' % (it.get('id'), want))
            it['id'] = want
            changed = True

    if not changed:
        print('%s is already up to date' % JSON_PATH)
        return 0

    doc['items'] = items
    doc['next_seq'] = next_seq
    with open(JSON_PATH, 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
        fh.write('\n')
    print('wrote %s with %d entries' % (JSON_PATH, len(items)))
    return 0


def make_thumb(src, dst):
    """A preview the size of a wide phone's screen: 1440 wide, so an opened wallpaper is drawn at its
    own size on a 1440-wide screen instead of being stretched up from 1080. The uploaded file itself
    is never touched, and a picture narrower than 1440 is only ever left at its own width."""
    im = Image.open(src)
    if im.mode not in ('RGB', 'L'):
        im = im.convert('RGB')
    w, h = im.size
    if w > THUMB_WIDTH:
        im = im.resize((THUMB_WIDTH, max(1, round(h * THUMB_WIDTH / w))), Image.LANCZOS)
    im.save(dst, 'JPEG', quality=80, optimize=True, progressive=True)


def thumb_too_small(dst):
    """True when the thumbnail on disk is narrower than the size this script now makes."""
    try:
        with Image.open(dst) as im:
            return im.width < THUMB_WIDTH
    except Exception:
        return True


if __name__ == '__main__':
    sys.exit(main())
