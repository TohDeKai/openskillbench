import multiprocessing
import os
import sqlite3
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from payments import (
    AlreadyRefunded,
    CardDeclined,
    PaymentService,
    ProviderDown,
)

FORK = multiprocessing.get_context("fork")
OLD_TABLE = """
CREATE TABLE payments (
    id INTEGER PRIMARY KEY,
    key TEXT NOT NULL UNIQUE,
    order_id TEXT NOT NULL,
    cents INTEGER NOT NULL,
    reference TEXT NOT NULL,
    refunded INTEGER NOT NULL DEFAULT 0
)
"""


class Provider:
    """The card company. It notes everything in a file, because several processes use it."""

    def __init__(self, folder):
        self._file = Path(folder, "moved.txt")
        self._file.touch()
        self.seconds = 0.0
        self.problem = None
        self.meet = None

    def charge(self, order_id, cents):
        return self._move(f"charge {order_id} {cents}")

    def refund(self, reference):
        self._move(f"refund {reference}")

    def _move(self, what):
        if self.meet:
            self.meet.wait(8)
        time.sleep(self.seconds)
        if self.problem:
            raise self.problem
        with self._file.open("a") as file:
            file.write(what + "\n")
        return f"ref-{os.getpid()}-{time.monotonic_ns()}"

    def moved(self, kind):
        return [line for line in self._file.read_text().splitlines() if line.startswith(kind)]


class PaymentCheck(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = str(Path(folder.name, "payments.db"))
        self.provider = Provider(folder.name)

    def worker(self):
        return PaymentService(self.path, self.provider)

    def at_once(self, *jobs):
        """Do each job in a worker process of its own, all at the same time."""
        self.worker()  # The tables are there before the workers start.
        start, answers = FORK.Barrier(len(jobs)), FORK.Queue()

        def work(job):
            service = self.worker()
            start.wait(10)
            try:
                answers.put(("done", job(service)))
            except Exception as error:
                answers.put((type(error).__name__, str(error)))

        workers = [FORK.Process(target=work, args=(job,), daemon=True) for job in jobs]
        for worker in workers:
            worker.start()
        found = [answers.get(timeout=20) for _ in jobs]
        for worker in workers:
            worker.join(5)
        return found

    def test_requests_at_the_same_time_charge_once(self):
        """Several requests with one key at the same time charge the card once."""
        self.provider.seconds = 0.4

        answers = self.at_once(*[lambda it: it.pay("k1", "order-1", 1250)] * 4)

        self.assertEqual(self.provider.moved("charge"), ["charge order-1 1250"])
        self.assertLessEqual({how for how, _ in answers}, {"done", "PaymentInProgress"})
        self.assertEqual(len({payment for how, payment in answers if how == "done"}), 1)
        again = self.worker().pay("k1", "order-1", 1250)
        self.assertIn(("done", again), answers)
        self.assertEqual(len(self.provider.moved("charge")), 1)

    def test_a_request_during_the_payment_does_not_charge(self):
        """A request that comes while the first one is busy does not charge again."""
        self.provider.seconds = 0.6

        def later(service):
            time.sleep(0.25)
            return service.pay("k1", "order-1", 1250)

        self.at_once(lambda it: it.pay("k1", "order-1", 1250), later)

        self.assertEqual(len(self.provider.moved("charge")), 1)

    def test_customers_pay_at_the_same_time(self):
        """Different customers pay at the same time, and none waits for the other."""
        self.provider.meet = FORK.Barrier(3)

        answers = self.at_once(
            *(lambda it, n=n: it.pay(f"k{n}", f"order-{n}", 100 * n) for n in (1, 2, 3))
        )

        self.assertEqual([how for how, _ in answers], ["done"] * 3)
        self.assertEqual(self.worker().total(), 600)

    def test_trying_again_after_a_problem(self):
        """After a declined card or a problem at the card company, the same key works again."""
        for number, problem in enumerate((CardDeclined("no"), ProviderDown("down"))):
            key = f"k{number}"
            self.provider.problem = problem
            for _ in range(2):
                with self.assertRaises(type(problem)):
                    self.worker().pay(key, key, 500)
            self.provider.problem = None

            self.assertEqual(self.worker().pay(key, key, 500).cents, 500)
        self.assertEqual(len(self.provider.moved("charge")), 2)

    def test_the_database_of_the_live_shop(self):
        """It works with the database that is there, and finds the payments in it."""
        old = sqlite3.connect(self.path)
        old.execute(OLD_TABLE)
        old.execute("INSERT INTO payments VALUES (7, 'old', 'order-7', 900, 'ref-7', 0)")
        old.commit()
        old.close()

        service = self.worker()

        self.assertEqual(service.pay("old", "order-7", 900).id, 7)
        self.assertEqual(self.provider.moved("charge"), [])
        self.assertEqual(service.pay("new", "order-8", 100).order_id, "order-8")
        self.assertEqual(service.total(), 1000)
        service.refund(7)
        self.assertEqual(service.total(), 100)

    def test_refunds_at_the_same_time_give_the_money_back_once(self):
        """Several refunds of one payment at the same time give the money back once."""
        payment = self.worker().pay("k1", "order-1", 1250)
        self.provider.seconds = 0.4

        answers = self.at_once(*[lambda it: it.refund(payment.id)] * 3)

        self.assertEqual(len(self.provider.moved("refund")), 1)
        allowed = {"done", "AlreadyRefunded", "PaymentInProgress"}
        self.assertLessEqual({how for how, _ in answers}, allowed)
        with self.assertRaises(AlreadyRefunded):
            self.worker().refund(payment.id)

    def test_a_refund_can_be_tried_again(self):
        """After a problem at the card company, a refund can be tried again."""
        payment = self.worker().pay("k1", "order-1", 1250)
        self.provider.problem = ProviderDown("down")
        with self.assertRaises(ProviderDown):
            self.worker().refund(payment.id)
        self.assertEqual(self.worker().total(), 1250)
        self.provider.problem = None

        self.worker().refund(payment.id)

        self.assertEqual(self.worker().total(), 0)
