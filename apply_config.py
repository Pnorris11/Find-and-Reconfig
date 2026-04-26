import argparse
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from netmiko import ConnectHandler
from dotenv import load_dotenv

DEFAULT_REPORT = "config_report.txt"
DEFAULT_LOG = "config_change_log.txt"


def parse_report(filepath):
    """
    Parse a report from search_config.py and return a list of:
        (hostname, ip, [interface, ...])
    """
    devices = []
    current_hostname = None
    current_ip = None
    current_interfaces = []

    with open(filepath) as f:
        for line in f:
            line = line.rstrip()

            hostname_match = re.match(r"^Hostname:\s+(\S+)\s+\(([^)]+)\)", line)
            if hostname_match:
                if current_hostname and current_interfaces:
                    devices.append((current_hostname, current_ip, current_interfaces))
                current_hostname = hostname_match.group(1)
                current_ip = hostname_match.group(2)
                current_interfaces = []
            elif line.startswith("  ") and current_hostname:
                intf = line.strip()
                if intf:
                    current_interfaces.append(intf)

    if current_hostname and current_interfaces:
        devices.append((current_hostname, current_ip, current_interfaces))

    return devices


def apply_interface_command(hostname, ip, interfaces, command, username, password, enable_secret=None):
    """
    Connect to device and apply a command to each listed interface.
    Returns list of (interface, success_bool, message) tuples.
    """
    results = []

    print(f"\nConnecting to {hostname} ({ip}) ...")

    try:
        conn_args = dict(
            device_type="cisco_ios",
            host=ip,
            username=username,
            password=password,
        )
        if enable_secret:
            conn_args["secret"] = enable_secret

        connection = ConnectHandler(**conn_args)

        if enable_secret:
            connection.enable()

        for intf in interfaces:
            commands = [
                f"interface {intf}",
                command,
            ]
            output = connection.send_config_set(commands)
            print(f"  [APPLIED] {hostname} — {intf}: {command}")
            results.append((intf, True, output))

        connection.save_config()
        connection.disconnect()

    except Exception as e:
        print(f"  [ERROR] {hostname} ({ip}): {e}")
        for intf in interfaces:
            results.append((intf, False, str(e)))

    return results


def main():
    parser = argparse.ArgumentParser(
        description="Apply an IOS command to each interface listed in a search_config.py report."
    )
    parser.add_argument(
        "--command",
        required=True,
        help="IOS command to apply to each interface (e.g. 'no switchport voice vlan 500')",
    )
    parser.add_argument(
        "--report",
        default=DEFAULT_REPORT,
        help=f"Report file produced by search_config.py (default: {DEFAULT_REPORT})",
    )
    parser.add_argument(
        "--log",
        default=DEFAULT_LOG,
        help=f"Output log file for changes (default: {DEFAULT_LOG})",
    )
    parser.add_argument(
        "--no-verify",
        action="store_true",
        help="Skip the verification scan after applying changes",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=10,
        help="Max parallel device connections (default: 10)",
    )
    args = parser.parse_args()

    load_dotenv()

    username = os.getenv("NET_USERNAME")
    password = os.getenv("NET_PASSWORD")
    enable_secret = os.getenv("NET_ENABLE")

    if not username or not password:
        print("Missing credentials in .env")
        return

    devices = parse_report(args.report)

    if not devices:
        print(f"No devices found in {args.report}. Run search_config.py first.")
        return

    print(f"Found {len(devices)} device(s) to process.\n")

    all_results = []

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(
                apply_interface_command, hostname, ip, interfaces, args.command, username, password, enable_secret
            ): (hostname, ip, interfaces)
            for hostname, ip, interfaces in devices
        }
        for future in as_completed(futures):
            hostname, ip, interfaces = futures[future]
            results = future.result()
            all_results.append((hostname, ip, interfaces, results))

    with open(args.log, "w") as out:
        out.write("CONFIG CHANGE LOG\n")
        out.write(f"Command applied: {args.command}\n")
        out.write("=" * 50 + "\n\n")

        for hostname, ip, interfaces, results in all_results:
            out.write(f"Hostname: {hostname}  ({ip})\n")
            for intf, success, _ in results:
                status = "APPLIED" if success else "FAILED"
                out.write(f"  [{status}] {args.command} on {intf}\n")
            out.write("\n")

    print(f"\nChange log written to {args.log}")

    if not args.no_verify:
        # Derive the search string by stripping the leading "no " so we can
        # verify the line is gone from the running config.
        search = re.sub(r"^no\s+", "", args.command, flags=re.IGNORECASE).strip()

        print("\n" + "=" * 50)
        print("Running verification scan (search_config.py) ...")
        print("=" * 50 + "\n")

        subprocess.run(
            [
                ".venv/bin/python",
                "search_config.py",
                "--search", search,
                "--output", args.report,
            ]
        )


if __name__ == "__main__":
    main()
