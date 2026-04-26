import argparse
import csv
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from netmiko import ConnectHandler
from dotenv import load_dotenv

ANSI_ESCAPE = re.compile(r'\x1b(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')

DEFAULT_CSV = "devices.csv"
DEFAULT_OUTPUT = "config_report.txt"


def get_hostname(output):
    for line in output.splitlines():
        match = re.match(r"^hostname\s+(\S+)", line)
        if match:
            return match.group(1)
    return None


def get_interfaces_with_string(output, search_string):
    """
    Parse 'show running-config' output and return a list of interface names
    that contain the given search string.
    """
    interfaces = []
    current_interface = None

    for line in output.splitlines():
        if re.match(r"^interface\s+", line):
            current_interface = line.strip()
        elif search_string in line and current_interface:
            interfaces.append(current_interface)
        elif line and not line.startswith(" "):
            current_interface = None

    return interfaces


def scan_device(device, search_string, username, password, enable_secret, debug):
    host = device["host"]
    device_type = device["device_type"]

    print(f"\nConnecting to {host} ...")

    try:
        conn_args = dict(
            device_type=device_type,
            host=host,
            username=username,
            password=password,
        )
        if enable_secret:
            conn_args["secret"] = enable_secret

        connection = ConnectHandler(**conn_args)

        if enable_secret:
            connection.enable()

        config = str(connection.send_command("show running-config", read_timeout=60))
        config = ANSI_ESCAPE.sub('', config)
        connection.disconnect()

        if debug:
            debug_path = f"debug_{host.replace('.', '_')}.txt"
            with open(debug_path, "w") as dbg:
                dbg.write(config)
            print(f"[DEBUG] Raw config saved to {debug_path} ({len(config.splitlines())} lines)")

        hostname = get_hostname(config) or host
        interfaces = get_interfaces_with_string(config, search_string)

        if interfaces:
            print(f"[FOUND] {hostname} ({host}) — {len(interfaces)} interface(s)")
            for intf in interfaces:
                print(f"   {intf}")
            return (hostname, host, interfaces)
        else:
            print(f"[OK] {hostname} ({host}) — no match found")
            return None

    except Exception as e:
        print(f"[ERROR] {host} : {e}")
        return None


def main():
    parser = argparse.ArgumentParser(
        description="Search for a config string across Cisco IOS devices and report which interfaces contain it."
    )
    parser.add_argument(
        "--search",
        required=True,
        help="Config string to search for (e.g. 'switchport voice vlan 500')",
    )
    parser.add_argument(
        "--csv",
        default=DEFAULT_CSV,
        help=f"CSV file with device list (default: {DEFAULT_CSV})",
    )
    parser.add_argument(
        "--output",
        default=DEFAULT_OUTPUT,
        help=f"Output report file (default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Save raw config output per device for troubleshooting",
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

    with open(args.csv) as f:
        reader = csv.DictReader(f)
        devices = list(reader)

    results = []

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(
                scan_device, device, args.search, username, password, enable_secret, args.debug
            ): device
            for device in devices
        }
        for future in as_completed(futures):
            result = future.result()
            if result:
                results.append(result)

    with open(args.output, "w") as out:
        out.write(f"CONFIG SEARCH REPORT: {args.search}\n")
        out.write("=" * 50 + "\n\n")

        if results:
            for hostname, host, interfaces in results:
                out.write(f"Hostname: {hostname}  ({host})\n")
                for intf in interfaces:
                    intf_name = re.sub(r"^interface\s+", "", intf)
                    out.write(f"  {intf_name}\n")
                out.write("\n")
        else:
            out.write(f"No interfaces with '{args.search}' found.\n")

    print(f"\nReport written to {args.output}")


if __name__ == "__main__":
    main()
