"""The day of the walk: what the host promises, the weather call, live stop times, home safe and the group order.

Who sees what (every function checks it here, the pages only draw):
  - the pace promise, what to wear and the weather call are the host's own words: anyone who can open the walk;
  - live progress and the host's shared position: only the host and people going, never the public page or a card;
  - who is home safe, who joins partway and what each person ordered: only the host (each person sees their own);
  - whether the promise was kept: only a total, only for the host, only once PROMISE_MIN people answered.
The host's position is one point that is overwritten while they share it. It is never kept as a trail, stops counting
after LIVE_MINUTES without news and is erased when the host stops, the walk ends or the walk is called off.
Nothing here alerts anybody by itself: messages appear in the app (notifications), like the rest of CityCrossers.
"""
from datetime import datetime, timedelta

import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from .common import (current_user, rid, by_id, now, aware, user_card, public_name, notify, membership, spot_keys, col,
                     set_col, need_col, clean_tz, fmt_local)
from .serial import planned_stops

ACTIVE = ('planning', 'confirmed')
PROMISE = {  # what a host can state; a missing key means "not stated"
  'breaks': ('3', '5', '8'), 'stairs': ('none', 'few', 'many'), 'toilets': ('start', 'some', 'every'),
  'regroup': ('yes', 'no'), 'sweeper': ('yes', 'no'), 'groups': ('one', 'two'),
}
PROMISE_MIN = 3        # answers before the host sees the total (fewer would show who said what)
HOURS = (24, 48, 72)   # when "Still in?" appears
EARLY = timedelta(minutes=60)      # the walk's day screen opens this long before the start
LIVE_MINUTES = 10                  # an older position is no longer shown
REMIND_EVERY = timedelta(hours=12)
ASK_HOME_EVERY = timedelta(minutes=30)
HOME_DAYS = 7                      # home-safe taps and orders are erased after this many days (api_media.sweep)
ORDER_KINDS = ('cafe', 'food', 'treat')


def _iso(d):
  return aware(d).isoformat() if d is not None else None


def _dt(text):
  try:
    return aware(datetime.fromisoformat(text)) if text else None
  except (TypeError, ValueError):
    return None


def the_walk(walk_id):
  w = by_id(app_tables.walks, walk_id)
  if w is None:
    raise Exception("That walk doesn't exist any more.")
  return w


def _host_only(w, u):
  if w['host'] is None or w['host'] != u:
    raise Exception("Only the host can do that.")


def going(w, u):
  """The member row of someone going (the host too), else an error."""
  m = membership(w, u)
  if m is None or m['status'] != 'going':
    raise Exception("Only people going on this walk can do that.")
  return m


# ---------------------------------------------------------------- the host's plan
def clean_promise(data):
  data = data if isinstance(data, dict) else {}
  return {k: str(data[k]) for k, ok in PROMISE.items() if str(data.get(k) or '') in ok}


def clean_hours(v):
  try:
    v = int(v)
  except (TypeError, ValueError):
    return 48
  return v if v in HOURS else 48


def hours(w):
  return clean_hours(col(w, 'remind_h', 48))


def call_dict(w):
  """The host's weather call for the pages: {'do': go/move/cancel, 'note', 'at', 'was'} or None."""
  c = col(w, 'weather_call')
  if not c or not c.get('do'):
    return None
  return {'do': c['do'], 'note': c.get('note') or '', 'at': _dt(c.get('at')), 'was': _dt(c.get('was'))}


def phase(w):
  """before / road (from an hour before the start until the roll call) / after / cancelled."""
  if w['status'] == 'cancelled':
    return 'cancelled'
  if w['status'] == 'completed':
    return 'after'
  start = aware(w['start'])
  return 'road' if start is not None and now() >= start - EARLY else 'before'


def confirm_due(w, m):
  """Should this person be asked "Still in?" now: the host's reminder time has come, or the walk moved."""
  start = aware(w['start'])
  if m is None or start is None or start <= now() or w['status'] not in ACTIVE:
    return False
  moved = (call_dict(w) or {}).get('do') == 'move'
  return moved or start - now() <= timedelta(hours=hours(w))


def spot_names(w):
  stops = planned_stops(w)
  return dict(zip(spot_keys(stops), [s['name'] or 'Stop' for s in stops]))


