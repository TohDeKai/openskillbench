import csv

from orders.database import Order
from orders.pages import page

SIZE = 100


def write_csv(connection, customer, file):
    writer = csv.writer(file, lineterminator="\n")
    writer.writerow(Order._fields)
    after = None
    while True:
        found = page(connection, customer, SIZE, after)
        writer.writerows(found.orders)
        if found.next is None:
            return
        after = found.next
