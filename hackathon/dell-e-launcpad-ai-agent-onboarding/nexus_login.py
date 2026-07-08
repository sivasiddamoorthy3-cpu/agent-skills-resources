#!/usr/bin/env python3
"""
Nexus token setup — extract your Okta Bearer token from the browser.

Usage:
    python nexus_login.py
    python nexus_login.py --verify          # verify an existing token
    python nexus_login.py --set <TOKEN>     # set token directly

The Nexus portal uses Dell Okta SSO (federated identity). Since this
server has no GUI, you must extract the Bearer token from your own
browser where you are already logged into Nexus.
"""

import asyncio
import os
import sys

from dotenv import load_dotenv
load_dotenv()


INSTRUCTIONS = """
╔══════════════════════════════════════════════════════════════╗
║              How to get your Nexus Bearer Token              ║
╠══════════════════════════════════════════════════════════════╣
║                                                              ║
║  Nexus is a Backstage app using Okta SSO. The token you      ║
║  need is the Backstage session Bearer token.                 ║
║                                                              ║
║  1. Open your browser and go to:                             ║
║     https://nexus.cec.delllabs.net/infrastructure/           ║
║             infrastructure-management                        ║
║                                                              ║
║  2. Log in via Dell Okta SSO (if not already)                ║
║                                                              ║
║  3. Open DevTools (F12) → Network tab                        ║
║                                                              ║
║  4. Filter by "cloudify" in the filter box                   ║
║                                                              ║
║  5. Refresh the page or click around in the UI               ║
║                                                              ║
║  6. Look for requests to /api/cloudify/ endpoints            ║
║     (e.g. /api/cloudify/deployments, /api/cloudify/health)   ║
║                                                              ║
║  7. Click on a request → Headers tab                         ║
║                                                              ║
║  8. Find the "Authorization" header. Copy the value          ║
║     AFTER "Bearer " (just the token, not the word Bearer)    ║
║                                                              ║
║  9. Paste the token below, or set it in your .env file:      ║
║     NEXUS_BEARER_TOKEN=eyJhbG...                             ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
"""


def update_env_token(token: str) -> None:
    """Write the token into the .env file."""
    env_path = os.path.join(os.path.dirname(__file__), ".env")
    lines = open(env_path).readlines()
    updated = False
    for i, line in enumerate(lines):
        if line.startswith("NEXUS_BEARER_TOKEN="):
            lines[i] = f"NEXUS_BEARER_TOKEN={token}\n"
            updated = True
            break
    if not updated:
        lines.append(f"NEXUS_BEARER_TOKEN={token}\n")
    with open(env_path, "w") as f:
        f.writelines(lines)
    print(f"✅ Token saved to .env ({len(token)} chars)")


async def verify_token(token: str) -> bool:
    """Test the token against the Backstage Cloudify API."""
    import httpx

    base = os.getenv(
        "NEXUS_BACKOFFICE_URL",
        "https://nexus.cec.delllabs.net/api/cloudify",
    )
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }
    print(f"🔍 Testing token against {base} …")
    async with httpx.AsyncClient(verify=False, timeout=15) as c:
        for endpoint in ["/health", "/tenants", "/deployments"]:
            try:
                r = await c.get(f"{base}{endpoint}", headers=headers)
                ct = r.headers.get("content-type", "")
                if r.status_code == 200 and "json" in ct:
                    print(f"   ✅ {endpoint} → 200 JSON")
                    return True
                elif r.status_code == 401:
                    print(f"   ❌ {endpoint} → 401 Unauthorized")
                elif r.status_code == 403:
                    print(f"   ❌ {endpoint} → 403 Forbidden")
                else:
                    print(f"   ⚠️  {endpoint} → {r.status_code} (ct={ct[:30]})")
            except Exception as e:
                print(f"   ❌ {endpoint} → {e}")
    return False


async def main():
    args = sys.argv[1:]

    # --set <TOKEN>
    if "--set" in args:
        idx = args.index("--set")
        if idx + 1 >= len(args):
            print("Usage: python nexus_login.py --set <TOKEN>")
            sys.exit(1)
        token = args[idx + 1].strip()
        ok = await verify_token(token)
        if ok:
            update_env_token(token)
        else:
            print("⚠️  Token verification failed, saving anyway.")
            print("   The Cloudify API may require a different auth method.")
            update_env_token(token)
        return

    # --verify
    if "--verify" in args:
        token = os.getenv("NEXUS_BEARER_TOKEN", "")
        if not token:
            print("❌ No NEXUS_BEARER_TOKEN set in .env")
            sys.exit(1)
        ok = await verify_token(token)
        sys.exit(0 if ok else 1)

    # Default: show instructions and prompt for token
    existing = os.getenv("NEXUS_BEARER_TOKEN", "")
    if existing:
        print(f"ℹ️  Existing token found ({len(existing)} chars)")
        ok = await verify_token(existing)
        if ok:
            print("\n✅ Existing token is still valid!")
            return
        print("\n⚠️  Existing token may be expired. Please get a new one.\n")

    print(INSTRUCTIONS)
    token = input("Paste your Bearer token here (or press Enter to skip): ").strip()
    if not token:
        print("\nNo token provided. Set it manually in .env:")
        print("  NEXUS_BEARER_TOKEN=eyJhbG...")
        return

    ok = await verify_token(token)
    update_env_token(token)

    if ok:
        print("\n🎉 Token is valid! You can now run:")
        print("   python test_nexus_integration.py")
    else:
        print("\n⚠️  Token saved but verification inconclusive.")
        print("   Try running: python test_nexus_integration.py")


if __name__ == "__main__":
    asyncio.run(main())
