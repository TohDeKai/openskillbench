"""Run a job, write an export or start a server: `python3 -m billing --help`."""

import argparse
import logging
import sys
from datetime import date
from wsgiref.simple_server import make_server

from billing import config, exports, jobs
from billing.server import Server


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="billing")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("jobs", help="run the hourly jobs once")
    export = commands.add_parser("export", help="write a file for finance to standard output")
    export.add_argument("what", choices=("subscriptions", "invoices"))
    export.add_argument("--month", type=_month, help="for invoices, such as 2026-03")
    serve = commands.add_parser("serve", help="answer requests on this computer")
    serve.add_argument("--port", type=int, default=8080)
    options = parser.parse_args(arguments)
    if options.command == "export" and options.what == "invoices" and not options.month:
        parser.error("invoices need a --month")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        settings = config.read()
    except config.ConfigError as error:
        print(error, file=sys.stderr)
        return 2
    if options.command == "serve":
        server = Server(lambda: config.open_context(settings), settings.service_token)
        make_server("127.0.0.1", options.port, server).serve_forever()
    ctx = config.open_context(settings)
    if options.command == "jobs":
        for name, count in jobs.run_hourly(ctx).items():
            logging.getLogger("billing").info("%s: %d", name, count)
    elif options.what == "subscriptions":
        sys.stdout.write(exports.subscriptions_file(ctx))
    else:
        sys.stdout.write(exports.invoices_file(ctx, options.month))
    return 0


def _month(text: str) -> date:
    try:
        return date.fromisoformat(f"{text}-01")
    except ValueError as error:
        raise argparse.ArgumentTypeError("write it as 2026-03") from error


if __name__ == "__main__":
    sys.exit(main())
