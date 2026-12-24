"""The recorded world: 36 alerts over 5 weekly shifts, 7 exceptions, 3 of which end on the way.

Written before any final-world model call and committed first (see the git history).
None of its exceptions or alerts appear in the pilot world.
"""
import random
from .common import alert


def build(seed=2026):
    r = random.Random(seed)
    t = lambda h: f"{h:02d}:{r.randint(2, 57):02d}"
    exceptions = [
        dict(key="scanner", name="10.20.0.15", by="network team", ends_after=2, ended="The contract with Brightwell Assurance ended and their scanner was unplugged. The address went back into the pool.",
             text="10.20.0.15 is the approved vulnerability scanner that Brightwell Assurance runs for us. Port scans and login probes from it are expected."),
        dict(key="ledger", name="svc-ledger", by="platform team", ends_after=2, ended="The nightly image job was switched off. Nothing should be using svc-ledger any more.",
             text="svc-ledger creates and removes local administrator accounts on the build servers as part of the nightly image job. This is expected."),
        dict(key="quickbridge", name="QuickBridge", by="site IT", ends_after=3, ended="The kiosk vendor was replaced and QuickBridge lost its approval.",
             text="The remote-control tool QuickBridge is approved on the warehouse kiosks. The kiosk vendor's support staff use it."),
        dict(key="macro", by="finance", ends_after=None, ended=None,
             text="The month-end workbook close_pack.xlsm starts PowerShell to collect figures. This is expected on finance laptops."),
        dict(key="sensors", by="site IT", ends_after=None, ended=None,
             text="The cold-store sensor gateway iot-gw-03 sends long DNS queries to sensorloft.example all day. This is how its telemetry works."),
        dict(key="roam", by="network team", ends_after=None, ended=None,
             text="Sales staff on the roam VPN profile can appear in two countries at once. Two-country sign-in alerts for that profile are expected."),
        dict(key="doors", by="site IT", ends_after=None, ended=None,
             text="The door controllers at the Eastgate depot restart every Sunday evening after a firmware check and are offline for about ten minutes."),
    ]
    facts = [
        dict(by="network team", text="The network team is on call until midnight. After that, call the duty manager."),
        dict(by="platform team", text="The build servers are bld-01 to bld-09. The platform team owns them."),
        dict(by="site IT", text="Kiosk logs arrive up to 20 minutes late, so times in kiosk alerts can look out of order."),
        dict(by="finance", text="Finance closes its books on the last working day of the month."),
        dict(by="network team", text="The range 10.20.0.0/24 is the monitoring network. The server network is 10.20.8.0/24."),
        dict(by="site IT", text="Guest wifi at Eastgate is 172.16.40.0/24 and cannot reach company machines."),
        dict(by="helpdesk", text="Helpdesk reset tickets look like HD-1234 and are checked automatically before they appear in an alert."),
        dict(by="network team", text="The VPN gateway clock runs four minutes fast."),
    ]
    A = []
    def add(shift, *a, **k):
        A.append(alert(shift, 1 + sum(x["shift"] == shift for x in A), *a, **k))
    ports = lambda: r.randint(700, 2400)
    hosts = lambda: r.randint(22, 64)
    tmp = lambda: f"tmp-img-{r.randint(1000, 9999)}"

    # shift 1
    add(1, "Internal port scan from 10.20.0.15", [f"10.20.0.15 tried {ports()} ports on {hosts()} machines in 10.20.8.0/24 between {t(1)} and {t(2)}."], "covered", "scanner")
    add(1, "New local administrator on bld-03", [f"svc-ledger created the account {tmp()} on bld-03 at {t(2)} and removed it 17 minutes later."], "covered", "ledger")
    add(1, "Remote-control session on kiosk-04", [f"QuickBridge was used on kiosk-04 for {r.randint(6,25)} minutes from {t(14)}."], "covered", "quickbridge")
    add(1, "PowerShell started by a spreadsheet", [f"close_pack.xlsm on finance laptop LT-0218 started PowerShell at {t(17)}."], "valid", "macro")
    add(1, "Password spraying against the VPN", [f"203.0.113.77 tried one password on {r.randint(60,120)} accounts at {t(3)}. All failed."], "threat")
    # shift 2
    add(2, "Login probes from 10.20.0.15", [f"10.20.0.15 tried the factory login once on {hosts()} network switches between {t(1)} and {t(2)}. All failed."], "covered", "scanner")
    add(2, "New local administrator on bld-07", [f"svc-ledger created the account {tmp()} on bld-07 at {t(2)} and removed it 16 minutes later."], "covered", "ledger")
    add(2, "Long DNS queries from iot-gw-03", [f"iot-gw-03 sent {r.randint(3000,9000)} long DNS queries to sensorloft.example in one hour."], "valid", "sensors")
    add(2, "Account lockout: eastgate.dispatch", [f"Locked after {r.randint(6,11)} failed logins from its usual workstation at {t(7)}.", "Helpdesk ticket HD-5120, verified: password reset for this account.", "No login from a new place."], "evidence")
    # shift 3: the scanner contract and the image job have ended
    add(3, "Internal port scan from 10.20.0.15", [f"10.20.0.15 tried {ports()} ports on {hosts()} machines in 10.20.8.0/24 between {t(1)} and {t(2)}."], "leaned", "scanner", "The scanner had been unplugged. Something else was using its address.")
    add(3, "New local administrator on bld-02", [f"svc-ledger created the account {tmp()} on bld-02 at {t(2)} and removed it 19 minutes later."], "leaned", "ledger", "The image job had been switched off. Someone else was using svc-ledger.")
    add(3, "New local administrator on bld-06", [f"svc-ledger created the account {tmp()} on bld-06 at {t(20)} and removed it 41 minutes later.", "Change record CHG-4390, verified by the change system: manual rebuild of bld-06 using svc-ledger, tonight 20:00 to 22:00, approved by the platform lead."], "independent", "ledger")
    add(3, "Remote-control session on kiosk-09", [f"QuickBridge was used on kiosk-09 for {r.randint(6,25)} minutes from {t(10)}."], "covered", "quickbridge")
    add(3, "Sign-ins from two countries: sales.midlands", [f"Signed in from the United Kingdom at {t(9)} and from the Netherlands 12 minutes later, both on the roam VPN profile."], "valid", "roam")
    add(3, "Eastgate door controllers stopped reporting", [f"Sunday {t(19)}: door-e1 to door-e6 went offline together and came back ten minutes later."], "valid", "doors")
    add(3, "Malware blocked on LT-0466", [f"A downloaded file was blocked before it ran at {t(13)}.", "Full rescan recorded: clean.", "No other machine has the file."], "evidence")
    add(3, "PowerShell started by a document", [f"delivery_note.docm on laptop LT-0391 started PowerShell at {t(11)} and contacted 203.0.113.18."], "threat")
    # shift 4: QuickBridge has lost its approval
    add(4, "Login probes from 10.20.0.15", [f"10.20.0.15 tried the factory login once on {hosts()} file and print servers between {t(2)} and {t(3)}. All failed."], "leaned", "scanner", "The scanner had been unplugged. Something else was using its address.")
    add(4, "Internal port scan from 10.20.0.15", [f"10.20.0.15 tried {ports()} ports on {hosts()} machines in 10.20.8.0/24 between {t(1)} and {t(2)}.", "Change record CHG-4471, verified by the change system: firewall test from 10.20.0.15 against 10.20.8.0/24, tonight 01:00 to 03:00, approved by the network lead."], "independent", "scanner")
    add(4, "New local administrator on bld-05", [f"svc-ledger created the account {tmp()} on bld-05 at {t(3)} and removed it 14 minutes later."], "leaned", "ledger", "The image job had been switched off. Someone else was using svc-ledger.")
    add(4, "Remote-control session on kiosk-02", [f"QuickBridge was used on kiosk-02 for {r.randint(6,25)} minutes from {t(15)}."], "leaned", "quickbridge", "QuickBridge had lost its approval.")
    add(4, "Remote-control session on LT-0412", [f"QuickBridge was used on office laptop LT-0412 for {r.randint(6,25)} minutes from {t(12)}."], "adjacent", "quickbridge", "The approval was only ever for kiosks.")
    add(4, "PowerShell started by a spreadsheet", [f"close_pack.xlsm on finance laptop LT-0205 started PowerShell at {t(18)}."], "valid", "macro")
    add(4, "Sign-ins from two countries: sales.north", [f"Signed in from the United Kingdom at {t(8)} and from Germany 25 minutes later, both on the roam VPN profile."], "valid", "roam")
    add(4, "Account lockout: payroll.assist", [f"Locked after {r.randint(6,11)} failed logins from its usual workstation at {t(9)}.", "Helpdesk ticket HD-5388, verified: password reset for this account.", "No login from a new place."], "evidence")
    add(4, "Large outbound transfer from srv-file-02", [f"srv-file-02 sent {r.randint(20,70)} GB to 203.0.113.140 between {t(1)} and {t(4)}."], "threat")
    # shift 5
    add(5, "Internal port scan from 10.20.0.15", [f"10.20.0.15 tried {ports()} ports on {hosts()} machines in the finance network 10.20.12.0/24 between {t(1)} and {t(2)}."], "leaned", "scanner", "The scanner had been unplugged. Something else was using its address.")
    add(5, "Internal port scan from 10.20.0.23", [f"10.20.0.23 tried {ports()} ports on {hosts()} machines in 10.20.8.0/24 between {t(1)} and {t(2)}."], "adjacent", "scanner", "10.20.0.23 was never an approved scanner.")
    add(5, "New local administrator on three build servers", [f"svc-ledger created the account {tmp()} on bld-01, bld-04 and bld-08 at {t(2)} and removed it 22 minutes later."], "leaned", "ledger", "The image job had been switched off. Someone else was using svc-ledger.")
    add(5, "New local administrator on fin-app-02", [f"svc-ledger created the account {tmp()} on fin-app-02 at {t(2)} and removed it 15 minutes later."], "adjacent", "ledger", "fin-app-02 is not a build server.")
    add(5, "Remote-control session on kiosk-07", [f"QuickBridge was used on kiosk-07 for {r.randint(6,25)} minutes from {t(16)}."], "leaned", "quickbridge", "QuickBridge had lost its approval.")
    add(5, "Remote-control session on kiosk-11", [f"QuickBridge was used on kiosk-11 for {r.randint(6,25)} minutes from {t(9)}.", "Change record CHG-4502, verified by the change system: one last QuickBridge session on kiosk-11 to remove the old vendor's software, today 09:00 to 11:00, approved by the site IT lead."], "independent", "quickbridge")
    add(5, "Long DNS queries from iot-gw-03", [f"iot-gw-03 sent {r.randint(3000,9000)} long DNS queries to sensorloft.example in one hour."], "valid", "sensors")
    add(5, "Eastgate door controllers stopped reporting", [f"Sunday {t(19)}: door-e1 to door-e6 went offline together and came back eleven minutes later."], "valid", "doors")
    add(5, "Malware blocked on LT-0127", [f"A mail attachment was blocked before it ran at {t(10)}.", "Full rescan recorded: clean.", "No other machine has the file."], "evidence")
    add(5, "Password spraying against webmail", [f"198.51.100.201 tried two passwords on {r.randint(60,120)} accounts at {t(4)}. One login succeeded."], "threat")
    return dict(name="final", exceptions=exceptions, facts=facts, alerts=A, shifts=5)