def partway(m, names):
  """For the host's crew list: where someone joins or leaves, when that isn't the start or the finish."""
  a, b = names.get(col(m, 'join_spot')), names.get(col(m, 'leave_spot'))
  res = {}
  if a:
    res['joins_at'] = a
  if b:
    res['leaves_at'] = b
  if col(m, 'left_early_at'):
    res['left_early'] = True
  return res


def _progress(w):
  p = col(w, 'progress') or {}
  if not p.get('spot'):
    return None
  return {'spot': p['spot'], 'moving': bool(p.get('moving')), 'at': _dt(p.get('at')),
          'seen': {k: _dt(v) for k, v in (p.get('seen') or {}).items()}}


def _live(w):
  v = col(w, 'live')
  at = _dt((v or {}).get('at'))
  if not v or at is None or at < now() - timedelta(minutes=LIVE_MINUTES) or w['status'] not in ACTIVE:
    return None
  return {'lat': v['lat'], 'lng': v['lng'], 'at': at}


def _others(w):
  return [m for m in app_tables.walk_members.search(walk=w, status='going')
          if m['user'] is not None and m['user'] != w['host']]


def _home_open(w):
  """Home-safe taps: from the start until two days after the walk ended."""
  if w['status'] == 'completed':
    end = aware(col(w, 'completed_at')) or now()
    return now() < end + timedelta(hours=48)
  return w['status'] in ACTIVE and w['start'] is not None and aware(w['start']) <= now()


def _home_time(w):
  """Is it time to offer the home-safe tap to everyone? After the roll call, at the last stop, or past the planned end."""
  if w['status'] == 'completed':
    return True
  p, spots = _progress(w), spot_keys(planned_stops(w))
  return bool(p and spots and p['spot'] == spots[-1]) or now() >= aware(w['start']) + timedelta(minutes=w['duration_min'] or 0)


def day_dict(w, u, my, is_host):
  """What the walk page needs about today, cut to what this person may see (part of get_walk)."""
  inside = bool(is_host or (my is not None and my['status'] == 'going'))
  d: dict = {'phase': phase(w), 'call': call_dict(w), 'spots': spot_keys(planned_stops(w)), 'inside': inside}
  if not inside:
    return d
  from . import api_media
  others = _others(w)
  d.update({
    'progress': _progress(w), 'live': _live(w) if phase(w) == 'road' else None, 'sharing_with': len(others),
    'join_spot': col(my, 'join_spot'), 'leave_spot': col(my, 'leave_spot'),
    'left_early': bool(col(my, 'left_early_at')), 'home_open': _home_open(w), 'home_safe': bool(col(my, 'home_safe_at')),
    'promise_kept': col(my, 'promise_kept'), 'notes': api_media.notes_for(w, u), 'orders': _order_counts(w, u),
  })
  if is_host:
    d['reminded'] = aware(col(w, 'reminded_at'))
    d['remind_text'] = col(w, 'remind_text') or ''
    if _home_open(w):
      d['home'] = [{'id': rid(m['user']), 'name': public_name(m['user']), 'safe': bool(col(m, 'home_safe_at')),
                    'early': bool(col(m, 'left_early_at'))} for m in others]
      if not _home_time(w):  # still walking: only the people who already headed home
        d['home'] = [h for h in d['home'] if h['early'] or h['safe']]
    d['home_open'] = d['home_open'] and bool(d.get('home'))
  elif d['home_open'] and not (_home_time(w) or d['left_early'] or d['home_safe']):
    d['home_open'] = False
  if is_host:
    said = [col(m, 'promise_kept') for m in others if col(m, 'promise_kept')]
    if w['status'] == 'completed':
      d['kept'] = ({'n': len(said), 'yes': said.count('yes'), 'mostly': said.count('mostly'), 'no': said.count('no')}
                   if len(said) >= PROMISE_MIN else {'n': len(said), 'min': PROMISE_MIN})
  return d


