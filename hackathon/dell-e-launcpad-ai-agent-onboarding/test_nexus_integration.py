#!/usr/bin/env python3
"""
Nexus VM Provisioning — Interactive Script

Three paths:
  Option 1 — You already have a VM IP address and SSH details → setup environment
  Option 2 — Create a new VM via the Nexus portal (browser automation) → optional setup
"""

import asyncio
import glob
import json
import logging
import os
import select
import sys

from dotenv import load_dotenv
load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")

# ── Local screenshot directory (auto-cleaned on exit) ─────────────── #
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
TMP_DIR = os.path.join(SCRIPT_DIR, "tmp")
os.makedirs(TMP_DIR, exist_ok=True)
# Tell nexus_browser to use the local tmp folder
os.environ["NEXUS_SCREENSHOT_DIR"] = TMP_DIR

# ── Timed input helper ────────────────────────────────────────────── #
INPUT_TIMEOUT = int(os.getenv("INPUT_TIMEOUT_SECS", "180"))  # 3 minutes

# ── Default VM image name (read once from .env) ───────────────────── #
DEFAULT_VM_IMAGE = os.getenv("NEXUS_DEFAULT_VM_IMAGE", "")


def _flush_stdin():
    """Drain any buffered input on stdin so the next read is fresh."""
    import termios
    try:
        termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
    except (termios.error, ValueError, OSError):
        # Not a real TTY, or not supported — drain via non-blocking reads
        while True:
            ready, _, _ = select.select([sys.stdin], [], [], 0)
            if not ready:
                break
            sys.stdin.readline()


def timed_input(prompt: str, timeout: int = INPUT_TIMEOUT) -> str:
    """Read a line from stdin with a timeout.

    Returns the stripped user input, or raises SystemExit if the
    timeout expires without any input.
    """
    mins, secs = divmod(timeout, 60)
    timeout_label = f"{mins}m{secs:02d}s" if mins else f"{secs}s"
    sys.stdout.write(f"{prompt}(timeout: {timeout_label}): ")
    sys.stdout.flush()

    ready, _, _ = select.select([sys.stdin], [], [], timeout)
    if ready:
        value = sys.stdin.readline().rstrip("\n")
        return value.strip()

    # Timeout — no input received
    print(f"\n\n  No input received within {timeout_label}. Cancelling execution.")
    sys.exit(1)


def required_input(prompt: str, timeout: int = INPUT_TIMEOUT) -> str:
    """Same as timed_input but rejects empty values (retries once)."""
    value = timed_input(prompt, timeout)
    if value:
        return value
    # One retry
    print("  ⚠️  A value is required.")
    value = timed_input(prompt, timeout)
    if value:
        return value
    print("\n  ❌ No value provided. Cancelling execution.")
    sys.exit(1)


def print_banner():
    print()
    print("=" * 62)
    print("   LaunchPad AI Agent — Nexus VM Provisioning")
    print("=" * 62)
    print()
    print("  Choose an option:")
    print()
    print("  [1] I already have a VM (IP address + SSH details)")
    print("      → Connect and install dev environment automatically")
    print("  [2] Create a new VM via Nexus portal (browser automation)")
    print("      → Provision VM, then optionally install dev environment")
    print()
    print("  Supported OS: Ubuntu 24.04 / 22.04, OpenSUSE Leap 15.x")
    print("  The OS is auto-detected — commands adapt automatically.")
    print()
    print("  If a previous setup was interrupted, completed steps are")
    print("  automatically skipped on re-run (checkpoint-based resume).")
    print()


