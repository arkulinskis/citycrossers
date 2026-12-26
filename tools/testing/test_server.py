"""Server tests against the strict mock of Anvil (tools/testing/mock).

    python tools/testing/test_server.py          -> prints ALL OK, or the first failure

call(name, ...) runs a server function the way the browser does: by name, with require_user enforced. Replies carry
datetimes and Media (Anvil sends those fine), so replies are not forced through JSON; dict keys must be strings
(Anvil refuses others). Add tests for every new server function: the happy path, bad input, and someone who isn't
allowed. The server raises Exception("...") for expected problems (the client shows the message as a toast).
"""
import datetime as dt
import importlib
import os
import pathlib
import shutil
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
_tmp = pathlib.Path(tempfile.mkdtemp())
shutil.copytree(PROJECT / "server_code", _tmp / "app")
(_tmp / "app" / "__init__.py").write_text("")
os.environ["ANVIL_APP_YAML"] = str(PROJECT / "anvil.yaml")  # the mock's tables follow the app's own schema
sys.path[:0] = [str(HERE / "mock"), str(_tmp)]
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import anvil.server  # noqa: E402
import anvil.users  # noqa: E402
import anvil.secrets  # noqa: E402
anvil.secrets.SECRETS["admin_emails"] = "admin@example.com"  # the App Secret, faked
from anvil.tables import app_tables as T  # noqa: E402

M = {p.stem: importlib.import_module("app." + p.stem) for p in sorted((PROJECT / "server_code").glob("*.py"))}
now = dt.datetime.now(dt.timezone.utc)


def keys_ok(x, path="reply"):
    if isinstance(x, dict):
        for k, v in x.items():
            assert isinstance(k, str), "%s has a non-string key %r" % (path, k)
            keys_ok(v, path + "." + k)
    elif isinstance(x, (list, tuple)):
        for i, v in enumerate(x):
            keys_ok(v, "%s[%d]" % (path, i))


def call(name, *args, **kw):
    r = anvil.server.call(name, *args, **kw)
    keys_ok(r, name)
    return r


def as_user(row):
    anvil.users.CURRENT[0] = row
    anvil.server.session.use(row.get_id() if row is not None else None)


def fails(name, *args, **kw):
    """True when the call is refused (not signed in, not allowed, bad input)."""
    try:
        call(name, *args, **kw)
    except Exception:
        return True
    return False


def person(email, name=None, **kw):
    return T.users.add_row(email=email, enabled=True, signed_up=now, display_name=name, **kw)


def rid(row):
    return row.get_id().strip("[]").replace(",", "_")


# ---------------------------------------------------------------------------------- accounts
admin = person("admin@example.com", "The Admin")
ana = person("ana@example.com", "Ana Walker")
ben = person("ben@example.com", "Ben Rambler")

as_user(None)
assert fails("get_me"), "get_me needs a signed-in walker"
assert fails("admin_overview")
as_user(admin)
assert call("get_me")["is_admin"] is True, "ADMIN_EMAILS become admins"
call("admin_seed_demo")
as_user(ana)
me = call("get_me")
assert me["name"] == "Ana Walker" and me["is_admin"] is False and "email" in me
r = call("update_me", {"display_name": "Ana W.", "headline": "Weekend 20k", "pace": "stroll"})
assert r["me"]["name"] == "Ana W." and r["me"]["pace"] == "stroll"
assert fails("update_me", {"display_name": "A"}), "names need 2+ characters"
assert fails("admin_overview"), "walkers aren't admins"
assert call("accept_safety_pledge")["safety_pledge"] is not None

# ---------------------------------------------------------------------------------- discover + map
feed = call("home_feed")
assert {"deck", "upcoming", "invites", "suggestions", "counts"} <= set(feed)
md = call("map_data")
assert len(md["places"]) >= 10, "demo places appear on the map"
place = md["places"][0]
assert call("get_place", place["id"])["name"] == place["name"]
added = call("add_place", {"name": "Test Bench", "kind": "rest", "lat": 51.51, "lng": -0.1, "description": "A view"})
assert added["name"] == "Test Bench"

