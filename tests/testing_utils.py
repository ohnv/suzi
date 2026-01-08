import os
import subprocess
import sys
import threading
import tty
import termios
import shutil

import pyperclip

from ailine.common.database import DatabaseManager
from ailine.common.echo import Echo
from ailine.common.services import Services


def copy_harlequin_to_clipboard() -> None:
    echo = Services.get(Echo)
    dbm = Services.get(DatabaseManager)
    path = dbm.sqlite_file
    cmd = ["harlequin", "-a", "sqlite", path, "--theme", "gruvbox"]
    pyperclip.copy(" ".join(cmd))
    echo.info("harlequin copied to clipboard")


def ask_launch_harlequin() -> None:
    """
    Intended for 'guided' testing. Asks the user if they wish to launch a harlequin 
    instance to inspect the test database before finish.

    Only gets called if the environment variables INTERACTIVE_TEST_MODE=1 is present. 
    E.g. `NO_INTERACTIVE=1 pytest`
    
    """
    # If the given env is not present, don't ask.
    if not any(os.getenv(var) for var in ['INTERACTIVE_TEST_MODE']):
        return
    
    # Don't prompt if stdin isn't a TTY (Helps with vscode) (even when flag IS present)
    if not sys.stdin.isatty():
        return

    # Check to see if harlequin is available. If not, show install instructions.
    if not shutil.which("harlequin"):
        print("harlequin is not installed. Visit https://harlequin.sh")
        return

    # Prompt user to launch harlequin
    print("\nPress 'h' to launch Harlequin, any other key to exit: ", end="", flush=True)
    
    # Read a single character
    fd = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        key = sys.stdin.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
    
    print()  # New line after key press
    
    if key.lower() != 'h':
        print("Exiting without launching Harlequin.")
        return
    
    # Launch harlequin with the currently provided database connection details.
    dbm = Services.get(DatabaseManager)
    path = dbm.sqlite_file
    cmd = ["harlequin", "-a", "sqlite", path, "--theme", "gruvbox"]
    subprocess.run(cmd)
    threading.Event().wait()