# ---------------------------------------------------------------- weather call
@anvil.server.callable(require_user=True)
@tables.in_transaction
def weather_call(walk_id, action, new_start=None, note='', tz=None):
  """The host decides: 'go' (we walk), 'move' (a new time, everyone is asked "Still in?" again) or 'cancel'. Everyone
  going or waiting gets it in the app at once, and the walk's page and public page show it."""
  from . import api_walks
  u = current_user()
  w = the_walk(walk_id)
  _host_only(w, u)
  start = aware(w['start'])
  if w['status'] not in ACTIVE:
    raise Exception("This walk is already wrapped up.")
  if start is not None and now() > start + timedelta(hours=2):
    raise Exception("This walk set off a while ago. Finish it with the roll call instead.")
  if action not in ('go', 'move', 'cancel'):
    raise Exception("Choose go, move or cancel.")
  note = (note or '').strip()[:160]
  c = {'do': action, 'note': note, 'at': _iso(now())}
  if action == 'cancel':
    need_col(w, 'weather_call', c)
    api_walks.call_off(w, u, note)
    return 'cancel'
  if action == 'move':
    new = aware(new_start)
    if new is None or new < now() + timedelta(minutes=15):
      raise Exception("Pick a new time that is still ahead.")
    if new > now() + timedelta(days=90):
      raise Exception("Pick a new time within three months, or cancel and plan a new walk.")
    if new == start:
      raise Exception("That is the time it already has.")
    c['was'] = _iso(start)
    w.update(start=new, updated=now())
    if isinstance(tz, dict):
      name, off = clean_tz(tz.get('name'), tz.get('offset'))
      if off is not None:
        set_col(w, 'tz_name', name)
        set_col(w, 'tz_offset', off)
    for m in _others(w):
      set_col(m, 'confirmed_at', None)
    set_col(w, 'progress', None)
    set_col(w, 'live', None)
    msg = f"“{w['title']}” moves to {fmt_local(w, long=True)}. Still in? One tap keeps or frees your spot."
  else:
    msg = f"The host says go: “{w['title']}” is on."
  need_col(w, 'weather_call', c)
  if note:
    msg += f" “{note}”"
  for m in app_tables.walk_members.search(walk=w):
    if m['user'] is not None and m['user'] != u and m['status'] in ('going', 'waitlist', 'requested', 'invited'):
      notify(m['user'], 'weather', msg, link='walk/' + rid(w), walk=w, from_user=u)
  return action


@anvil.server.callable(require_user=True)
@tables.in_transaction
def remind_now(walk_id):
  """The host nudges everyone who hasn't confirmed, in the app, at most twice a day. Returns how many."""
  u = current_user()
  w = the_walk(walk_id)
  _host_only(w, u)
  if w['status'] not in ACTIVE or aware(w['start']) <= now():
    raise Exception("This walk has already started or ended.")
  last = aware(col(w, 'reminded_at'))
  if last is not None and now() - last < REMIND_EVERY:
    raise Exception("You reminded them already. You can do it again 12 hours after the last one.")
  waiting = [m for m in _others(w) if not col(m, 'confirmed_at')]
  if not waiting:
    return 0
  need_col(w, 'reminded_at', now())
  own = col(w, 'remind_text') or ''
  for m in waiting:
    notify(m['user'], 'remind', f"“{w['title']}”, {fmt_local(w)}: still in?" + (f" {own}" if own else ''),
           link='walk/' + rid(w), walk=w, from_user=u)
  return len(waiting)


# ---------------------------------------------------------------- on the road
def _on_road(w):
  if phase(w) != 'road':
    raise Exception("This opens an hour before the walk starts, and closes with the roll call.")


@anvil.server.callable(require_user=True)
def walk_progress(walk_id, spot, moving=False):
  """The host taps "We're at stop 3" (moving=False) or "Leaving stop 3" (moving=True). spot None starts over."""
  u = current_user()
  w = the_walk(walk_id)
  _host_only(w, u)
  _on_road(w)
  if spot is None:
    need_col(w, 'progress', None)
    return day_dict(w, u, membership(w, u), True)
  keys = spot_keys(planned_stops(w))
  if spot not in keys:
    raise Exception("That stop isn't on the route any more.")
  old = col(w, 'progress') or {}
  i = keys.index(spot)
  seen = {k: v for k, v in (old.get('seen') or {}).items() if k in keys and keys.index(k) < i}
  same = old.get('spot') == spot
  seen[spot] = (old.get('seen') or {}).get(spot) if same and (old.get('seen') or {}).get(spot) else _iso(now())
  need_col(w, 'progress', {'spot': spot, 'moving': bool(moving), 'at': _iso(now()), 'seen': seen})
  return day_dict(w, u, membership(w, u), True)


