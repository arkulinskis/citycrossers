"""The organiser's toolkit (#toolkit): one screen for a hosted walk (meeting point, limit, waitlist, reminder, promise) and
saved templates that post next week's walk in two taps.

Free for every host: the toolkit itself and FREE_TEMPLATES saved templates. More templates are part of the one-time unlock,
checked here on the server (Lifetime.unlocked).
"""
from datetime import timedelta

import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from .common import (current_user, rid, by_id, now, aware, going_count, user_card, membership, show_up, spot_keys, col, set_col,
                     need_col, STOP_KINDS, PACES)
from .serial import planned_stops, walk_summary
from . import Lifetime, api_day, api_media

FREE_TEMPLATES = 3
MAX_TEMPLATES = 60


def _templates():
  try:
    return app_tables.walk_templates
  except AttributeError:  # not created yet (Schema Mismatch)
    return None


def _next_same_time(start):
  t = aware(start)
  while t < now() + timedelta(hours=2):
    t += timedelta(days=7)
  return t


def _template_dict(t):
  d = t['data'] or {}
  return {'id': rid(t), 'name': t['name'], 'title': d.get('title'), 'vibe': d.get('vibe'), 'pace': d.get('pace'),
          'km': d.get('km') or 0, 'duration_min': d.get('duration_min') or 0, 'max_walkers': d.get('max_walkers') or 8,
          'visibility': d.get('visibility') or 'friends', 'weekday': d.get('weekday'), 'time': d.get('time') or '09:30',
          'stops': [{'name': s.get('name'), 'kind': s.get('kind')} for s in d.get('stops') or []], 'used': t['used'] or 0,
          'crew': _crew_count(t)}


def _crew_count(t):
  src = t['source']
  if src is None or src['host'] != t['user']:
    return 0
  return len([m for m in app_tables.walk_members.search(walk=src, status='going') if m['user'] is not None and m['user'] != t['user']])


def _hosted(w, u):
  s = walk_summary(w, u)
  stops = planned_stops(w)
  keys = spot_keys(stops)
  people: dict = {'going': [], 'requested': [], 'waitlist': []}
  for m in sorted(app_tables.walk_members.search(walk=w), key=lambda m: aware(m['created']) or now()):
    if m['user'] is None or m['status'] not in people or m['user'] == u:
      continue
    c = user_card(m['user'])
    c['confirmed'] = bool(col(m, 'confirmed_at'))
    if m['status'] != 'going':
      su = show_up(m['user'])
      if su['total'] >= 3:
        c['show_up'] = su
      c['message'] = m['message'] or ''
    people[m['status']].append(c)
  s.update({
    'meeting_note': w['meeting_note'] or '', 'wear': col(w, 'wear') or '', 'promise': col(w, 'promise') or {},
    'remind_h': api_day.hours(w), 'remind_text': col(w, 'remind_text') or '', 'reminded': aware(col(w, 'reminded_at')),
    'people': people, 'call': api_day.call_dict(w), 'phase': api_day.phase(w), 'notes': api_media.note_count(w),
    'meet_at': stops[0]['name'] if stops else '', 'spots': keys,
  })
  return s


@anvil.server.callable(require_user=True)
def toolkit():
  u = current_user()
  walks = [w for w in app_tables.walks.search(tables.order_by('start', ascending=True), host=u) if w['status'] in api_day.ACTIVE]
  t = _templates()
  mine = list(t.search(tables.order_by('created', ascending=True), user=u)) if t is not None else []
  past = [w for w in app_tables.walks.search(tables.order_by('start', ascending=False), host=u, status='completed')][:6]
  return {'walks': [_hosted(w, u) for w in walks[:20]], 'templates': [_template_dict(x) for x in mine],
          'past': [{'id': rid(w), 'title': w['title']} for w in past],
          'free_templates': FREE_TEMPLATES, 'can_add': len(mine) < FREE_TEMPLATES or Lifetime.unlocked(u)}


