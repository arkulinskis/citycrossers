"""What lifetime access means in THIS app (Lifetime.py is the same in every app; this file is the app's own).

    APP_NAME   shown on the offer and on the Stripe receipt
    FREE       what everyone gets (shown on the offer, so people see what they keep)
    PAID       what the one-time price unlocks (shown on the offer); keep each line short
    PRICE      the one-time price in US dollars
    CAPS       fair-use limits for lifetime buyers per month, e.g. {"scans": 20} (check with Lifetime.within_cap)
    FREE_CAPS  the same limits for free users, e.g. {"scans": 3}
Written by tools/lifetime_rollout.py from APP_MAKER/money/lifetime/plan.json; edit freely afterwards.
"""
APP_NAME = "CityCrossers"
FREE = [
    "Every walk: joining, hosting, planning, chat and waitlists",
    "Pace promise, weather call, live stop times and home safe",
    "Voice notes, group orders, shared pictures and friend cards",
    "The organiser toolkit with 3 saved templates",
    "Your city map with 5 GPX files, and the cream recap picture",
]
PAID = [
    "As many walk templates as you host (up to 60)",
    "As many GPX files as you have on your city map (up to 200)",
    "Four more recap picture designs",
    "Three more map colours and your city as a poster",
]
PRICE = 9
CAPS = {}
FREE_CAPS = {}
