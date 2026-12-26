"""Pictures of the walk and the host's voice notes: who may add, see, hear and remove them, and how long they stay.

Photos (table walk_photos): one shared album per walk, for the people the host's roll call says came. It opens with the
roll call and closes ALBUM_DAYS later: from then on nobody can open a picture, and the file is erased by the next visit of
anybody (sweep; the app has no timer). The browser redraws every picture before sending it, which drops the place and
camera data; the server strips the same blocks again. Anyone in the album can take any picture down, at once and for good.
Voice notes (table walk_notes): the host's short recordings at a stop, for people going. Erased NOTE_DAYS after the walk.
Addresses: every link names the person it was made for and is signed; it stops working within half an hour. Each time a
file is asked for, the server looks up again whether that person may have it.
"""
import hashlib
import hmac
import re
import secrets
from datetime import timedelta

import anvil
import anvil.server
import anvil.tables as tables
import anvil.tables.query as q
from anvil.tables import app_tables

from .common import (current_user, rid, by_id, now, aware, public_name, notify, membership, spot_keys, col, set_col)
from .serial import planned_stops
from . import api_day

ALBUM_DAYS = 30
NOTE_DAYS = 30
MAX_PHOTO = 3 * 1024 * 1024
MAX_AUDIO = 3 * 1024 * 1024
MAX_SECONDS = 90
PHOTOS_EACH, PHOTOS_WALK = 12, 120
NOTES_WALK = 12
LINK_SECONDS = 900
KEY_RE = re.compile(r'^[A-Za-z0-9_-]{20,40}$')
OFF = "This part isn't switched on yet. Please try again later."
_secret: dict = {}


def _table(name):
  try:
    return getattr(app_tables, name)
  except AttributeError:  # not created yet (Schema Mismatch)
    return None


# ---------------------------------------------------------------- signed links
@tables.in_transaction
def _get_secret():
  row = app_tables.app_settings.get(key='media_link_secret')
  if row is None:
    row = app_tables.app_settings.add_row(key='media_link_secret', value=secrets.token_urlsafe(32))
  return row['value']


def _sign(kind, key, uid, end):
  if 'v' not in _secret:
    _secret['v'] = str(_get_secret())
  return hmac.new(_secret['v'].encode(), f'{kind}.{key}.{uid}.{end}'.encode(), hashlib.sha256).hexdigest()[:32]