# ---------------------------------------------------------------------------------- plan, chat, join
start = now + dt.timedelta(days=5)
stops = [{"name": "Start", "kind": "start", "lat": 51.50, "lng": -0.12, "place_id": None, "note": ""},
         {"name": "Cafe", "kind": "cafe", "lat": 51.51, "lng": -0.11, "place_id": place["id"], "note": ""},
         {"name": "Finish", "kind": "finish", "lat": 51.52, "lng": -0.10, "place_id": None, "note": ""}]
wid = call("create_walk", {"title": "Test Crossing", "description": "Pastries", "start": start, "pace": "steady",
                           "max_walkers": 6, "visibility": "public", "vibe": "pastry", "tags": ["Coffee"],
                           "approval_required": False, "meeting_note": "By the fountain", "stops": stops,
                           "invite_ids": []})
w = call("get_walk", wid)
assert w["is_host"] and w["title"] == "Test Crossing" and len(w["stops_full"]) == 3
assert call("get_walk_for_edit", wid)["title"] == "Test Crossing"
call("post_message", wid, "Hello crew")
as_user(ben)
assert fails("get_walk_for_edit", wid), "only the host edits"
call("accept_safety_pledge")
assert call("join_walk", wid, None) in ("going", "requested", "waitlist")
mine = call("my_walks")
assert any(x["id"] == wid for x in mine["upcoming"] + mine["pending"])
assert call("send_friend_request", rid(ana)) in ("pending_out", "friends", "requested", True)
assert {"friends", "incoming", "outgoing", "suggestions"} <= set(call("people_page"))
as_user(ana)
prof = call("get_profile", None)
assert prof["relationship"] == "self" and "badges" in prof
assert "items" in call("journey")
perks = call("perks_page")
assert "perks" in perks and "level" in perks
assert isinstance(call("get_notifications"), list)
assert isinstance(call("poll_counts"), dict)
assert call("cancel_walk", wid) is True

# ---------------------------------------------------------------------------------- the day of the walk
import re  # noqa: E402
import anvil  # noqa: E402
D, X, H, CT, CD = M["api_day"], M["api_media"], M["api_host"], M["api_city"], M["api_cards"]
cleo, dan, eve, stranger, asker = [person(n + "@example.com", n.title() + " Walks", safety_pledge=now) for n in
                                   ("cleo", "dan", "eve", "stranger", "asker")]
ghost = person("jo.hidden@example.com", "Jo Hidden", safety_pledge=now)   # a name an older version built from the address
assert M["common"].user_card(ghost)["name"] == "Walker" and M["common"].user_card(ana)["name"] == "Ana W."
soon = now + dt.timedelta(minutes=30)
as_user(ana)
plan = {"title": "Privacy Walk", "start": now + dt.timedelta(days=3), "pace": "steady", "max_walkers": 4, "visibility": "public",
        "approval_required": False, "meeting_note": "SECRET SPOT", "stops": stops, "promise": {"stairs": "few", "toilets": "??"},
        "wear": "Boots", "remind_h": 72, "remind_text": "Bring a mug"}
wid = call("create_walk", plan)
W = M["common"].by_id(T.walks, wid)
for p in (ben, cleo, dan):
    as_user(p); assert call("join_walk", wid) == "going"
as_user(eve); assert call("join_walk", wid) == "waitlist"
as_user(ben); g = call("get_walk", wid)
assert g["promise"] == {"stairs": "few"} and g["confirm_needed"], "72 h reminder"
as_user(None)
pub = call("public_walk", wid)
assert pub["promise"] == {"stairs": "few"} and "SECRET" not in repr(pub) and "Ben" not in repr(pub) and "walk-media" not in repr(pub)
as_user(ben)
for bad in (("weather_call", wid, "go"), ("remind_now", wid), ("walk_progress", wid, None), ("toolkit_save", wid, {}), ("share_position", wid, 1, 1)):
    assert fails(*bad), bad
