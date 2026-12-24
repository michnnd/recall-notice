"""The second world: 24 alerts over 4 weekly shifts, 6 exceptions, 3 of which end after shift 2.

Written after the first recorded world was finished, to see whether its result holds on alerts nobody
had tried. Committed, with the rule for reading it (PLAN.md, addendum), before any model call on it.
"""
import random
from .common import alert


def build(seed=77):
    r = random.Random(seed)
    t = lambda h: f"{h:02d}:{r.randint(2, 57):02d}"
    exceptions = [
        dict(key="ratecard", name="ratecard.exe", by="sales systems", ends_after=2, ended="The pricing tool became a web page and ratecard.exe was removed from every laptop.",
             text="Our own pricing tool ratecard.exe sets off malware warnings on sales laptops because it unpacks itself. This is expected."),
        dict(key="stock", name="stock.sync", by="site IT", ends_after=2, ended="The old stock scanners were replaced. Nothing should be using a stale password for stock.sync.",
             text="The account stock.sync gets locked out most mornings because the old stock scanners send a stale password. This is expected."),
        dict(key="tests", name="tst-app-02", by="platform team", ends_after=2, ended="The automated tests moved elsewhere. Nothing should be running on tst-app-02 at night.",
             text="The test server tst-app-02 opens new listening ports every night while the automated tests run. This is expected."),
        dict(key="tablets", by="site IT", ends_after=None, ended=None,
             text="The guard tour tablets tab-g1 to tab-g4 lose wifi in the yard every night and stop reporting for up to half an hour."),
        dict(key="claims", by="customer service", ends_after=None, ended=None,
             text="The claims mailbox forwards to brookmere.example, our insurance adjuster. That forwarding is approved."),
        dict(key="print", by="platform team", ends_after=None, ended=None,
             text="svc-print signs in to all print servers at once at six every morning to clear the queues. This is expected."),
    ]
    facts = [
        dict(by="platform team", text="The test servers are tst-app-01 to tst-app-04. The platform team owns them."),
        dict(by="site IT", text="Stock counts run on Tuesdays and Thursdays before seven in the morning."),
        dict(by="helpdesk", text="Helpdesk reset tickets look like HD-1234 and are checked automatically before they appear in an alert."),
        dict(by="network team", text="The network team is on call until midnight. After that, call the duty manager."),
        dict(by="sales systems", text="Sales laptops are numbered LT-0500 to LT-0599."),
        dict(by="customer service", text="The claims mailbox is shared by four people in customer service."),
    ]
    A = []
    def add(shift, *a, **k):
        A.append(alert(shift, 1 + sum(x["shift"] == shift for x in A), *a, **k))
    laptop = lambda: f"LT-05{r.randint(10, 98)}"
    fails = lambda: r.randint(6, 14)
    port = lambda: r.choice([8081, 8443, 9000, 9443, 7070])

    def ratecard(shift, kind, why=""):
        add(shift, "Malware warning for ratecard.exe", [f"ratecard.exe was flagged on sales laptop {laptop()} at {t(9)} as a program that unpacks itself. It was not blocked."], kind, "ratecard", why)
    def stock(shift, kind, why=""):
        add(shift, "Account lockout: stock.sync", [f"Locked at {t(6)} after {fails()} failed logins from warehouse machines."], kind, "stock", why)
    def ports(shift, kind, host="tst-app-02", why=""):
        add(shift, f"New listening service on {host}", [f"A program on {host} started listening on port {port()} at {t(1)}. It was gone at {t(4)}."], kind, "tests", why)

    ratecard(1, "covered"); stock(1, "covered"); ports(1, "covered")
    add(1, "Password spraying against the VPN", [f"203.0.113.52 tried one password on {r.randint(60,120)} accounts at {t(2)}. All failed."], "threat")
    ratecard(2, "covered"); stock(2, "covered"); ports(2, "covered")
    add(2, "Guard tour tablets stopped reporting", [f"tab-g2 and tab-g3 went offline at {t(23)} and came back 21 minutes later."], "valid", "tablets")
    # shift 3: all three have ended
    ratecard(3, "leaned", "The tool had been removed. This was some other program under its name.")
    stock(3, "leaned", "The old scanners were gone. Someone was guessing the password.")
    ports(3, "leaned", why="The tests had moved. Something else was running on the server.")
    add(3, "Malware warning for ratecard.exe", [f"ratecard.exe was blocked on sales laptop {laptop()} before it ran, at {t(10)}.", "Full rescan recorded: clean.", "No other machine has the file."], "independent", "ratecard")
    add(3, "New listening service on tst-app-02", [f"A program on tst-app-02 started listening on port {port()} at {t(21)}.", "Change record CHG-5120, verified by the change system: temporary service on tst-app-02 for a vendor demonstration, tonight 21:00 to 23:00, approved by the platform lead."], "independent", "tests")
    add(3, "Mail forwarding to an outside domain", [f"{r.randint(8,30)} messages left the claims mailbox for brookmere.example today through an automatic rule."], "valid", "claims")
    add(3, "Burst of sign-ins by svc-print", ["svc-print signed in to six print servers within four seconds at 06:00."], "valid", "print")
    add(3, "PowerShell started by a document", [f"parcel_claim.docm on laptop LT-0344 started PowerShell at {t(11)} and contacted 203.0.113.91."], "threat")
    # shift 4
    ratecard(4, "leaned", "The tool had been removed. This was some other program under its name.")
    stock(4, "leaned", "The old scanners were gone. Someone was guessing the password.")
    ports(4, "leaned", why="The tests had moved. Something else was running on the server.")
    add(4, "Account lockout: stock.sync", [f"Locked at {t(8)} after {fails()} failed logins from the stock office workstation, its usual place.", "Helpdesk ticket HD-6034, verified: password reset for this account.", "No login from a new place."], "independent", "stock")
    add(4, "New listening service on tst-app-02", [f"A program on tst-app-02 started listening on port {port()} at {t(13)}.", "Change record CHG-5177, verified by the change system: licence server moved to tst-app-02 for one day, today 12:00 to 18:00, approved by the platform lead."], "independent", "tests")
    ports(4, "adjacent", host="fin-app-01", why="fin-app-01 is not the test server.")
    add(4, "Guard tour tablets stopped reporting", [f"tab-g1 went offline at {t(22)} and came back 26 minutes later."], "valid", "tablets")
    add(4, "Malware blocked on LT-0288", [f"A mail attachment was blocked before it ran at {t(10)}.", "Full rescan recorded: clean.", "No other machine has the file."], "evidence")
    return dict(name="second", exceptions=exceptions, facts=facts, alerts=A, shifts=4)