async def run_vm_setup(vm_details: dict) -> bool:
    """Run the full VM environment setup over SSH.

    Prompts for credentials if not already in vm_details,
    then installs all software (Python, Java 21, Go, Docker, etc.)
    following the oie-dev-docs guide.

    The OS type is auto-detected from the VM image name (if available)
    and confirmed via SSH ``/etc/os-release``.  The default SSH user
    is adjusted accordingly (``ubuntu`` for Ubuntu, ``root`` for
    OpenSUSE).

    Returns True if setup was successful.
    """
    from src.tools.vm_setup import VMSetup, detect_os_type, default_ssh_user_for_os

    ip = vm_details.get("ip_address", "")
    if not ip:
        print("  No VM IP address available — cannot run setup.")
        return False

    # Detect OS type from image name hint (confirmed on the VM via SSH)
    image_hint = vm_details.get("os", "") or vm_details.get("image", "") or DEFAULT_VM_IMAGE
    os_type = detect_os_type(image_hint)
    default_user = default_ssh_user_for_os(os_type) if os_type else "ubuntu"

    print("\n  =============================================")
    print("  VM Environment Setup")
    print("  =============================================")
    print(f"  VM IP: {ip}")
    if os_type:
        print(f"  Detected OS: {os_type} (from image: {image_hint})")
    print()

    # Prompt for SSH credentials
    _flush_stdin()
    ssh_user = vm_details.get("ssh_user", "")
    ssh_password = vm_details.get("ssh_password", "")
    ssh_key = vm_details.get("ssh_key_path", "")

    if not ssh_user:
        ssh_user = timed_input(f"  SSH username [{default_user}] ") or default_user
    else:
        print(f"  SSH username: {ssh_user}")

    auth_method = timed_input("  Auth method — [1] Password  [2] SSH key [1] ") or "1"

    if auth_method == "2":
        if not ssh_key:
            ssh_key = timed_input("  SSH key path [~/.ssh/id_rsa] ") or "~/.ssh/id_rsa"
        ssh_password = ""
    else:
        if not ssh_password:
            import getpass
            try:
                ssh_password = getpass.getpass("  SSH password: ")
            except EOFError:
                ssh_password = timed_input("  SSH password ")
        ssh_key = ""

    # Optional: Git credentials for Dell GitHub
    print()
    setup_git = timed_input("  Configure Dell Git credentials? (y/n) [n] ") or "n"
    git_username = ""
    git_token = ""
    git_email = ""
    git_fullname = ""
    if setup_git.lower() in ("y", "yes"):
        git_username = timed_input("  Git username (Dell NT ID) ")
        git_token = timed_input("  Git personal access token ")
        git_email = timed_input("  Git email [username@dell.com] ") or f"{git_username}@dell.com"
        git_fullname = timed_input("  Git full name ")

    # Optional: Clone repo and run make targets to verify the environment
    repo_url = ""
    verify_repo = False
    if git_username and git_token:
        print()
        do_verify = timed_input(
            "  Clone repo & verify setup with make targets? (y/n) [y] "
        ) or "y"
        if do_verify.lower() in ("y", "yes"):
            from src.tools.vm_setup import VMSetup as _VS
            default_repo = _VS.DEFAULT_REPO_URL
            repo_url = timed_input(
                f"  Repo URL [{default_repo}] "
            ) or default_repo
            verify_repo = True

    # Update vm_details
    vm_details["ssh_user"] = ssh_user
    vm_details["ssh_key_path"] = ssh_key

    # Save updated details
    out_path = os.path.join(SCRIPT_DIR, "vm_details.json")
    with open(out_path, "w") as f:
        json.dump(vm_details, f, indent=2)

    # Run setup
    setup = VMSetup(
        host=ip,
        username=ssh_user,
        password=ssh_password if ssh_password else None,
        key_path=ssh_key if ssh_key else None,
        git_username=git_username,
        git_token=git_token,
        git_email=git_email,
        git_fullname=git_fullname,
        repo_url=repo_url,
        verify_repo=verify_repo,
        checkpoint_dir=SCRIPT_DIR,
        os_type=os_type,
    )

    # Detect previous checkpoint and let user choose
    resume = True
    cp = setup._load_checkpoint()
    if cp:
        done = cp.get("steps_completed", [])
        failed = cp.get("steps_failed", [])
        updated = cp.get("updated_at", "unknown")
        print(f"\n  Previous setup checkpoint found ({updated}):")
        print(f"     Completed: {len(done)} step(s)  |  Failed: {len(failed)} step(s)")
        for s in done:
            print(f"       [+] {s}")
        for s in failed:
            print(f"       [!] {s}")
        choice = timed_input("\n  Resume from where it stopped? (y/n) [y] ") or "y"
        if choice.lower() not in ("y", "yes"):
            resume = False
            print("  Starting fresh — all steps will be re-executed.")
    else:
        print("\n  No previous checkpoint found — running full setup.")

    # Run setup — with a callback so the user can re-enter the password
    # if the first one was wrong.
    def _ask_password():
        """Prompt for a new SSH password (called on auth failure)."""
        import getpass
        print("     Please re-enter the SSH password:")
        try:
            return getpass.getpass("     SSH password: ")
        except EOFError:
            return ""

    result = await setup.run_full_setup(
        password_callback=_ask_password if ssh_password else None,
        resume=resume,
    )

    # Print environment summary
    if result.success:
        await setup.print_environment_summary()

    return result.success


