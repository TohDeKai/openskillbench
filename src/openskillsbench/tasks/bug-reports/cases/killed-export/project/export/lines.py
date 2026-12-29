import csv
import io

from export.database import Sale


class BadSale(Exception):
    """A sale that the accountants could not book."""


def first_line(sales, cents):
    return f"# sales={sales} cents={cents}"


def column_names():
    return _csv(Sale._fields)


def line_for(sale):
    if not isinstance(sale.cents, int) or not isinstance(sale.pieces, int):
        raise BadSale(f"Sale {sale.id} has no proper amount.")
    return _csv(sale)


def _csv(values):
    line = io.StringIO()
    csv.writer(line, lineterminator="").writerow(values)
    return line.getvalue()
