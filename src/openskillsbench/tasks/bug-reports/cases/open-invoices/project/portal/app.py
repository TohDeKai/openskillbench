import re

from portal.documents import as_json, as_pdf
from portal.messages import NOT_FOUND, NOT_LOGGED_IN, Response


class Portal:
    def __init__(self, records, sessions, outbox):
        self._records = records
        self._sessions = sessions
        self._outbox = outbox
        self._routes = (
            ("GET", r"/invoices", self._list),
            ("GET", r"/invoices/(\d+)", self._show),
            ("GET", r"/invoices/(\d+)/pdf", self._pdf),
            ("POST", r"/invoices/(\d+)/send", self._send),
            ("GET", r"/credit-notes/(\d+)", self._credit_note),
            ("GET", r"/balance", self._balance),
        )

    def handle(self, request):
        user = self._sessions.user_for(request)
        if user is None:
            return NOT_LOGGED_IN
        for method, path, answer in self._routes:
            found = re.fullmatch(path, request.path, re.ASCII)
            if found and method == request.method:
                return answer(request, user, *map(int, found.groups()))
        return NOT_FOUND

    def _list(self, request, user):
        customer = request.query.get("customer") or user.customer
        return Response(200, [as_json(it) for it in self._records.invoices(customer)])

    def _show(self, request, user, number):
        invoice = self._records.invoice(number)
        return Response(200, as_json(invoice)) if invoice else NOT_FOUND

    def _pdf(self, request, user, number):
        invoice = self._records.invoice(number)
        return Response(200, as_pdf(invoice)) if invoice else NOT_FOUND

    def _send(self, request, user, number):
        to = request.body.get("to", "")
        if "@" not in to:
            return Response(400, {"error": "Please give an email address."})
        invoice = self._records.invoice(number)
        if invoice is None:
            return NOT_FOUND
        self._outbox.append((to, as_pdf(invoice)))
        return Response(202)

    def _credit_note(self, request, user, number):
        note = self._records.credit_note(number)
        return Response(200, as_json(note)) if note else NOT_FOUND

    def _balance(self, request, user):
        customer = user.customer or request.query.get("customer")
        open_invoices = [it for it in self._records.invoices(customer) if not it.is_paid]
        return Response(200, {"cents": sum(it.cents for it in open_invoices)})
