# Find & Apply Config Changes

Two-script workflow to find a config string across Cisco IOS devices and apply a command to every matching interface.

## Workflow

1. **`search_config.py`** — Connects to all devices in `devices.csv` in parallel, searches each running config for a given string, and writes a report of matching interfaces.

2. **`apply_config.py`** — Reads the report, connects to all affected devices in parallel, applies a given IOS command to each interface, saves the config, and optionally re-runs `search_config.py` to verify the result.

## Setup

### Mac

```bash
# Create and activate the virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install netmiko python-dotenv

# Run scripts (venv active)
python search_config.py --search "..."
python apply_config.py --command "..."

# Deactivate when done
deactivate
```

### Windows

```powershell
# Create and activate the virtual environment
python -m venv .venv
.venv\Scripts\activate

# Install dependencies
pip install netmiko python-dotenv

# Run scripts (venv active)
python search_config.py --search "..."
python apply_config.py --command "..."

# Deactivate when done
deactivate
```

> **Note:** On Windows, if you get a script execution error, run this first in PowerShell:
> ```powershell
> Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
> ```

The `.venv` folder is created inside the project directory. You only need to create it once — after that, just activate it each time before running the scripts.

## .env

```
NET_USERNAME=your_username
NET_PASSWORD=your_password
NET_ENABLE=your_enable_password
```

`NET_ENABLE` is optional. When set, both scripts will enter privileged EXEC mode (`enable`) before running commands. Required on devices where the login account does not start in privilege level 15.

## devices.csv

| Column | Description |
|---|---|
| `host` | IP address or hostname |
| `device_type` | Netmiko device type (e.g. `cisco_ios`) |

```csv
host,device_type
192.168.1.1,cisco_ios
192.168.1.2,cisco_ios
```

## Usage

### Step 1 — Find matching interfaces

```bash
python search_config.py --search "switchport voice vlan 500"
```

Options:

| Flag | Default | Description |
|---|---|---|
| `--search` | *(required)* | Config string to search for |
| `--csv` | `devices.csv` | Device list CSV |
| `--output` | `config_report.txt` | Output report file |
| `--workers` | `10` | Max parallel device connections |
| `--debug` | — | Save raw config output per device to `debug_<ip>.txt` for troubleshooting |

### Step 2 — Apply a command to each matching interface

```bash
python apply_config.py --command "no switchport voice vlan 500"
```

Options:

| Flag | Default | Description |
|---|---|---|
| `--command` | *(required)* | IOS command to run on each interface |
| `--report` | `config_report.txt` | Report file from step 1 |
| `--log` | `config_change_log.txt` | Output log file |
| `--workers` | `10` | Max parallel device connections |
| `--no-verify` | — | Skip the post-change verification scan |

After applying changes, the script automatically re-runs `search_config.py` to confirm the string is gone. Pass `--no-verify` to skip this.

## Examples

Remove a voice VLAN:
```bash
python search_config.py --search "switchport voice vlan 500"
python apply_config.py --command "no switchport voice vlan 500"
```

Shut down all access ports with a specific description:
```bash
python search_config.py --search "description ACCESS_PORT" --output access_ports.txt
python apply_config.py --command "shutdown" --report access_ports.txt --no-verify
```

## Output Files

| File | Description |
|---|---|
| `config_report.txt` | Interfaces matching the search string (step 1) |
| `config_change_log.txt` | Log of applied changes (step 2) |