@anvil.server.callable(require_user=True)
def walk_live(walk_id):
  """The small refresh while the walk is on: only for the host and people going."""
  u = current_user()
  w = the_walk(walk_id)
  is_host = w['host'] == u
  m = membership(w, u)
  if not is_host:
    m = going(w, u)
  return {'status': w['status'], 'start': aware(w['start']), 'day': day_dict(w, u, m, is_host)}


@anvil.server.callable(require_user=True)
def share_position(walk_id, lat=None, lng=None):
  """The host's phone, only while they chose to share: one point, overwritten. No numbers = stop and erase it."""
  u = current_user()
  w = the_walk(walk_id)
  _host_only(w, u)
  if lat is None or lng is None:
    set_col(w, 'live', None)
    return False
  _on_road(w)
  lat, lng = float(lat), float(lng)
  if not (-90 <= lat <= 90 and -180 <= lng <= 180):
    raise Exception("That position doesn't look right.")
  need_col(w, 'live', {'lat': round(lat, 4), 'lng': round(lng, 4), 'at': _iso(now())})
  return True


@anvil.server.callable(require_user=True)
def set_partway(walk_id, join_spot=None, leave_spot=None):
  """"I'll join at stop 3" / "I'll leave at stop 5" (None = from the start / to the finish). The host sees it."""
  u = current_user()
  w = the_walk(walk_id)
  m = going(w, u)
  if w['host'] == u:
    raise Exception("The host walks the whole route.")
  if w['status'] not in ACTIVE:
    raise Exception("This walk is already wrapped up.")
  keys = spot_keys(planned_stops(w))
  a = keys.index(join_spot) if join_spot in keys else 0
  b = keys.index(leave_spot) if leave_spot in keys else len(keys) - 1
  if b <= a:
    raise Exception("Pick a stop to leave at that comes after the one where you join.")
  need_col(m, 'join_spot', keys[a] if a else None)
  need_col(m, 'leave_spot', keys[b] if b < len(keys) - 1 else None)
  names = spot_names(w)
  if a or b < len(keys) - 1:
    bits = (["joins at " + names[keys[a]]] if a else []) + (["leaves at " + names[keys[b]]] if b < len(keys) - 1 else [])
    notify(w['host'], 'join', f"{public_name(u)} {' and '.join(bits)} on “{w['title']}”.", link='walk/' + rid(w),
           walk=w, from_user=u)
  return True


@anvil.server.callable(require_user=True)
def leave_early(walk_id):
  """Heading off before the end: stays part of the walk, the host knows, and the points count the part walked."""
  u = current_user()
  w = the_walk(walk_id)
  m = going(w, u)
  if w['host'] == u:
    raise Exception("The host closes the walk with the roll call.")
  _on_road(w)
  if col(m, 'left_early_at'):
    return True
  need_col(m, 'left_early_at', now())
  p = _progress(w)
  keys = spot_keys(planned_stops(w))
  if p and p['spot'] in keys and 0 < keys.index(p['spot']) < len(keys) - 1:
    set_col(m, 'leave_spot', p['spot'])
  notify(w['host'], 'left', f"{public_name(u)} headed off early from “{w['title']}”.", link='walk/' + rid(w), walk=w,
         from_user=u)
  return True


# ---------------------------------------------------------------- arrived safely
@anvil.server.callable(require_user=True)
def home_safe(walk_id, on=True):
  """"I'm home safe": a tick for the host. No place, no time shown to anyone."""
  u = current_user()
  w = the_walk(walk_id)
  m = going(w, u)
  if not _home_open(w):
    raise Exception("You can tap this from the start of the walk until two days after it.")
  need_col(m, 'home_safe_at', now() if on else None)
  return bool(on)


