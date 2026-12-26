"""The city crossing map (#city): the city in squares, each one coloured in once you have walked through it.

What counts, honestly: a walk's plan has straight lines between stops, so exact streets can't be known. The map colours the
map squares (web map zoom 17, about 200 m wide) that the planned line of a completed walk runs through, and only for people
the roll call says came, only for the part they walked. A GPX file a person adds is read in their own browser: it leaves out
the first and last 300 metres (that is where people live) and sends only the list of squares, never the track.
Mine: private, only for me. Club: completed public walks with at least CLUB_MIN people; group routes only, no names, no files.
"""
import math

import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from .common import current_user, rid, by_id, now, aware, haversine, part_of_route, col
from .serial import planned_stops
from . import Lifetime, api_media

ZOOM = 17
CLUB_MIN = 3
FREE_FILES = 5
MAX_FILES = 200
MAX_CELLS = 4000


def cell(lat, lng):
  n = 2 ** ZOOM
  lat = max(-85.0, min(85.0, lat))
  x = int((lng + 180.0) / 360.0 * n)
  y = int((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n)
  return x, y


def cells_of(stops):
  """The squares a planned route runs through (a look every 30 m along the line)."""
  out = []
  seen = set()
  for a, b in zip(stops, stops[1:]):
    steps = max(1, int(haversine(a['lat'], a['lng'], b['lat'], b['lng']) * 1000 / 30))
    for i in range(min(steps, 5000) + 1):
      f = i / float(min(steps, 5000))
      c = cell(a['lat'] + (b['lat'] - a['lat']) * f, a['lng'] + (b['lng'] - a['lng']) * f)
      if c not in seen:
        seen.add(c)
        out.append(c)
  return out


def _tracks():
  try:
    return app_tables.city_tracks
  except AttributeError:  # not created yet (Schema Mismatch)
    return None


def _flat(cells):
  return ['%d:%d' % c for c in cells]


@anvil.server.callable(require_user=True)
def city_map():
  u = current_user()
  mine: dict = {}
  walks = []
  rows = [m for m in app_tables.walk_members.search(user=u, status='going') if m['walk'] is not None and m['walk']['status'] == 'completed']
  rows.sort(key=lambda m: aware(m['walk']['start']) or now())
  for m in rows:
    cs = cells_of(part_of_route(planned_stops(m['walk']), m))
    new = [c for c in cs if c not in mine]
    for c in new:
      mine[c] = 1
    walks.append({'id': rid(m['walk']), 'title': m['walk']['title'], 'squares': len(cs), 'new': len(new), 'start': aware(m['walk']['start'])})
  t = _tracks()
  files = []
  for r in (t.search(tables.order_by('created', ascending=True), user=u) if t is not None else []):
    cs = [tuple(int(v) for v in c.split(':')) for c in (r['cells'] or [])]
    new = [c for c in cs if c not in mine]
    for c in new:
      mine[c] = 1
    files.append({'id': rid(r), 'name': r['name'] or 'GPX file', 'squares': len(cs), 'new': len(new)})
  club: dict = {}
  n_club = 0
  for w in app_tables.walks.search(status='completed', visibility='public'):
    if w['is_demo'] or len(app_tables.walk_members.search(walk=w, status='going')) < CLUB_MIN:
      continue
    n_club += 1
    for c in cells_of(planned_stops(w)):
      club[c] = 1
  return {'zoom': ZOOM, 'mine': _flat(mine), 'club': _flat(club), 'walks': list(reversed(walks)), 'files': files,
          'club_walks': n_club, 'free_files': FREE_FILES, 'can_add': len(files) < FREE_FILES or Lifetime.unlocked(u)}


@anvil.server.callable(require_user=True)
@tables.in_transaction
def add_track(name, cells, km=0):
  """Squares from a GPX file (worked out in the browser; the track itself is never sent)."""
  u = current_user()
  t = _tracks()
  if t is None:
    raise Exception(api_media.OFF)
  n = len(t.search(user=u))
  if n >= FREE_FILES and not Lifetime.unlocked(u):
    raise Exception("LIFETIME_REQUIRED")
  if n >= MAX_FILES:
    raise Exception(f"{MAX_FILES} files is the limit.")
  top = 2 ** ZOOM
  clean = []
  for c in list(cells or [])[:MAX_CELLS + 1]:
    parts = str(c).split(':')
    if len(parts) != 2 or not all(p.isdigit() and int(p) < top for p in parts):
      raise Exception("That file couldn't be read.")
    clean.append('%d:%d' % (int(parts[0]), int(parts[1])))
  clean = sorted(set(clean))
  if not clean:
    raise Exception("After leaving out the first and last 300 metres there was nothing left in that file.")
  if len(clean) > MAX_CELLS:
    raise Exception("That file is longer than one map can take. Split it into days.")
  try:
    km = max(0.0, min(2000.0, float(km or 0)))
  except (TypeError, ValueError):
    km = 0.0
  t.add_row(user=u, name=(str(name or '').strip() or 'GPX file')[:60], cells=clean, km=round(km, 1), created=now())
  return len(clean)


@anvil.server.callable(require_user=True)
def delete_track(track_id):
  u = current_user()
  t = _tracks()
  r = by_id(t, track_id) if t is not None else None
  if r is None or r['user'] != u:
    raise Exception("That file is gone.")
  r.delete()
  return True
