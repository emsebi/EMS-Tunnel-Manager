"""Read-only diagnostics for an explicitly configured WireGuard peer."""
import argparse
import ipaddress
import json
import re
import subprocess
import time

def handshake_status(output, now=None, max_age=180):
    now = time.time() if now is None else now
    peers = []
    for line in output.splitlines():
        key, stamp = line.split()
        stamp = int(stamp)
        age = max(0, now - stamp) if stamp else None
        peers.append({"public_key": key, "handshake_age_seconds": age,
                      "recent": age is not None and age <= max_age})
    return peers

def run(argv, timeout):
    return subprocess.run(argv, check=True, capture_output=True, text=True,
                          timeout=timeout).stdout

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interface", default="wg0")
    parser.add_argument("--peer-ip", required=True, type=ipaddress.IPv4Address)
    parser.add_argument("--benchmark", action="store_true",
                        help="Run iperf3 against an authorized peer server")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,15}", args.interface):
        parser.error("Invalid interface")
    result = {"interface": args.interface, "peer_ip": str(args.peer_ip)}
    try:
        result["ping"] = run(["ping", "-I", args.interface, "-c", "3", "-W", "2", str(args.peer_ip)], 12)
    except (OSError, subprocess.SubprocessError) as exc:
        result["ping_error"] = str(exc)
    try:
        result["handshakes"] = handshake_status(run(["wg", "show", args.interface, "latest-handshakes"], 5))
    except (OSError, subprocess.SubprocessError) as exc:
        result["handshake_error"] = str(exc)
    if args.benchmark:
        try:
            result["benchmark"] = json.loads(run(["iperf3", "-c", str(args.peer_ip), "-t", "5", "-J"], 15))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            result["benchmark_error"] = str(exc)
    print(json.dumps(result, indent=2))

if __name__ == "__main__":
    main()