@anvil.server.callable(require_user=True)
@tables.in_transaction
def toolkit_save(walk_id, fields):
  """Change what a host changes every week, without opening the planner: max_walkers, meeting_note, wear, promise,
  remind_h, remind_text. The time moves with weather_call, the route in the planner. Raising the limit lets the waitlist in."""
  from . import api_walks
  u = current_user()
  w = api_day.the_walk(walk_id)
  if w['host'] != u:
    raise Exception("Only the host can do that.")
  if w['status'] not in api_day.ACTIVE:
    raise Exception("This walk is already wrapped up.")
  fields = fields if isinstance(fields, dict) else {}
  if 'max_walkers' in fields:
    try:
      n = int(fields['max_walkers'])
    except (TypeError, ValueError):
      raise Exception("The limit should be a whole number.")
    low = max(going_count(w), 3 if w['visibility'] == 'public' else 2)
    if n < low:
      raise Exception(f"{going_count(w)} people are going, so the limit can't be lower." if n < going_count(w)
                      else "Leave room for at least %d walkers." % low)
    w['max_walkers'] = min(40, n)
    api_walks._promote_waitlist(w)
  if 'meeting_note' in fields:
    w['meeting_note'] = (fields['meeting_note'] or '').strip()[:300]
  if 'wear' in fields:
    need_col(w, 'wear', (fields['wear'] or '').strip()[:200])
  if 'promise' in fields:
    need_col(w, 'promise', api_day.clean_promise(fields['promise']))
  if 'remind_h' in fields:
    need_col(w, 'remind_h', api_day.clean_hours(fields['remind_h']))
  if 'remind_text' in fields:
    need_col(w, 'remind_text', (fields['remind_text'] or '').strip()[:200])
  w['updated'] = now()
  return _hosted(w, u)


@anvil.server.callable(require_user=True)
@tables.in_transaction
def template_save(walk_id, name):
  """Keep a walk I host (or hosted) as a template."""
  u = current_user()
  w = api_day.the_walk(walk_id)
  if w['host'] != u:
    raise Exception("You can only save walks you host.")
  t = _templates()
  if t is None:
    raise Exception(api_media.OFF)
  n = len(t.search(user=u))
  if n >= FREE_TEMPLATES and not Lifetime.unlocked(u):
    raise Exception("LIFETIME_REQUIRED")
  if n >= MAX_TEMPLATES:
    raise Exception(f"{MAX_TEMPLATES} templates is the limit. Delete one you don't use.")
  from .common import local_start
  local, _label = local_start(w)
  data = {
    'title': w['title'], 'description': w['description'] or '', 'pace': w['pace'] or 'steady', 'vibe': w['vibe'] or 'urban',
    'tags': list(w['tags'] or []), 'max_walkers': int(w['max_walkers'] or 8), 'visibility': w['visibility'] or 'friends',
    'approval_required': bool(w['approval_required']), 'city': w['city'] or '', 'meeting_note': w['meeting_note'] or '',
    'promise': col(w, 'promise') or {}, 'wear': col(w, 'wear') or '', 'remind_h': api_day.hours(w),
    'remind_text': col(w, 'remind_text') or '', 'km': w['distance_km'] or 0, 'duration_min': w['duration_min'] or 0,
    'weekday': local.weekday() if local else 5, 'time': '%02d:%02d' % (local.hour, local.minute) if local else '09:30',
    'stops': [{'name': s['name'], 'kind': s['kind'] if s['kind'] in STOP_KINDS else 'rest', 'lat': s['lat'], 'lng': s['lng'],
               'place_id': rid(s['place']) if s['place'] is not None else None, 'note': s['note'] or ''}
              for s in planned_stops(w)],
  }
  row = t.add_row(user=u, name=((name or '').strip() or w['title'])[:60], data=data, source=w, created=now(), used=0)
  return rid(row)


def _my_template(u, template_id):
  t = _templates()
  row = by_id(t, template_id) if t is not None else None
  if row is None or row['user'] != u:
    raise Exception("That template is gone.")
  return row


@anvil.server.callable(require_user=True)
def template_delete(template_id):
  _my_template(current_user(), template_id).delete()
  return True


@anvil.server.callable(require_user=True)
def template_post(template_id, start, tz=None, invite_crew=False):
  """Post a walk from a template on a new date. Voice notes come along, and last time's crew when asked."""
  from . import api_walks
  u = current_user()
  row = _my_template(u, template_id)
  data = dict(row['data'] or {})
  data['start'] = start
  if data.get('pace') not in PACES:
    data['pace'] = 'steady'
  if isinstance(tz, dict):
    data['tz_name'], data['tz_offset'] = tz.get('name'), tz.get('offset')
  src = row['source']
  if src is not None and src['host'] == u:
    data['copy_of'], data['invite_crew'] = rid(src), bool(invite_crew)
  wid = api_walks.make_walk(u, data)
  row.update(used=(row['used'] or 0) + 1, last_used=now(), source=by_id(app_tables.walks, wid))
  return wid