def _link(kind, key, u):
  """The same address for a quarter of an hour (so a refresh doesn't load it again), dead within half an hour."""
  end = (int(now().timestamp()) // LINK_SECONDS + 2) * LINK_SECONDS
  return '/_/api/walk-media/%s.%s.%s.%d.%s' % (kind, key, rid(u), end, _sign(kind, key, rid(u), end))


def _open_link(text):
  parts = str(text or '').split('.')
  if len(parts) != 5 or parts[0] not in ('p', 'v') or not KEY_RE.match(parts[1]) or not re.match(r'^\d{9,11}$', parts[3]):
    return None
  kind, key, uid, end, sig = parts
  if int(end) < now().timestamp() or not hmac.compare_digest(sig, _sign(kind, key, uid, int(end))):
    return None
  who = by_id(app_tables.users, uid)
  return (kind, key, who) if who is not None and who['enabled'] is not False else None


# ---------------------------------------------------------------- checking uploads
def strip_jpeg(raw):
  """The picture without its APP1-APP15 and comment blocks (place, camera, date, editing history). None if it is no JPEG."""
  if raw[:2] != b'\xff\xd8':
    return None
  out, i = bytearray(b'\xff\xd8'), 2
  while i + 4 <= len(raw):
    if raw[i] != 0xFF:
      return None
    mark = raw[i + 1]
    if mark == 0xFF:
      i += 1
      continue
    if mark == 0xDA:  # the picture itself starts: copy the rest up to its end mark
      end = raw.rfind(b'\xff\xd9')
      if end < i:
        return None
      return bytes(out + raw[i:end + 2])
    size = int.from_bytes(raw[i + 2:i + 4], 'big')
    if size < 2 or i + 2 + size > len(raw):
      return None
    if not (0xE1 <= mark <= 0xEF or mark == 0xFE):
      out += raw[i:i + 2 + size]
    i += 2 + size
  return None


def _photo(media):
  if not isinstance(media, anvil.Media):
    raise Exception("The picture didn't arrive. Please try again.")
  if (media.length or 0) > MAX_PHOTO:
    raise Exception("That picture is too big. Please try a smaller one.")
  clean = strip_jpeg(media.get_bytes())
  if clean is None or len(clean) < 200:
    raise Exception("That file isn't a picture we can use.")
  return anvil.BlobMedia('image/jpeg', clean, name='walk.jpg')


def _audio(media, seconds):
  if not isinstance(media, anvil.Media):
    raise Exception("The recording didn't arrive. Please try again.")
  ctype = (media.content_type or '').split(';')[0].strip().lower()
  if ctype == 'video/webm':  # some browsers label sound-only WebM as video
    ctype = 'audio/webm'
  if ctype not in ('audio/webm', 'audio/mp4', 'audio/ogg', 'audio/mpeg', 'audio/wav', 'audio/x-m4a', 'audio/aac'):
    raise Exception("That isn't a sound recording.")
  size = media.length or 0
  if size < 200:
    raise Exception("The recording was empty. Check the microphone and try again.")
  if size > MAX_AUDIO:
    raise Exception("That recording is too long. Keep it under a minute and a half.")
  try:
    secs = max(0.0, min(float(MAX_SECONDS), float(seconds)))
  except (TypeError, ValueError):
    secs = 0.0
  return anvil.BlobMedia(ctype, media.get_bytes(), name='voice'), round(secs, 1)


# ---------------------------------------------------------------- the album
def came(w, u):
  """The roll call says this person was there."""
  m = membership(w, u) if w is not None and u is not None else None
  return bool(m is not None and m['status'] == 'going' and w['status'] == 'completed')


def album_end(w):
  end = aware(col(w, 'album_until'))
  if end is None and w['status'] == 'completed' and w['completed_at'] is not None:
    end = aware(w['completed_at']) + timedelta(days=ALBUM_DAYS)  # finished before albums existed
  return end


def _album_open(w):
  end = album_end(w)
  return end is not None and end > now()


@anvil.server.callable(require_user=True)
def walk_album(walk_id):
  """{'open', 'until', 'photos': [...]}; an error for anyone who wasn't there."""
  u = current_user()
  w = api_day.the_walk(walk_id)
  if not came(w, u):
    raise Exception("The album is only for the people who walked.")
  t = _table('walk_photos')
  out = []
  if t is not None and _album_open(w):
    for p in t.search(tables.order_by('created', ascending=True), walk=w):
      if p['photo'] is not None:
        out.append({'id': rid(p), 'url': _link('p', p['key'], u), 'caption': p['caption'] or '',
                    'by': public_name(p['user']), 'mine': p['user'] == u})
  return {'open': _album_open(w), 'until': album_end(w), 'photos': out, 'ready': t is not None,
          'left': max(0, PHOTOS_EACH - len([x for x in out if x['mine']]))}


@anvil.server.callable(require_user=True)
@tables.in_transaction
def add_photo(walk_id, media, caption=''):
  u = current_user()
  w = api_day.the_walk(walk_id)
  if not came(w, u):
    raise Exception("The album is only for the people who walked.")
  t = _table('walk_photos')
  if t is None:
    raise Exception(OFF)
  if not _album_open(w):
    raise Exception("This album has closed.")
  if len(t.search(walk=w, user=u)) >= PHOTOS_EACH:
    raise Exception(f"That's your {PHOTOS_EACH} pictures for this walk. Take one down to add another.")
  if len(t.search(walk=w)) >= PHOTOS_WALK:
    raise Exception("This album is full.")
  t.add_row(walk=w, user=u, photo=_photo(media), key=secrets.token_urlsafe(18), caption=(caption or '').strip()[:120],
            created=now(), delete_after=album_end(w))
  return True


@anvil.server.callable(require_user=True)
def take_down_photo(photo_id):
  """Anyone who walked can take any picture down: they may be in it. It is erased at once; nobody is told who did it."""
  u = current_user()
  t = _table('walk_photos')
  p = by_id(t, photo_id) if t is not None else None
  if p is None:
    return True
  w, by = p['walk'], p['user']
  if not came(w, u):
    raise Exception("The album is only for the people who walked.")
  p.delete()
  if by is not None and by != u:
    notify(by, 'photo', f"A picture you added to “{w['title']}” was taken down by someone who was there.",
           link='walk/' + rid(w), walk=w)
  return True


# ---------------------------------------------------------------- voice notes
def note_count(w):
  t = _table('walk_notes')
  if t is None:
    return 0
  keys = set(spot_keys(planned_stops(w)))
  return len([n for n in t.search(walk=w) if n['spot'] in keys])


def notes_for(w, u):
  """The voice notes with addresses for this person (only call it for the host or someone going)."""
  t = _table('walk_notes')
  if t is None:
    return []
  return [{'id': rid(n), 'spot': n['spot'], 'spot_name': n['spot_name'] or '', 'title': n['title'] or '',
           'words': n['words'] or '', 'seconds': n['seconds'] or 0, 'url': _link('v', n['key'], u) if n['audio'] is not None else None}
          for n in t.search(tables.order_by('created', ascending=True), walk=w)]


@anvil.server.callable(require_user=True)
@tables.in_transaction
def add_note(walk_id, spot, title, words='', media=None, seconds=0):
  """The host pins a short story to a stop: a recording, the words, or both."""
  u = current_user()
  w = api_day.the_walk(walk_id)
  if w['host'] != u:
    raise Exception("Only the host can pin voice notes.")
  if w['status'] not in api_day.ACTIVE:
    raise Exception("This walk is already wrapped up.")
  t = _table('walk_notes')
  if t is None:
    raise Exception(OFF)
  names = api_day.spot_names(w)
  if spot not in names:
    raise Exception("Pick a stop on the route.")
  if len(t.search(walk=w)) >= NOTES_WALK:
    raise Exception(f"{NOTES_WALK} notes is the limit for one walk.")
  title, words = (title or '').strip()[:80], (words or '').strip()[:600]
  if media is None and len(words) < 3:
    raise Exception("Record something, or write a few words.")
  audio, secs = _audio(media, seconds) if media is not None else (None, 0)
  t.add_row(walk=w, user=u, spot=spot, spot_name=names[spot], title=title or names[spot], words=words, audio=audio,
            seconds=secs, key=secrets.token_urlsafe(18), created=now())
  return True


@anvil.server.callable(require_user=True)
def delete_note(note_id):
  u = current_user()
  t = _table('walk_notes')
  n = by_id(t, note_id) if t is not None else None
  if n is None:
    return True
  if n['walk'] is None or n['walk']['host'] != u:
    raise Exception("Only the host can remove voice notes.")
  n.delete()
  return True


def copy_notes(src, w):
  """"Host again" keeps the voice notes whose stops are still on the route (same host only: the caller checks)."""
  t = _table('walk_notes')
  if t is None:
    return
  keys = set(spot_keys(planned_stops(w)))
  for n in list(t.search(walk=src)):
    if n['spot'] in keys:
      t.add_row(walk=w, user=n['user'], spot=n['spot'], spot_name=n['spot_name'], title=n['title'], words=n['words'],
                audio=n['audio'], seconds=n['seconds'], key=secrets.token_urlsafe(18), created=now())


# ---------------------------------------------------------------- the files
def _missing():
  return anvil.server.HttpResponse(404, 'Not found', headers={'Content-Type': 'text/plain', 'Cache-Control': 'no-store'})


def _ranged(raw, header):
  """Safari and iPhones won't play sound without byte ranges."""
  m = re.match(r'^bytes=(\d*)-(\d*)$', (header or '').strip())
  n = len(raw)
  if not m or (not m.group(1) and not m.group(2)):
    return 200, raw, {}
  if m.group(1):
    a = int(m.group(1))
    b = min(int(m.group(2)), n - 1) if m.group(2) else n - 1
  else:
    a, b = max(0, n - int(m.group(2))), n - 1
  if a >= n or a > b:
    return 416, b'', {'Content-Range': 'bytes */%d' % n}
  return 206, raw[a:b + 1], {'Content-Range': 'bytes %d-%d/%d' % (a, b, n)}


@anvil.server.http_endpoint('/walk-media/:name')
def walk_media(name='', **kw):
  got = _open_link(name)
  if got is None:
    return _missing()
  kind, key, who = got
  t = _table('walk_photos' if kind == 'p' else 'walk_notes')
  row = t.get(key=key) if t is not None else None
  w = row['walk'] if row is not None else None
  if row is None or w is None:
    return _missing()
  headers = {'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer'}
  if kind == 'p':
    if row['photo'] is None or not came(w, who) or not _album_open(w):
      return _missing()
    headers['Content-Type'] = 'image/jpeg'
    return anvil.server.HttpResponse(200, anvil.BlobMedia('image/jpeg', row['photo'].get_bytes()), headers=headers)
  m = membership(w, who)
  if row['audio'] is None or not (w['host'] == who or (m is not None and m['status'] == 'going')):
    return _missing()
  ctype = row['audio'].content_type or 'audio/webm'
  req = getattr(anvil.server, 'request', None)
  asked = (getattr(req, 'headers', None) or {}) if req is not None else {}
  status, body, extra = _ranged(row['audio'].get_bytes(), asked.get('range'))
  headers.update({'Content-Type': ctype, 'Accept-Ranges': 'bytes'})
  headers.update(extra)
  return anvil.server.HttpResponse(status, anvil.BlobMedia(ctype, body), headers=headers)


# ---------------------------------------------------------------- what goes, goes
def sweep():
  """Erase what is past its date, whichever walk it belongs to (called when someone opens a walk or Discover)."""
  t = now()
  try:
    photos = _table('walk_photos')
    if photos is not None:
      for p in photos.search(delete_after=q.less_than_or_equal_to(t)):
        p.delete()
    old = t - timedelta(days=api_day.HOME_DAYS)
    for m in app_tables.walk_members.search(home_safe_at=q.less_than(old)):
      m['home_safe_at'] = None
    orders = _table('walk_orders')
    for r in (orders.search(updated=q.less_than(old)) if orders is not None else []):
      w = r['walk']  # an order made early for a walk still ahead stays
      if w is None or w['status'] not in api_day.ACTIVE or aware(w['start']) < old:
        r.delete()
    notes = _table('walk_notes')
    for n in (notes.search(created=q.less_than(t - timedelta(days=NOTE_DAYS))) if notes is not None else []):
      w = n['walk']
      if w is None or w['status'] == 'cancelled' or (w['start'] is not None and aware(w['start']) < t - timedelta(days=NOTE_DAYS)):
        n.delete()
  except Exception as e:  # never blocks opening a walk; a missing column before the schema is accepted ends here too
    print('sweep failed: %r' % (e,))
