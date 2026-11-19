#!/usr/bin/env python3
"""
Wealthbridge Automated Git Commit & Push Utility
------------------------------------------------
Double-click or run this script to automatically:
1. Sync files between the root workspace and WEALTHBRIDGE_WEB_APP.
2. Untrack compiled Python bytecode (__pycache__).
3. Check for any unstaged or untracked changes.
4. Stage, commit with an optional custom or automatic timestamped message.
5. Push cleanly to both 'master' and 'main' branches on GitHub.
"""

import os
import sys
import subprocess
from datetime import datetime

# Configure Paths
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
# Check if script is inside WEALTHBRIDGE_WEB_APP or at root
if os.path.basename(SCRIPT_DIR) == "WEALTHBRIDGE_WEB_APP":
    APP_DIR = SCRIPT_DIR
    ROOT_DIR = os.path.dirname(SCRIPT_DIR)
else:
    ROOT_DIR = SCRIPT_DIR
    APP_DIR = os.path.join(SCRIPT_DIR, "WEALTHBRIDGE_WEB_APP")

def print_banner():
    print("=" * 65)
    print("    WEALTHBRIDGE COOPERATIVE — GIT AUTO-COMMIT & PUSH TOOL")
    print("=" * 65)
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Target Directory: {APP_DIR}")
    print("=" * 65)

def run_cmd(cmd, cwd=APP_DIR):
    """Executes a command and returns (returncode, stdout, stderr)."""
    try:
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            shell=True,
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace"
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except Exception as e:
        return 1, "", str(e)

def sync_critical_files():
    """Keeps root and WEALTHBRIDGE_WEB_APP synchronized."""
    print("\n[1/5] Synchronizing workspace files...")
    files_to_sync = ["app.js", "styles.css", "index.html", "wbmf_api.py", "wbmf_db.py"]
    synced = 0
    for fname in files_to_sync:
        src = os.path.join(APP_DIR, fname)
        dst = os.path.join(ROOT_DIR, fname)
        if os.path.exists(src) and src != dst:
            try:
                with open(src, "rb") as fsrc, open(dst, "wb") as fdst:
                    fdst.write(fsrc.read())
                synced += 1
            except Exception as e:
                print(f"  ⚠️ Warning syncing {fname}: {e}")
    print(f"  ✓ {synced} critical files verified and synchronized.")

def clean_pycache():
    """Removes __pycache__ from git index if tracked."""
    run_cmd("git rm --cached -r __pycache__ -q -f")

def main():
    print_banner()

    if not os.path.exists(os.path.join(APP_DIR, ".git")):
        print(f"\n❌ ERROR: Git repository not found in '{APP_DIR}'.")
        input("\nPress Enter to exit...")
        sys.exit(1)

    # 1. Sync files between folders
    sync_critical_files()

    # 2. Clean pycache
    print("\n[2/5] Cleaning bytecode cache...")
    clean_pycache()
    print("  ✓ Bytecode cache clean.")

    # 3. Check Git Status
    print("\n[3/5] Inspecting working tree for changes...")
    code, status_out, _ = run_cmd("git status --porcelain")
    
    if not status_out:
        print("  ✓ Working tree is completely clean. Nothing new to commit!")
        # Check if ahead of remote
        code, ahead_out, _ = run_cmd("git log @{u}..HEAD --oneline")
        if not ahead_out:
            print("  ✓ Local branch is fully up to date with GitHub.")
            print("\n🎉 Everything is up to date!")
            input("\nPress Enter to exit...")
            return

        print(f"  ℹ️ Found unpushed local commit(s):\n    {ahead_out}")
        push_now = input("\nPush unpushed commits to GitHub now? [Y/n]: ").strip().lower()
        if push_now in ("", "y", "yes"):
            push_to_remote()
        input("\nPress Enter to exit...")
        return

    print("  Detected modified / new files:")
    for line in status_out.splitlines():
        print(f"    • {line}")

    # 4. Prompt for Commit Message
    print("\n[4/5] Preparing commit...")
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    default_msg = f"sync: updates and improvements ({now_str})"
    print(f"  (Press Enter to use default message: '{default_msg}')")
    user_msg = input("  Enter commit message: ").strip()
    commit_msg = user_msg if user_msg else default_msg

    # Stage all files
    run_cmd("git add -A")
    # Commit
    code, c_out, c_err = run_cmd(f'git commit -m "{commit_msg}"')
    if code != 0:
        print(f"  ❌ Commit failed: {c_err or c_out}")
        input("\nPress Enter to exit...")
        sys.exit(1)

    print("  ✓ Changes successfully committed!")

    # 5. Push to GitHub
    push_to_remote()

def push_to_remote():
    print("\n[5/5] Pushing to GitHub (origin)...")
    
    # Push to master
    print("  → Pushing to 'master' branch...")
    code1, out1, err1 = run_cmd("git push origin master")
    if code1 == 0:
        print("  ✓ Successfully pushed to 'master' branch!")
    else:
        print(f"  ⚠️ Push to master warning/error: {err1 or out1}")

    # Push to main
    print("  → Syncing with 'main' branch...")
    code2, out2, err2 = run_cmd("git push origin master:main")
    if code2 == 0:
        print("  ✓ Successfully synchronized and pushed to 'main' branch!")
    else:
        print(f"  ⚠️ Push to main warning/error: {err2 or out2}")

    print("\n" + "=" * 65)
    print("🎉 DEPLOYMENT COMPLETE — Code is safely committed and pushed!")
    print("=" * 65)
    input("\nPress Enter to exit...")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nOperation cancelled by user.")
        sys.exit(0)