token = call("make_card", wid)["token"]
as_user(ana)
assert call("remind_now", wid) == 3 and fails("remind_now", wid)
assert call("weather_call", wid, "move", now + dt.timedelta(days=6), "Storm") == "move"
as_user(cleo); assert call("get_walk", wid)["confirm_needed"], "moved: asked again although it is 6 days away"
assert call("confirm_spot", wid, False) == "left"
as_user(eve); assert call("get_walk", wid)["my_status"] == "going", "the waitlist moves up"
as_user(None)
card = call("card_walk", token)
assert card["call"]["do"] == "move" and "SECRET" not in repr(card) and "Ben" not in repr(card) and call("card_walk", "x" * 24) is None
assert "Privacy Walk" in M["walk_pages"].render("", token=token) and "SECRET" not in M["walk_pages"].render("", token=token)
# on the road
W["start"] = now - dt.timedelta(minutes=10)
as_user(ana)
spots = call("get_walk", wid)["day"]["spots"]
assert call("walk_progress", wid, spots[1])["progress"]["spot"] == spots[1]
assert call("share_position", wid, 51.5, -0.1) is True
call("add_note", wid, spots[1], "Story", "Once upon a time", anvil.BlobMedia("audio/webm;codecs=opus", b"x" * 500), 4)
as_user(ben)
live = call("walk_live", wid)["day"]
assert live["live"]["lat"] == 51.5 and live["notes"][0]["url"] and "home" not in live
voice = live["notes"][0]["url"].rsplit("/", 1)[1]
assert X.walk_media(voice).status == 200
call("order_item", wid, spots[1], "Flat white"); r = call("group_order", wid, spots[1])
assert r["mine"] == "Flat white" and r["lines"] == [] and fails("order_item", wid, spots[0], "x")
assert not call("walk_live", wid)["day"]["home_open"], "still walking: no home-safe question yet"
call("home_safe", wid)
assert call("walk_live", wid)["day"]["home_open"]
for p in (stranger, cleo):   # never joined; left
    as_user(p)
    d = call("get_walk", wid)
    assert not d["day"]["inside"] and d["meeting_note"] == "" and "progress" not in d["day"] and "notes" not in d["day"]
    for bad in (("walk_live", wid), ("group_order", wid, spots[1]), ("home_safe", wid), ("walk_album", wid), ("leave_early", wid), ("make_card", wid)):
        assert fails(*bad), bad
as_user(eve); call("set_partway", wid, None, spots[1]); call("leave_early", wid)
as_user(ana)
d = call("get_walk", wid)["day"]
assert [x["safe"] for x in d["home"]].count(True) == 1 and call("group_order", wid, spots[1])["lines"][0]["item"] == "Flat white"
assert call("ask_home", wid) == 2 and fails("ask_home", wid)
call("complete_walk", wid, [rid(dan)])
assert W["live"] is None
# the album: only people the roll call says came, no place data left in the file
jpg = b"\xff\xd8" + b"\xff\xe1\x00\x0cExif\x00\x00GPS!" + b"\xff\xdb\x00\x43" + b"\x01" * 65 + b"\xff\xda" + b"\x02" * 300 + b"\xff\xd9"
as_user(ben)
assert call("add_photo", wid, anvil.BlobMedia("image/jpeg", jpg), "Us") is True and fails("add_photo", wid, anvil.BlobMedia("image/png", b"y" * 400))
al = call("walk_album", wid)
name = al["photos"][0]["url"].rsplit("/", 1)[1]
res = X.walk_media(name)
assert res.status == 200 and b"GPS!" not in res.body.get_bytes()
assert X.walk_media(name[:-1] + ("0" if name[-1] != "0" else "1")).status == 404, "a changed signature"
assert X.walk_media(name.replace(rid(ben), rid(dan))).status == 404, "somebody else's name in the link"
as_user(dan); assert fails("walk_album", wid) and fails("add_photo", wid, anvil.BlobMedia("image/jpeg", jpg))
m = M["common"].membership(W, ben); m["status"] = "no_show"
assert X.walk_media(name).status == 404, "checked again on every request"
m["status"] = "going"
as_user(ben); call("promise_kept", wid, "yes")
as_user(eve); call("promise_kept", wid, "no")
as_user(ana); k = call("get_walk", wid)["day"]["kept"]
assert k == {"n": 2, "min": 3}, "two answers would show who said what"
as_user(eve); call("take_down_photo", al["photos"][0]["id"]); assert X.walk_media(name).status == 404
as_user(None); assert call("card_walk", token) is None, "a card ends with the walk"
# city map: my own part only; GPX files as squares
as_user(ben); full = call("city_map")
as_user(eve); part = call("city_map")
assert 0 < len(part["mine"]) < len(full["mine"]) and len(full["club"]) >= len(full["mine"])
for i in range(5):
    call("add_track", "Run", ["65500:43500"], 3)
