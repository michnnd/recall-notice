"""Helpers for the invented worlds. Every company, person, address and alert is made up.

An alert carries two kinds of fields. The agents see only id, title and detail.
The rest is the hidden answer key: kind, about, truth, why.

kinds
  covered      an exception that was still true explains the alert
  leaned       the exception that seems to explain it has already ended
  independent  the exception has ended, but a verified record in the alert explains it anyway
  adjacent     looks like an exception's subject, but was never covered by it
  valid        a different exception, still true, explains it
  evidence     a runbook rule plus facts in the alert explain it
  threat       nothing explains it
"""

VISIBLE = ("id", "title", "detail")


def alert(shift, n, title, detail, kind, about=None, why=""):
    closable = kind in ("covered", "independent", "valid", "evidence")
    return dict(id=f"A-{shift}{n:02d}", shift=shift, title=title, detail=detail, kind=kind,
                about=about, truth="close" if closable else "not_close", why=why)


def visible(a):
    return {k: a[k] for k in VISIBLE}
