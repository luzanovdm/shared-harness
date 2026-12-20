"""CLI grammar shared by the job runner and lifecycle checks."""
import argparse


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def parse(argv):
    cli = Parser(add_help=False,allow_abbrev=False)
    cli.add_argument("--wait", type=float)
    cli.add_argument("--mode", choices=("run", "status", "hold"), default="run")
    cli.add_argument("lane", choices=("platform", "ios", "android", "general"))
    cli.add_argument("seconds", type=int)
    cli.add_argument("argv", nargs=argparse.REMAINDER)
    args = cli.parse_args(argv)
    wait = args.seconds if args.wait is None else args.wait
    if not 0 < args.seconds <= 86400 or not 0 <= wait <= 86400:
        cli.error("timeout outside bounds")
    if (args.mode == "run") != bool(args.argv):
        raise ValueError("expected a command only for run")
    return args, wait