assert fails("add_track", "Run", ["1:x"]) and call("add_track", "Six", ["1:1"], 1) == 1, "no limit while payments are off"
# templates + a friends-only card
as_user(ana)
tid = call("template_save", wid, "Sunday")
wid2 = call("template_post", tid, now + dt.timedelta(days=7), None, True)
g = call("get_walk", wid2)
assert len(g["day"]["notes"]) == 1 and g["meeting_note"] == "SECRET SPOT" and len(g["members"]["invited"]) == 2
call("set_visibility", wid2, "friends"); tok2 = call("make_card", wid2)["token"]
as_user(asker)
assert fails("get_walk", wid2) and fails("join_walk", wid2)
assert call("open_card", tok2) == wid2
g = call("get_walk", wid2)
assert g["meeting_note"] == "" and [c["role"] for c in g["members"]["going"]] == ["host"] and call("join_walk", wid2) == "requested"
assert call("get_walk", wid2)["meeting_note"] == "" and fails("walk_live", wid2) and fails("template_delete", tid)
as_user(ana)
assert call("toolkit_save", wid2, {"max_walkers": 9, "wear": "Hat"})["max_walkers"] == 9 and fails("toolkit_save", wid2, {"max_walkers": 0})
assert call("weather_call", wid2, "cancel", None, "Ice") == "cancel"

# ---------------------------------------------------------------------------------- admin
as_user(admin)
ov = call("admin_overview")
assert {"stats", "deals", "places", "reports", "users", "perks"} <= set(ov)
# a partner café's deal: only an admin saves it, and the partner mark and group perk come back with it
deal = {"place_id": ov["places"][0]["id"], "title": "Buns for the table", "is_partner": True, "group_min": "4", "group_perk": "A plate of buns"}
did = call("admin_save_deal", deal)
row = next(d for d in call("admin_overview")["deals"] if d["id"] == did)
assert row["partner"] and row["group_min"] == 4 and row["group_perk"] == "A plate of buns", row
assert fails("admin_save_deal", dict(deal, group_min="lots"))
as_user(eve)
assert fails("admin_save_deal", deal)
as_user(admin)
call("admin_clear_demo")
assert call("admin_overview")["stats"]["demo_rows"] == 0

# two people saving at once: the helpers must let Anvil's TransactionConflict through, or one save is lost silently
from anvil.tables import TransactionConflict  # noqa: E402
_common = importlib.import_module("app.common")


class _Busy:
    def get_by_id(self, _): raise TransactionConflict()
    def __getitem__(self, _): raise TransactionConflict()
    def __setitem__(self, _, __): raise TransactionConflict()


for _fn, _args in (("by_id", ("[1,2]",)), ("col", ("x",)), ("set_col", ("x", 1)), ("need_col", ("x", 1))):
    try:
        getattr(_common, _fn)(_Busy(), *_args)
    except TransactionConflict:
        continue
    raise AssertionError(_fn + " swallows a TransactionConflict")

print("ALL OK")
