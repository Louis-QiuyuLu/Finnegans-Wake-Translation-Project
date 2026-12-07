"""Validate page/role recordings independently of translated segment IDs."""
from html import escape
import os
import re
from scripts.audio_source import prepare_queue, ROLES

ROLE_ORDER = {r: i for i, r in enumerate(ROLES)}
BOOK_ORDER = {'I': 1, 'II': 2, 'III': 3, 'IV': 4}

def track_sort_key(t):
    b = t.get('source_binding', {})
    bk = BOOK_ORDER.get(b.get('book'), 99)
    cid = b.get('chapter', '')
    ch_num = int(cid.split('.')[1]) if '.' in cid else 1
    page = int(b.get('page', 0))
    role = ROLE_ORDER.get(b.get('role'), 99)
    start = int(b.get('start', 0))
    return (bk, ch_num, page, role, start, t.get('segment_id', ''))

def validate_tracks(data):
    tracks = data.get('source_audio', [])
    if not tracks:
        return []
    expected = {}
    errors = []
    seen = set()
    for book in sorted({t.get('source_binding', {}).get('book', '') for t in tracks}):
        try:
            q = prepare_queue(data['chapters'], book)
            for item in q['items']:
                expected[item['id']] = {'kind': q['kind'], 'book': book, **item, **q['sources'][item['chapter']]}
        except (ValueError, KeyError, TypeError) as exc:
            errors.append('source audio source invalid: ' + str(exc))
    for t in tracks:
        sid = t.get('segment_id')
        binding = expected.get(sid)
        if not binding or sid in seen or t.get('file') != sid + '.mp3' or t.get('source_binding') != binding or t.get('original_sha256') != binding['original_sha256']:
            errors.append('invalid, stale or duplicate source audio: ' + str(sid))
        seen.add(sid)
    return errors

def render_tracks(chapter, data):
    tracks = [t for t in data.get('source_audio', []) if t.get('source_binding', {}).get('chapter') == chapter['id']]
    if not tracks:
        return ''
    tracks = sorted(tracks, key=track_sort_key)
    repository = data.get('config', {}).get('repository', 'https://github.com/example/book').rstrip('/').split('github.com/')[-1]
    roles = {'main': '正文', 'left': '左旁注', 'right': '右旁注', 'footnotes': '原作脚注'}
    items = []
    commit_or_ref = os.environ.get('GITHUB_SHA') or data['config'].get('audio_ref', '')
    if not re.fullmatch(r'[0-9a-f]{40}', commit_or_ref):
        raise ValueError('source audio requires a full commit SHA')
    for t in tracks:
        b = t['source_binding']
        label = f"第 {b['page']} 页 · {roles[b['role']]} · {b['id'].rsplit('-', 1)[-1]}"
        url = 'https://raw.githubusercontent.com/' + repository + '/' + commit_or_ref + '/audio/' + t['file']
        items.append('<li><a href="#source-page-' + str(b['page']).zfill(3) + '">' + escape(label) + '</a><audio controls preload="none" aria-label="' + escape(label, quote=True) + '"><source src="' + escape(url, quote=True) + '" type="audio/mpeg">浏览器不支持音频播放。</audio><span class="audio-feedback" role="status" aria-live="polite"></span></li>')
    remaining = ""
    if len(items) > 1:
        remaining = (
            '<details class="source-recordings-more">'
            f'<summary>展开其余 {len(items) - 1} 轨</summary>'
            '<ol start="2">' + ''.join(items[1:]) + '</ol></details>'
        )
    return (
        '<section class="source-recordings" aria-labelledby="source-recordings-heading">'
        f'<h2 id="source-recordings-heading">英文逐页朗读 · {len(items)} 轨</h2>'
        '<p class="audio-label">GPT-SoVITS · 重返未来1999 瓦尔汀 · 默认 1×。生造词采用近似读音。</p>'
        '<ol class="source-recordings-first">' + items[0] + '</ol>'
        + remaining + '</section>'
    )
