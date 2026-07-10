import anvil.server
import anvil.tables as tables
import anvil.tables.query as q
from anvil.tables import app_tables
import anvil
import datetime

# ---------------------------------------------------------------------------
# Event Platform - Owner Console : server-side business logic ("the backend")
#
# Business model: the platform is a marketplace for event organizers. It earns
# a COMMISSION on every organizer's ticket revenue (GMV = Gross Merchandise
# Value). Each month every organizer is billed an INVOICE for the commission
# they owe. The owner needs one place to see and export this billing data.
# ---------------------------------------------------------------------------

# Commission rate charged for each subscription plan.
PLANS = {"Free": 0.08, "Pro": 0.05, "Business": 0.03}

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# (name, email, plan, status, joined)
_ORGANIZERS = [
    ("Bangkok Runners Club", "hello@bkkrunners.co.th", "Pro",      "Active",    datetime.date(2025, 6, 12)),
    ("MUIC Music Society",   "events@muic.edu",        "Free",     "Active",    datetime.date(2025, 9, 3)),
    ("TechConf Asia",        "team@techconf.asia",     "Business", "Active",    datetime.date(2024, 11, 20)),
    ("Chiang Mai Food Fest", "info@cmfoodfest.com",    "Pro",      "Active",    datetime.date(2025, 2, 27)),
    ("Indie Game Meetup",    "hi@indiegamemeetup.gg",  "Free",     "Suspended", datetime.date(2025, 10, 8)),
]

# (ref, title, organizer, year, month, day, participants, ticket_price)
_EVENTS = [
    ("E001", "Sunday Half Marathon", "Bangkok Runners Club", 2026, 4, 12, 320, 450),
    ("E002", "Night Trail 10K",      "Bangkok Runners Club", 2026, 5, 17, 210, 500),
    ("E003", "Riverside Fun Run",    "Bangkok Runners Club", 2026, 6, 14, 180, 350),
    ("E004", "Spring Recital",       "MUIC Music Society",   2026, 4, 26,  90, 200),
    ("E005", "Jazz Night",           "MUIC Music Society",   2026, 6,  6, 140, 250),
    ("E006", "Cloud & AI Summit",    "TechConf Asia",        2026, 5,  8, 640, 1800),
    ("E007", "DevOps Workshop",      "TechConf Asia",        2026, 6, 19, 120, 2500),
    ("E008", "Street Food Festival", "Chiang Mai Food Fest", 2026, 4,  5, 850, 150),
    ("E009", "Craft Beer & BBQ",     "Chiang Mai Food Fest", 2026, 5, 24, 430, 300),
    ("E010", "Northern Coffee Fair", "Chiang Mai Food Fest", 2026, 6, 21, 510, 180),
    ("E011", "Indie Showcase Vol.4", "Indie Game Meetup",    2026, 4, 30, 160, 120),
    ("E012", "Retro Arcade Night",   "Indie Game Meetup",    2026, 5, 29, 110, 150),
]


def _rate_for(plan):
    return PLANS.get(plan, 0.05)


def _period(year, month):
    return "%04d-%02d" % (year, month)


def _fmt_date(d):
    return "%02d %s %d" % (d.day, MONTHS[d.month - 1], d.year)


@anvil.server.callable
def seed_demo_data():
    """Fill the three tables with realistic demo data - only if still empty."""
    if len(app_tables.organizers.search()) > 0:
        return "already-seeded"

    rate = {}
    for name, email, plan, status, joined in _ORGANIZERS:
        r = _rate_for(plan)
        rate[name] = r
        app_tables.organizers.add_row(name=name, email=email, plan=plan,
                                      commission_rate=r, status=status, joined=joined)

    # Create events and accumulate monthly commission per (organizer, period).
    buckets = {}
    for ref, title, org, y, m, d, part, price in _EVENTS:
        gmv = part * price
        commission = int(round(gmv * rate[org]))
        app_tables.events.add_row(ref=ref, title=title, organizer_name=org,
                                  event_date=datetime.date(y, m, d),
                                  participants=part, ticket_price=price,
                                  gmv=gmv, commission=commission, status="Approved")
        b = buckets.setdefault((org, _period(y, m)), [0, 0, m])
        b[0] += gmv
        b[1] += commission

    # Turn the monthly buckets into invoices. Older months are already Paid;
    # June (the latest month) is still Due; the suspended org has an Overdue bill.
    for (org, period), (gmv, commission, m) in buckets.items():
        status = "Paid"
        if m == 6:
            status = "Due"
        if org == "Indie Game Meetup" and m == 5:
            status = "Overdue"
        year = int(period[:4])
        app_tables.invoices.add_row(organizer_name=org, period=period, gmv=gmv,
                                    commission=commission, status=status,
                                    issued=datetime.date(year, m, 28))
    return "seeded"


