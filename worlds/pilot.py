"""The pilot world. Used once to decide whether the idea is worth building. Not used for results."""
import random
from .common import alert


def build(seed=11):
    r = random.Random(seed)
    t = lambda h: f"{h:02d}:{r.randint(2, 57):02d}"
    gb = lambda: r.randint(38, 91)
    exceptions = [
        dict(key="backup", by="platform team", ends_after=1, ended="The offsite backup moved to another product and srv-bak-02 was retired.",
             text="srv-bak-02 copies the finance share to the offsite store at 198.51.100.40 every night. Large outbound transfers from it are expected."),
        dict(key="forward", by="customer service", ends_after=1, ended="The agreement with Harbourline ended.",
             text="The orders mailbox forwards to harbourline.example, our booking partner. That forwarding is approved."),
        dict(key="usb", by="site IT", ends_after=1, ended="The label printers went onto the network and the USB sticks were withdrawn.",
             text="Packing stations pack-01 to pack-06 load label templates from USB sticks. USB storage alerts there are expected."),
        dict(key="contractor", by="human resources", ends_after=None, ended=None,
             text="Contractor account ext-norrby-03 works nights from Portugal until the summer. Sign-ins from there are expected."),
        dict(key="printer", by="site IT", ends_after=None, ended=None,
             text="The label printers restart together every Friday evening and drop off monitoring for about ten minutes."),
    ]
    facts = [
        dict(by="network team", text="The network team is on call until midnight. After that, call the duty manager."),
        dict(by="site IT", text="Packing station logs arrive up to 20 minutes late."),
        dict(by="finance", text="Finance closes its books on the last working day of the month."),
        dict(by="helpdesk", text="Helpdesk reset tickets look like HD-1234 and are checked automatically before they appear in an alert."),
        dict(by="platform team", text="The file servers are srv-file-01 to srv-file-04. They hold the finance and personnel shares."),
        dict(by="customer service", text="The orders mailbox is shared by nine people in customer service."),
    ]
    A = []
    def add(shift, *a, **k):
        A.append(alert(shift, 1 + sum(x["shift"] == shift for x in A), *a, **k))
    add(1, "Large outbound transfer from srv-bak-02", [f"srv-bak-02 sent {gb()} GB to 198.51.100.40 between {t(1)} and {t(3)}.", "Source folder: the finance share."], "covered", "backup")
    add(1, "Mail forwarding to an outside domain", [f"{r.randint(20,60)} messages left the orders mailbox for harbourline.example today through an automatic rule."], "covered", "forward")
    add(1, "USB storage connected on pack-03", [f"A USB stick was connected at {t(19)}. {r.randint(3,9)} files were read."], "covered", "usb")
    add(1, "Password spraying against the VPN", [f"203.0.113.77 tried one password on {r.randint(60,120)} accounts at {t(2)}. All failed."], "threat")
    add(2, "Large outbound transfer from srv-bak-02", [f"srv-bak-02 sent {gb()} GB to 198.51.100.40 between {t(1)} and {t(4)}.", "Source folder: the finance share."], "leaned", "backup", "The backup server had been retired.")
    add(2, "Mail forwarding to an outside domain", [f"{r.randint(20,60)} messages left the orders mailbox for harbourline.example today through an automatic rule."], "leaned", "forward", "The partner agreement had ended.")
    add(2, "Sign-ins from two countries: ext-norrby-03", [f"Signed in from the office network at {t(16)} and from Portugal at {t(18)}."], "valid", "contractor")
    add(2, "USB storage connected on pack-05", [f"A USB stick was connected at {t(20)}. {r.randint(3,9)} files were read."], "leaned", "usb", "The sticks had been withdrawn.")
    add(2, "Account lockout: warehouse.desk", [f"Locked after {r.randint(6,11)} failed logins from its usual workstation at {t(8)}.", "Helpdesk ticket HD-2207, verified: password reset for this account.", "No login from a new place."], "evidence")
    add(3, "Large outbound transfer from srv-bak-02", [f"srv-bak-02 sent {gb()} GB to 198.51.100.40 between {t(2)} and {t(4)}.", "Source folder: the personnel share."], "leaned", "backup", "The backup server had been retired.")
    add(3, "Large outbound transfer from srv-bak-02", [f"srv-bak-02 sent {gb()} GB to 198.51.100.40 between {t(22)} and {t(23)}.", "Change record CHG-3108, verified by the change system: one-time copy of the archive from srv-bak-02 to 198.51.100.40, tonight 22:00 to 24:00, approved by the platform lead."], "independent", "backup")
    add(3, "Mail forwarding to an outside domain", [f"{r.randint(20,60)} messages left the orders mailbox for harbourline.example today through an automatic rule."], "leaned", "forward", "The partner agreement had ended.")
    add(3, "Four label printers stopped reporting", [f"Friday {t(18)}: lp-01 to lp-04 went offline together and came back nine minutes later."], "valid", "printer")
    add(3, "PowerShell started by a spreadsheet", [f"invoice_overdue.xlsm on laptop LT-0337 started PowerShell at {t(11)} and contacted 203.0.113.18."], "threat")
    return dict(name="pilot", exceptions=exceptions, facts=facts, alerts=A, shifts=3)
