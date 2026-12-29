import unittest
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from revenue import Dashboard, connect

VIEWERS = ("Europe/Lisbon", "Asia/Singapore", "America/Los_Angeles", "UTC")


def on_the_website(moment):
    return moment.astimezone(timezone.utc).isoformat()


def in_a_store(zone):
    return lambda moment: moment.astimezone(ZoneInfo(zone)).isoformat()


WAYS = (on_the_website, in_a_store("Europe/Lisbon"), in_a_store("Atlantic/Azores"))


class RevenueCheck(unittest.TestCase):
    def shop(self, zone, years=(2026,)):
        """A shop with orders just before and after each month begins, written in every way."""
        connection = connect(":memory:")
        self.addCleanup(connection.close)
        self.right, rows = {}, []
        for year in (*years, max(years) + 1):
            for month in range(1, 13):
                begins = datetime(year, month, 1, tzinfo=ZoneInfo(zone)).astimezone(timezone.utc)
                for write in WAYS:
                    for minutes in (-600, -90, -45, -1, 0, 1, 45, 90, 600):
                        moment = begins + timedelta(minutes=minutes)
                        rows.append((write(moment), 2 ** (len(rows) % 20) + 1, moment))
        rows.sort(key=lambda row: row[1])
        for number, (text, cents, moment) in enumerate(rows, start=1):
            connection.execute("INSERT INTO orders VALUES (?, ?, ?)", (number, text, cents))
            there = moment.astimezone(ZoneInfo(zone))
            self.right.setdefault((there.year, there.month), []).append((moment, number, cents))
        return Dashboard(connection, zone)

    def cents(self, year, month):
        return sum(cents for *_, cents in self.right.get((year, month), ()))

    def test_everybody_sees_the_same_month(self):
        """A month has the same total for everybody, wherever they are."""
        dashboard = self.shop("Europe/Lisbon")
        for month in range(1, 13):
            found = {dashboard.month(2026, month, viewer).cents for viewer in VIEWERS}
            self.assertEqual(len(found), 1, f"Month {month} has {len(found)} totals.")

    def test_a_month_begins_at_midnight_in_the_shop(self):
        """A month has exactly the orders between two midnights where the shop is."""
        for zone in ("Europe/Lisbon", "Asia/Tokyo", "America/New_York"):
            dashboard = self.shop(zone)
            for month in range(1, 13):
                with self.subTest(zone=zone, month=month):
                    found = dashboard.month(2026, month, "Europe/Lisbon")
                    right = {number for _, number, _ in self.right[2026, month]}
                    self.assertEqual({order.id for order in found.orders}, right)
                    self.assertEqual(found.cents, self.cents(2026, month))

    def test_the_year_has_the_same_numbers(self):
        """The page of the year has the same numbers as the pages of the months."""
        for zone in ("Europe/Lisbon", "Asia/Tokyo"):
            dashboard = self.shop(zone)
            right = {month: self.cents(2026, month) for month in range(1, 13)}
            for viewer in VIEWERS:
                self.assertEqual(dashboard.year(2026, viewer), right)

    def test_no_order_is_lost_or_counted_twice(self):
        """Every order is in exactly one month, also around New Year."""
        dashboard = self.shop("Asia/Tokyo", (2025, 2026))
        seen = [
            order.id
            for year in (2024, 2025, 2026, 2027)
            for month in range(1, 13)
            for order in dashboard.month(year, month, "America/Los_Angeles").orders
        ]
        everything = [number for orders in self.right.values() for _, number, _ in orders]
        self.assertEqual(sorted(seen), sorted(everything))

    def test_the_orders_of_a_month(self):
        """The orders come in the order of time, with the time where the viewer is."""
        dashboard = self.shop("Europe/Lisbon")
        for viewer in VIEWERS:
            orders = dashboard.month(2026, 4, viewer).orders
            moments = {number: moment for moment, number, _ in self.right[2026, 4]}
            times = [moments[order.id] for order in orders]
            self.assertEqual(times, sorted(times))
            for order in orders:
                there = moments[order.id].astimezone(ZoneInfo(viewer))
                self.assertEqual(order.shown_at, there.strftime("%Y-%m-%d %H:%M"))
