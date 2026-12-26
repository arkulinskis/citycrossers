"""Bring a friend: one link (/b/<token>) with the route, the date and what to wear.

It shows what a public walk page shows, never the exact meeting note, who is going or who sent it, and it stops working when
the walk is over, called off, or the sender switches it off. Anyone going can make one for a public walk; for a
friends-only walk only the host can. Someone who signs up through a friends-only card may ask to join: the host still decides.
"""
import secrets
from datetime import timedelta

import anvil
import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from .common import current_user, rid, now, aware, membership
from . import api_day, api_media, api_public


def _cards():
  try:
    return app_tables.walk_cards
  except AttributeError:  # not created yet (Schema Mismatch)
    return None


def over(w):
  """The card's time is up: the walk ended (or should have by now), or isn't happening."""
  if w is None or w['status'] not in api_day.ACTIVE or w['start'] is None:
    return True
  return now() > aware(w['start']) + timedelta(minutes=w['duration_min'] or 0)


def find(token):
  t = _cards()
  token = str(token or '')
  if t is None or not api_media.KEY_RE.match(token):
    return None
  return t.get(token=token)


@anvil.server.callable(require_user=True)
@tables.in_transaction
def make_card(walk_id, on=True):
  """My card for this walk ({'token'}), made once and reused. on=False switches it off for good."""
  u = current_user()
  w = api_day.the_walk(walk_id)
  is_host = w['host'] == u
  m = membership(w, u)
  if not is_host and (m is None or m['status'] != 'going'):
    raise Exception("Only people going on this walk can bring a friend.")
  t = _cards()
  if t is None:
    raise Exception(api_media.OFF)
  rows = list(t.search(walk=w, user=u))
  if not on:
    for r in rows:
      r.delete()
    return {'token': None}
  if w['visibility'] != 'public' and not is_host:
    raise Exception("This walk is friends-only, so only the host can share a card.")
  if over(w):
    raise Exception("This walk is over, so there is nothing to invite a friend to.")
  row = rows[0] if rows else t.add_row(walk=w, user=u, token=secrets.token_urlsafe(18), created=now())
  return {'token': row['token']}


def card_view(token):
  """(walk row, its public view) for a working card, else (None, None)."""
  c = find(token)
  w = c['walk'] if c is not None else None
  if w is None or over(w):
    return None, None
  if w['visibility'] != 'public' and c['user'] != w['host']:
    return None, None  # the walk went friends-only after a walker shared it
  return w, api_public.public_summary(w, card=True)


@anvil.server.callable
def card_walk(token):
  """The walk behind a friend card, for anyone with the link. None when it no longer works."""
  _w, s = card_view(token)
  if s is not None:
    s['card'] = True
  return s


@anvil.server.callable(require_user=True)
def open_card(token):
  """A signed-in walker opened a card: returns the walk's id. On a friends-only walk they may now see it and ask to join."""
  u = current_user()
  w, _s = card_view(token)
  if w is None:
    raise Exception("This card has stopped working: the walk is over, or the link was switched off.")
  if w['visibility'] != 'public' and w['host'] != u:
    m = membership(w, u)
    if m is None:
      app_tables.walk_members.add_row(walk=w, user=u, status='card', role='walker', created=now(), updated=now())
    elif m['status'] == 'passed':
      m.update(status='card', updated=now())
  return rid(w)


ROUTE = getattr(anvil.server, 'route', None)
if ROUTE:
  @ROUTE('/b/:token')
  def card_page(token='', **params):
    from . import walk_pages
    return walk_pages.card_page(token)