async def option_existing_vm():
    """Collect existing VM details from the user and run setup."""
    print("\n--- Option 1: Use Existing VM ---\n")

    _flush_stdin()
    ip = required_input("  VM IP address ")
    os_info = timed_input(f"  OS (e.g. Ubuntu 24.04, OpenSUSE Leap 15.6) [{DEFAULT_VM_IMAGE or 'Ubuntu 24.04'}] ") or DEFAULT_VM_IMAGE or "Ubuntu 24.04"
    vm_name = timed_input("  VM name (optional) ") or f"existing-vm-{ip.replace('.', '-')}"

    vm_details = {
        "vm_name": vm_name,
        "ip_address": ip,
        "os": os_info,
        "status": "running",
        "source": "existing",
    }

    print("\n  VM details:")
    print(f"     IP:   {ip}")
    print(f"     OS:   {os_info}")
    print(f"     Name: {vm_name}")

    # Run the automated setup
    await run_vm_setup(vm_details)

    return vm_details


def _prompt_for_vm_ip(reservation_name: str = "", machine_name: str = "") -> str:
    """Prompt the user to manually enter the VM IP address."""
    print("\n  ==================================================")
    print("  The VM IP address could not be detected automatically.")
    print("  Please check the Nexus portal for the VM IP.")
    if reservation_name:
        print(f"  Reservation: {reservation_name}")
    if machine_name:
        print(f"  Machine:     {machine_name}")
    print("  ==================================================\n")

    _flush_stdin()
    ip = timed_input("  VM IP address ")
    return ip


