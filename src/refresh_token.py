"""Refresh the 60-day Instagram token and store the new one as the IG_ACCESS_TOKEN secret.

Needs the GH_PAT secret (a GitHub token allowed to write repo secrets).
"""
import os
import subprocess
import sys

from instagram import Instagram


def main():
    ig = Instagram()
    if ig.system_user:
        print(f"System-user token (never expires). Token OK for @{ig.me().get('username')}.")
        return 0
    new, expires = ig.refresh_token()
    print(f"Token refreshed, valid for {int(expires or 0) // 86400} more days.")
    if not os.environ.get("GH_TOKEN"):
        print("GH_PAT secret missing: can't save the new token. Add it, or refresh manually.")
        return 1
    subprocess.run(["gh", "secret", "set", "IG_ACCESS_TOKEN", "--repo", os.environ["GITHUB_REPOSITORY"]],
                   input=new, text=True, check=True)
    print("Saved new IG_ACCESS_TOKEN secret.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