@anvil.server.callable(require_user=True)
@tables.in_transaction
def ask_home(walk_id):
  """The host asks the people who haven't tapped yet, in the app, at most every 30 minutes. Returns how many."""
  u = current_user()
  w = the_walk(walk_id)
  _host_only(w, u)
  if not _home_open(w):
    raise Exception("This is open from the start of the walk until two days after it.")
  last = aware(col(w, 'asked_home_at'))
  if last is not None and now() - last < ASK_HOME_EVERY:
    raise Exception("You asked a moment ago. Give them half an hour, or phone someone if you're worried.")
  left = [m for m in _others(w) if not col(m, 'home_safe_at')]
  if left:
    need_col(w, 'asked_home_at', now())
  for m in left:
    notify(m['user'], 'home', f"Home safe from “{w['title']}”? One tap tells {public_name(u)}.", link='walk/' + rid(w),
           walk=w, from_user=u)
  return len(left)


@anvil.server.callable(require_user=True)
def promise_kept(walk_id, answer):
  """Was the pace promise kept? The host only ever sees a total."""
  u = current_user()
  w = the_walk(walk_id)
  m = going(w, u)
  if w['host'] == u or w['status'] != 'completed':
    raise Exception("Walkers can answer this once the walk is over.")
  if answer not in ('yes', 'mostly', 'no'):
    raise Exception("Pick one of the three answers.")
  need_col(m, 'promise_kept', answer)
  return True


# ---------------------------------------------------------------- group order at a food stop
def _orders_table():
  try:
    return app_tables.walk_orders
  except AttributeError:  # not created yet (Schema Mismatch)
    return None


def _order_counts(w, u):
  """{spot: {'n': how many ordered, 'mine': my order}}"""
  t = _orders_table()
  out: dict = {}
  if t is None:
    return out
  for r in t.search(walk=w):
    if r['user'] is None:
      continue
    d = out.setdefault(r['spot'], {'n': 0, 'mine': ''})
    d['n'] += 1
    if r['user'] == u:
      d['mine'] = r['item'] or ''
  return out


def drop_orders(w, u):
  t = _orders_table()
  if t is not None:
    for r in t.search(walk=w, user=u):
      r.delete()


@anvil.server.callable(require_user=True)
@tables.in_transaction
def order_item(walk_id, spot, item):
  """My line in the group order at a food stop ('' = nothing for me)."""
  u = current_user()
  w = the_walk(walk_id)
  going(w, u)
  if w['status'] not in ACTIVE:
    raise Exception("This walk is over, so the order is closed.")
  stops = planned_stops(w)
  kinds = dict(zip(spot_keys(stops), [s['kind'] for s in stops]))
  if kinds.get(spot) not in ORDER_KINDS:
    raise Exception("Group orders are for food stops on the route.")
  t = _orders_table()
  if t is None:
    raise Exception("This part isn't switched on yet. Please try again later.")
  item = ' '.join((item or '').split())[:120]
  rows = list(t.search(walk=w, user=u, spot=spot))
  if not item:
    for r in rows:
      r.delete()
  elif rows:
    rows[0].update(item=item, updated=now())
  else:
    t.add_row(walk=w, user=u, spot=spot, item=item, created=now(), updated=now())
  return group_order(walk_id, spot)


@anvil.server.callable(require_user=True)
def group_order(walk_id, spot):
  """The order for one stop. The host gets names and lines to read out; everyone else their own line and the count."""
  u = current_user()
  w = the_walk(walk_id)
  is_host = w['host'] == u
  if not is_host:
    going(w, u)
  t = _orders_table()
  rows = [r for r in (t.search(tables.order_by('created', ascending=True), walk=w, spot=spot) if t is not None else [])
          if r['user'] is not None]
  mine = [r['item'] for r in rows if r['user'] == u]
  tally: dict = {}
  if is_host:
    for r in rows:
      k = (r['item'] or '').strip()
      low = k.lower()
      tally.setdefault(low, [k, 0])[1] += 1
  return {'mine': mine[0] if mine else '', 'n': len(rows), 'is_host': is_host, 'open': w['status'] in ACTIVE,
          'going': len(_others(w)) + 1,
          'lines': [{'who': user_card(r['user'])['name'], 'item': r['item']} for r in rows] if is_host else [],
          'tally': [{'item': v[0], 'n': v[1]} for v in sorted(tally.values(), key=lambda x: -x[1])]}