@anvil.server.callable
def get_dashboard_stats():
    orgs = list(app_tables.organizers.search())
    events = list(app_tables.events.search())
    invoices = list(app_tables.invoices.search())

    by = {}
    for i in invoices:
        by[i['organizer_name']] = by.get(i['organizer_name'], 0) + i['commission']
    by_organizer = [{"name": k, "commission": v} for k, v in by.items()]
    by_organizer.sort(key=lambda r: r['commission'], reverse=True)

    return {
        "organizers": len(orgs),
        "active_organizers": sum(1 for o in orgs if o['status'] == 'Active'),
        "events": len(events),
        "participants": sum(e['participants'] for e in events),
        "gmv": sum(e['gmv'] for e in events),
        "commission_earned": sum(i['commission'] for i in invoices),
        "commission_collected": sum(i['commission'] for i in invoices if i['status'] == 'Paid'),
        "commission_outstanding": sum(i['commission'] for i in invoices if i['status'] in ('Due', 'Overdue')),
        "by_organizer": by_organizer,
    }


@anvil.server.callable
def list_organizers():
    events = list(app_tables.events.search())
    invoices = list(app_tables.invoices.search())
    out = []
    for o in app_tables.organizers.search():
        name = o['name']
        mine = [e for e in events if e['organizer_name'] == name]
        due = sum(i['commission'] for i in invoices
                  if i['organizer_name'] == name and i['status'] in ('Due', 'Overdue'))
        out.append({
            "name": name,
            "plan": o['plan'],
            "rate_pct": round(o['commission_rate'] * 100, 1),
            "status": o['status'],
            "events": len(mine),
            "participants": sum(e['participants'] for e in mine),
            "gmv": sum(e['gmv'] for e in mine),
            "commission_due": due,
        })
    out.sort(key=lambda r: r['gmv'], reverse=True)
    return out


@anvil.server.callable
def toggle_organizer_status(name):
    row = app_tables.organizers.get(name=name)
    if row is not None:
        row.update(status=('Suspended' if row['status'] == 'Active' else 'Active'))


@anvil.server.callable
def mark_organizer_paid(name):
    n = 0
    for inv in app_tables.invoices.search(organizer_name=name):
        if inv['status'] in ('Due', 'Overdue'):
            inv.update(status='Paid')
            n += 1
    return n


@anvil.server.callable
def list_events(status=None, organizer=None):
    events = list(app_tables.events.search())
    events.sort(key=lambda e: e['event_date'])
    out = []
    for e in events:
        if status and e['status'] != status:
            continue
        if organizer and e['organizer_name'] != organizer:
            continue
        out.append({
            "ref": e['ref'],
            "title": e['title'],
            "organizer_name": e['organizer_name'],
            "date_str": _fmt_date(e['event_date']),
            "participants": e['participants'],
            "gmv": e['gmv'],
            "commission": e['commission'],
            "status": e['status'],
        })
    return out


@anvil.server.callable
def set_event_status(ref, status):
    row = app_tables.events.get(ref=ref)
    if row is not None:
        row.update(status=status)


@anvil.server.callable
def list_organizer_names():
    return sorted(o['name'] for o in app_tables.organizers.search())


@anvil.server.callable
def list_periods():
    return sorted({i['period'] for i in app_tables.invoices.search()})


def _report_rows(organizer, period):
    rows = []
    for i in app_tables.invoices.search():
        if organizer and i['organizer_name'] != organizer:
            continue
        if period and i['period'] != period:
            continue
        rows.append({
            "organizer_name": i['organizer_name'],
            "period": i['period'],
            "gmv": i['gmv'],
            "commission": i['commission'],
            "status": i['status'],
            "issued_str": _fmt_date(i['issued']),
        })
    rows.sort(key=lambda r: (r['period'], r['organizer_name']))
    return rows


@anvil.server.callable
def get_report_rows(organizer=None, period=None):
    return _report_rows(organizer, period)


def _csv_cell(value):
    s = str(value)
    if any(ch in s for ch in (',', '"', '\n')):
        return '"' + s.replace('"', '""') + '"'
    return s


@anvil.server.callable
def export_report_csv(organizer=None, period=None):
    rows = _report_rows(organizer, period)
    lines = ["Organizer,Period,GMV (THB),Commission (THB),Status,Issued"]
    total_gmv = 0
    total_comm = 0
    for r in rows:
        total_gmv += r['gmv']
        total_comm += r['commission']
        lines.append(",".join(_csv_cell(c) for c in
                     [r['organizer_name'], r['period'], r['gmv'],
                      r['commission'], r['status'], r['issued_str']]))
    lines.append("")
    lines.append(",".join(_csv_cell(c) for c in
                 ["TOTAL", "", total_gmv, total_comm, "", ""]))
    text = "\r\n".join(lines)
    return anvil.BlobMedia("text/csv", text.encode("utf-8"), name="commission_report.csv")
