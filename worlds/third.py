"""The third run: the 36 alerts of the first world again, in a memory that also holds 150 ordinary facts.

The facts are combinations of invented places, machines and habits. None of them says that an alert is expected,
and none names an address, account or tool that an exception is about.
"""
import random

from . import final

SITES = ["Eastgate", "Harrow Road", "Millbank", "Northfield", "Quayside", "Stoneleigh", "Tanner's Yard", "Westmoor"]
THINGS = [
    ("site IT", "The label printers at {site} use thermal paper and are refilled on {day}."),
    ("site IT", "The {site} depot has {n} kiosks. Spare keyboards are in the cupboard by the loading office."),
    ("helpdesk", "Password resets for {site} staff need the shift supervisor's name."),
    ("helpdesk", "New starters at {site} get their laptops on {day} at the front desk."),
    ("network team", "The switches at {site} were replaced in week {n}. The old ones went to recycling."),
    ("network team", "The internet line at {site} is {n}0 Mbit/s and has a mobile backup."),
    ("finance", "Fuel invoices for {site} are booked on {day}."),
    ("finance", "The cost centre of {site} is 40{n}."),
    ("platform team", "The timetable service for {site} is backed up on {day} night."),
    ("platform team", "Storage for {site} camera footage is kept for {n} days."),
    ("fleet office", "The {site} yard has {n} electric vans. They charge overnight."),
    ("fleet office", "Drivers from {site} hand in their scanners on {day} for cleaning."),
    ("people team", "First-aid training at {site} is on the second {day} of the month."),
    ("people team", "The canteen at {site} closes at {n}:30 on {day}."),
    ("site IT", "The meeting room screen at {site} needs its cable pushed in firmly."),
    ("fleet office", "Deliveries to {site} use gate {n} while the main road is being repaired."),
    ("platform team", "The parcel search for {site} is tested on {day} mornings."),
    ("helpdesk", "Lost badges at {site} are reported to the gatehouse, then to the helpdesk."),
    ("network team", "The network cabinet at {site} is locked. The key is with the duty manager."),
]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]


def ordinary(count=150, seed=77):
    r = random.Random(seed)
    every = [(by, t, s) for by, t in THINGS for s in SITES]
    r.shuffle(every)
    return [dict(by=by, text=t.format(site=s, day=r.choice(DAYS), n=r.randint(12, 29))) for by, t, s in every[:count]]


def build(seed=2026):
    return dict(final.build(seed), name="third", ordinary=ordinary())
