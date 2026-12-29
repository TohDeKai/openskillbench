import hashlib
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from export.database import all_sales, connect
from export.lines import column_names, first_line, line_for


@dataclass(frozen=True)
class Summary:
    sales: int
    cents: int
    sha256: str


def export_sales(database, target):
    target = Path(target)
    with closing(connect(database)) as connection:
        sales = sorted(all_sales(connection), key=lambda sale: (sale.day, sale.id))
    lines = [line_for(sale) for sale in sales]
    cents = sum(sale.cents for sale in sales)
    content = "\n".join([first_line(len(sales), cents), column_names(), *lines]) + "\n"
    target.write_bytes(content.encode())
    sha256 = hashlib.sha256(target.read_bytes()).hexdigest()
    return Summary(len(sales), cents, sha256)
