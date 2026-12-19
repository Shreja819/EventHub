"""
Task 3 proof for the report:  python manage.py demo_queries

Prints (1) the N+1 problem vs the select_related fix with real query counts,
(2) the Q-object query and (3) the F-expression query, with readable SQL.
"""
import re

from django.core.management.base import BaseCommand
from django.db import connection
from django.test.utils import CaptureQueriesContext

from events.models import Event

WIDTH = 74


def pretty_sql(sql):
    """Collapse the long column list and put each clause on its own line."""
    sql = re.sub(r"^SELECT .*? FROM", "SELECT <all event, category, organizer columns>\nFROM", sql, count=1, flags=re.S)
    for keyword in ("INNER JOIN", "LEFT OUTER JOIN", "WHERE", "ORDER BY"):
        sql = sql.replace(f" {keyword} ", f"\n  {keyword} ")
    sql = sql.replace(" OR ", "\n      OR ").replace(" AND ", "\n      AND ")
    return "\n".join("    " + line for line in sql.splitlines())


def table(rows, headers, widths):
    """Return a simple ASCII table as a string."""
    sep = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    fmt = "| " + " | ".join(f"{{:<{w}}}" for w in widths) + " |"
    lines = [sep, fmt.format(*headers), sep]
    lines += [fmt.format(*[str(c) for c in row]) for row in rows]
    lines.append(sep)
    return "\n".join("    " + line for line in lines)


class Command(BaseCommand):
    help = "Demonstrate the N+1 fix and the Q / F expression queries."

    def heading(self, text):
        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("=" * WIDTH))
        self.stdout.write(self.style.MIGRATE_HEADING(f" {text}"))
        self.stdout.write(self.style.MIGRATE_HEADING("=" * WIDTH))

    def handle(self, *args, **options):
        # 1. N+1 ---------------------------------------------------------------
        self.heading("1) N+1 QUERY BOTTLENECK  (events + category + organizer)")

        with CaptureQueriesContext(connection) as naive:
            events = Event.objects.filter(is_active=True)  # 1 query ...
            rows = [(e.title, e.category.name, e.organizer.email) for e in events]  # ... + 2 per event
        with CaptureQueriesContext(connection) as optimized:
            rows = [(e.title, e.category.name, e.organizer.email) for e in Event.objects.catalog()]
        with CaptureQueriesContext(connection) as attendees:
            for e in Event.objects.catalog().with_attendees():
                _ = [r.user.email for r in e.registrations.all()]

        count = len(rows)
        self.stdout.write("")
        self.stdout.write(
            table(
                [
                    ("BEFORE: plain filter(), no select_related", len(naive), f"1 + 2 x {count} events"),
                    ("AFTER : Event.objects.catalog()", len(optimized), "1 JOIN query"),
                    ("AFTER : catalog().with_attendees()", len(attendees), "events + 1 prefetch"),
                ],
                ("Approach", "Queries", "Why"),
                (42, 7, 22),
            )
        )
        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS(f"  Result: {len(naive)} queries  ->  {len(optimized)} query for {count} events"))
        self.stdout.write("\n  SQL of the optimized catalog query:\n")
        self.stdout.write(pretty_sql(optimized[0]["sql"]))

        # 2. Q objects ---------------------------------------------------------
        self.heading("2) Q OBJECT  ->  price < 50.00  OR  category slug = 'webdev'")
        qs = Event.objects.with_related().affordable_or_webdev()
        self.stdout.write("\n  ORM code:\n")
        self.stdout.write("    Event.objects.filter(Q(price__lt=Decimal('50.00')) | Q(category__slug='webdev'))\n")
        self.stdout.write("  SQL:\n")
        self.stdout.write(pretty_sql(str(qs.query)))
        self.stdout.write("\n  Result:\n")
        self.stdout.write(
            table(
                [(e.title, f"{e.price:.2f}", e.category.slug, "yes" if e.is_active else "no") for e in qs],
                ("Event", "Price ($)", "Category", "Active"),
                (28, 9, 14, 6),
            )
        )

        # 3. F expressions -----------------------------------------------------
        self.heading("3) F EXPRESSION  ->  registered_attendees > max_capacity")
        qs = Event.objects.with_related().over_capacity()
        self.stdout.write("\n  ORM code:\n")
        self.stdout.write("    Event.objects.filter(registered_attendees__gt=F('max_capacity'))\n")
        self.stdout.write("  SQL:\n")
        self.stdout.write(pretty_sql(str(qs.query)))
        self.stdout.write("\n  Result:\n")
        self.stdout.write(
            table(
                [(e.title, e.registered_attendees, e.max_capacity, e.registered_attendees - e.max_capacity) for e in qs],
                ("Event", "Registered", "Capacity", "Over by"),
                (28, 10, 8, 7),
            )
        )
        self.stdout.write("")