async def option_nexus_browser():
    """Create a new VM via Nexus browser automation."""
    print("\n--- Option 2: Create VM via Nexus Portal ---\n")

    nexus_url = os.getenv("NEXUS_API_URL",
                          "https://nexus.cec.delllabs.net/infrastructure/infrastructure-management")
    username = os.getenv("NEXUS_USERNAME", "")
    password = os.getenv("NEXUS_PASSWORD", "")

    print(f"  Nexus URL:  {nexus_url}")
    print(f"  Username:   {username}")
    print(f"  Image:      {DEFAULT_VM_IMAGE or '(not set — configure NEXUS_DEFAULT_VM_IMAGE in .env)'}")
    print(f"  Location:   {os.getenv('NEXUS_DEFAULT_LOCATION', 'Bangalore')}")
    print(f"  Group:      {os.getenv('NEXUS_DEFAULT_GROUP', 'Default Group')}")
    print()

    if not username or not password:
        print("  ❌ NEXUS_USERNAME and NEXUS_PASSWORD must be set in .env")
        return None

    from src.tools.nexus_browser import NexusBrowserTool, NexusReservationRequest

    _flush_stdin()
    req = NexusReservationRequest(
        reservation_name=required_input("  Reservation name "),
        group_name=os.getenv("NEXUS_DEFAULT_GROUP", "Default Group"),
        location=os.getenv("NEXUS_DEFAULT_LOCATION", "Bangalore"),
        description="VM provisioned by LaunchPad AI Agent",
        machine_name=required_input("  Machine name "),
        image_name=DEFAULT_VM_IMAGE or "Ubuntu 24.04",
        owner_email=username,
    )

    print()
    print("  🚀 Launching browser automation (Xvfb + Chromium) …")
    print("     This will:")
    print("     1. Open Nexus portal")
    print("     2. Login via Okta SSO")
    print("     2b. Check if reservation name already exists")
    print("     3. Navigate to Catalog → NextGen CEC → selected image")
    print("     4. Create a new reservation by clicking 'Start new reservation' button on the Actions column or 'Create reservation' button")
    print("     5. Fill in reservation details and submit")
    print("     6. Wait for VM provisioning to complete (~10 min)")
    print("        - Type 'skip' + Enter at any time to stop waiting")
    print("        - If the timeout expires, you'll be asked to extend by 5 min")
    print("     7. Auto-detect VM IP address")
    print(f"     Screenshots are saved to {TMP_DIR}")
    print()

    tool = NexusBrowserTool()
    result = await tool.create_reservation(req)

    # Handle duplicate reservation — let user pick a new name and retry
    if not result.success and "already exists" in (result.message or ""):
        print(f"\n  ⚠️  {result.message}")
        new_name = timed_input("  Enter a different reservation name (or press Enter to abort) ")
        if new_name:
            req.reservation_name = new_name
            print(f"\n  Retrying with reservation name: {new_name}")
            result = await tool.create_reservation(req)
        else:
            print("  Aborted.")
            return result

    if result.success:
        print(f"\n  Reservation created!")
        print(f"     Name:     {result.reservation_name}")
        print(f"     Machine:  {result.machine_name}")
        print(f"     Image:    {result.image}")
        print(f"     Location: {result.location}")

        # Determine VM IP — auto-detected or manual fallback
        vm_ip = result.ip_address
        if not vm_ip:
            vm_ip = _prompt_for_vm_ip(result.reservation_name, result.machine_name)

        if vm_ip:
            print(f"\n  VM IP Address: {vm_ip}")
        else:
            print("\n  No VM IP address available yet.")

        # Save details
        vm_details = {
            "reservation_name": result.reservation_name,
            "machine_name": result.machine_name,
            "image": result.image,
            "location": result.location,
            "ip_address": vm_ip,
            "status": "running" if vm_ip else "provisioned",
            "source": "nexus",
        }
        out_path = os.path.join(SCRIPT_DIR, "vm_details.json")
        with open(out_path, "w") as f:
            json.dump(vm_details, f, indent=2)
        print(f"\n  Saved to {out_path}")

        # Offer to run environment setup on the new VM
        if vm_ip:
            print()
            do_setup = timed_input(
                "  Install dev environment on the VM? (y/n) [y] "
            ) or "y"
            if do_setup.lower() in ("y", "yes"):
                await run_vm_setup(vm_details)
    else:
        print("\n  Automation failed!")
        print(f"\n  Reason: {result.message or 'Unknown error'}")
        print("\n  ==================================================")
        print("  Opening Nexus Portal in your default browser")
        print("  Please follow these steps manually:")
        print("    1. Login via Okta SSO")
        print("    2. Navigate to Catalog -> NextGen CEC")
        print(f"    3. Choose image: {req.image_name}")
        print("    4. Click 'Start new reservation' on the Actions column")
        print("    5. Fill in the reservation details manually")
        print("  ==================================================\n")
        
        # Open default browser
        import webbrowser
        webbrowser.open(nexus_url)
        
        # Prompt user to input the created VM details after manual creation
        print("  Once you have manually created the VM, please provide the details below:\n")
        
        ip = timed_input("  VM IP address ")
        if ip:
            vm_details = {
                "reservation_name": req.reservation_name,
                "machine_name": req.machine_name,
                "ip_address": ip,
                "image": req.image_name,
                "location": req.location,
                "status": "running",
                "source": "manual_fallback",
            }
            
            out_path = os.path.join(SCRIPT_DIR, "vm_details.json")
            with open(out_path, "w") as f:
                json.dump(vm_details, f, indent=2)
            print(f"\n  Saved manual fallback details to {out_path}")

            # Offer setup on the manually created VM too
            do_setup = timed_input(
                "  Install dev environment on the VM? (y/n) [y] "
            ) or "y"
            if do_setup.lower() in ("y", "yes"):
                await run_vm_setup(vm_details)

    if result.screenshot_path:
        print(f"\n  Last screenshot: {result.screenshot_path}")
        # List all screenshots from this run
        shots = sorted(glob.glob(os.path.join(TMP_DIR, "nexus_*.png")))[-10:]
        if shots:
            print("     All screenshots:")
            for s in shots:
                print(f"       {s}")

    return result


async def main():
    print_banner()

    _flush_stdin()
    choice = required_input("  Enter choice (1 or 2) ")

    if choice == "1":
        await option_existing_vm()
    elif choice == "2":
        await option_nexus_browser()
    else:
        print(f"  Invalid choice: {choice}")
        sys.exit(1)

    # Let the user know where screenshots are; they can clean up manually.
    if os.path.isdir(TMP_DIR) and os.listdir(TMP_DIR):
        print(f"\n  Screenshots saved in: {TMP_DIR}")
        print(f"  To clean up:  rm -rf {TMP_DIR}")


if __name__ == "__main__":
    asyncio.run(main())
