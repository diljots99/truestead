#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""

import os
import sys


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    from django.core.management import execute_from_command_line
    from django.core.servers.basehttp import WSGIServer

    # runserver keeps only 10 connections waiting, and Windows refuses the rest. One page asks for
    # more than that at once, which showed up in Next.js as "fetch failed". Development only.
    WSGIServer.request_queue_size = 128
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
