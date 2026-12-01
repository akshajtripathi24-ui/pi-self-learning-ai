"""Sets up email, so the Pi emails sign-in codes instead of writing them in its log (test mode).

    cd ~/selflearning && python3 setup-email.py

It uses a Gmail account for the Pi, with an "app password" (see docs/08-accounts.md). It sends a test email first, and
only saves the settings if that works. Then it restarts the AI, so the new settings are used (and so the running AI can't
save its old settings over the new ones).
"""
import getpass
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from accounts import AuthError, Sender  # noqa: E402

SETTINGS_FILE = os.path.join(HERE, "config.json")
EMAIL = re.compile(r"[^@\s]{1,64}@[^@\s]+\.[a-z]{2,24}")


def ask_email(question, default=None):
    while True:
        answer = input(question + (" [%s]" % default if default else "") + ": ").strip().lower() or (default or "")
        if EMAIL.fullmatch(answer):
            return answer
        print("  That doesn't look like an email address. Try again.")


def service_running():
    try:
        return subprocess.run(["systemctl", "is-active", "--quiet", "selflearning"]).returncode == 0
    except OSError:
        return False


def main():
    print(__doc__.split("\n\n")[0].strip())
    print("You need: a Gmail account for the Pi with 2-Step Verification on, and an app password from")
    print("myaccount.google.com/apppasswords (16 letters). Ask a parent to help. Press Ctrl + C to stop at any time.\n")

    pi_email = ask_email("The Pi's Gmail address")
    app_password = getpass.getpass("Its app password (16 letters, hidden as you type): ").replace(" ", "").strip()
    if len(app_password) != 16 or not app_password.isalpha():
        print("  Note: Google's app passwords are 16 letters (shown in 4 groups of 4). This one is %d characters,"
              " so check it if the test fails." % len(app_password))
    test_to = ask_email("Send a test email to (your own email)")

    cfg = {"smtp_host": "smtp.gmail.com", "smtp_port": 587, "smtp_user": pi_email, "smtp_password": app_password,
           "smtp_from": "Pi AI <%s>" % pi_email}
    print("\nSending a test email to %s..." % test_to)
    try:
        Sender(cfg).email(test_to, "123456", "test the Pi's email (this isn't a real code)")
    except AuthError:
        print("\nThe test email didn't send, so nothing was saved. The line above says why. The usual reasons:")
        print("  - 'Username and Password not accepted': the app password or the Gmail address is wrong. Copy the")
        print("    app password again (it's not the Gmail password), or make a new one.")
        print("  - 'Application-specific password required': use an app password, not the normal Gmail password.")
        print("  - a timeout or 'Network is unreachable': is the Pi online?")
        return 1
    print("Sent! Check %s (and its spam folder) for \"Your Pi AI code: 123456\"." % test_to)

    try:
        with open(SETTINGS_FILE) as f:
            settings = json.load(f)
    except FileNotFoundError:
        settings = {}
    except ValueError:
        print("\nconfig.json has a mistake in it, so I didn't change it. Send a picture of it: nano config.json")
        return 1
    settings.update(cfg)

    running = service_running()
    if running:
        print("\nPausing the AI while the settings are saved (it may ask for your Pi password)...")
        subprocess.run(["sudo", "systemctl", "stop", "selflearning"], check=True)
    tmp = SETTINGS_FILE + ".tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(settings, f, indent=1)
    os.chmod(tmp, 0o600)                                     # only you can read it: it holds the app password
    os.replace(tmp, SETTINGS_FILE)
    if running:
        subprocess.run(["sudo", "systemctl", "start", "selflearning"], check=True)
        print("Saved, and the AI is running again.")
    else:
        print("Saved. Start the AI to use it.")
    print("\nDone! Sign-in codes now go by email. Never show the app password in a video or a screenshot.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. Nothing was changed.")
        sys.exit(1)
