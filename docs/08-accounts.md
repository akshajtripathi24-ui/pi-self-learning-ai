# 8. Accounts and Settings

Everyone who uses your Pi's Chat tab can have their **own account**: their own chats, their own profile picture, and their own settings, kept private from everyone else (even from whoever owns the Pi).

The **Chat** and **⚙️ Settings** tabs need you to sign in. The Math AI, Chatbot and Collapse tabs don't, because they're experiments everyone can watch.

## First: install the lock library
Accounts lock (encrypt) your data with a library called **cryptography**. On the Pi, run this once, then restart:

```bash
sudo apt install -y python3-cryptography
```

```bash
sudo systemctl restart selflearning
```

Without it, everything else still works, but signing in shows a message telling you to install it.

## 👻 Guest mode: no account, nothing saved
On the sign-in screen, press **👻 Use as a guest** to chat without an account.
- Your chats are **never written to the Pi's storage**. They only live in its memory.
- **When you close the website, they're deleted straight away:** the page tells the Pi as it closes.
- If that message doesn't get through (like if your Wi-Fi drops), they're deleted after **30 minutes** without you using it.
- The guest's sign-in cookie has no expiry date, so the browser forgets it as soon as it closes.
- Even refreshing the page starts a fresh guest pass.
- Guests can't use Settings (there's nothing to save), and they don't get memory from other chats, except other chats in the same visit.

## Signing in: 2 layers
1. **Your email.** Type your email, and the Pi sends you a **6-digit code**. Typing the code proves the email is yours.
   - **The website never asks for your email's password.** That's on purpose: a website that asks for your email password is almost always a scam ("phishing"). Real websites send you a code instead.
2. **Your account.** You see every account on that email (one email can have several, like one for school and one for fun). Pick one and type its password, or make a new account.
3. **Two-step verification** (optional, turn it on in Settings). After your password, you also type a code.

**Log out** (top right, or in Settings), and next time you go through all of it again.

### Test mode (before email is set up)
Until the Pi has an email account to send from, it's in **test mode**: instead of emailing the code, it writes it in the Pi's log. To see it, run this on the Pi:

```bash
journalctl -u selflearning -n 5
```

That's fine for testing, because only someone with the Pi can read its log.

### Setting up email (ask a parent to help)
The Pi needs a Gmail account to send codes *from*, with an **app password**: a special 16-letter password just for the Pi, which can't be used to sign in to the account itself.

1. **A Gmail account for the Pi.** Best is a new one just for the Pi (like `yourname.pi.ai@gmail.com`), so your main email stays separate. It must be a personal account: school accounts don't allow app passwords.
2. **Turn on 2-Step Verification** for it, at **myaccount.google.com/security**. App passwords only exist with it on.
3. **Make an app password** at **myaccount.google.com/apppasswords**. Name it "Pi AI", and copy the 16 letters it shows. (It's shown only once. If you lose it, delete it and make a new one.)
4. **On the Pi**, run the helper:

   ```bash
   cd ~/selflearning && python3 setup-email.py
   ```

   It asks for the Pi's Gmail address, the app password (hidden as you type, and the spaces don't matter) and your own email. It sends you a **test email** first, and only saves the settings if that works. Then it restarts the AI to use them. It may ask for your Pi password.

**Or by hand:** add these lines to `~/selflearning/config.json`, inside the `{ }`, with a comma after the line before. Then restart with `sudo systemctl restart selflearning`, and do it straight away: the AI saves its own settings from time to time, and could write over yours if it's still running with the old ones.

```json
"smtp_host": "smtp.gmail.com",
"smtp_port": 587,
"smtp_user": "the.pi.email@gmail.com",
"smtp_password": "abcdefghijklmnop",
"smtp_from": "Pi AI <the.pi.email@gmail.com>"
```

`config.json` never goes to GitHub, and the Pi makes it readable only by you. **Never put the app password in a video or screenshot.**

## Two-step verification
In **⚙️ Settings → Two-step verification**, pick one:

| Option | How it works | What you need |
|---|---|---|
| 📱 **Authenticator app** (safest) | An app on your phone shows a new 6-digit code every 30 seconds | An app like Google Authenticator or Microsoft Authenticator (ask a parent first). You type the key the page shows into the app. |
| ✉️ **Email code** | A second code is emailed to you | Email set up on the Pi (or test mode) |
| 🔔 **Phone (ntfy)** | The code pops up on your phone | The free **ntfy** app (the same one the ISS tracker uses). Subscribe to the secret topic the page shows. |

Real text messages (SMS) would need a paid service, so the phone option uses ntfy instead.

## ⚙️ Settings
- **👤 Profile:** your name (the AI uses it) and a profile picture. You can:
  - **📷 Upload one** (the page shrinks it to 128 × 128 first),
  - **😀 Pick an emoji** and two colors, or
  - **✨ Describe one and let the AI make it**, like "a robot astronaut". A small language model can't draw pictures, but it *can* choose: it picks the emoji and colors that match your description.
- **🤖 What I use the AI for:** pick what you use it for (school homework, robotics, coding, space…) and tell it more in your own words, like "I'm building a Mars rover with an Arduino". **The AI reads this before every answer**, so it can give you examples that fit you.
- **✉️ Email:** change it (the new email gets a code first, to prove it's yours).
- **🔑 Password:** change it (you need the current one).
- **🛡️ Two-step verification:** turn it on or off.
- **🚪 Log out, or delete your account** (and all its chats, for good).

## How your data is kept private
| What | How it's kept | Can the Pi's owner read it from the files? |
|---|---|---|
| Your password | Never saved. Only a "fingerprint" made with **scrypt**, which is slow on purpose, so guessing passwords takes forever | No |
| Your email | Saved as a fingerprint too (with a secret only the Pi has) | No (only check a guess) |
| Your username | Locked with a key made from your email | Only if they already know your email |
| Your profile, settings and chats | Locked with **AES-GCM** encryption, using a key that's locked with your password | No |

The key that unlocks your chats only exists in the Pi's memory while you're signed in. That's why you need to sign in again after the Pi restarts (like after an update).

### Honest limits
- **If you forget your password, your chats can't be unlocked**, not even by the Pi's owner. That's the price of real encryption. You can make a new account on the same email.
- **Whoever controls the Pi could change this code** to copy passwords as they're typed. Encryption protects the saved files (like if someone copies the SD card), not against the person who runs the Pi.
- **The website uses plain `http`** on your home Wi-Fi, so someone on the same Wi-Fi could, with special tools, see what's sent. It's fine at home. If you ever open it from outside your home, use Tailscale (which encrypts everything).
- It's a learning project: great for understanding how real logins work, but don't use the same password you use anywhere else.

## Safety built in
- A code works for **10 minutes** and **5 tries**.
- At most **1 code every 30 seconds** and **6 an hour** for each email, and **20 every 10 minutes** for the whole Pi, so nobody can use your Pi to spam email addresses.
- **5 wrong passwords** lock the account for **5 minutes**.
- The sign-in cookie can't be read by the page's code (**HttpOnly**) and is never sent to other websites (**SameSite=Strict**).
- Each person only ever sees their own chats, even if they know another chat's ID.

**Tested:** a 28-step test through the real server (signing up, logging out and in, two accounts on one email, the second account trying to read and delete the first one's chat, wrong codes, weak passwords, the code spam limit, two-step verification by email and by authenticator app, changing the password and email, 5 wrong passwords, a restart, deleting the account, and checking the saved files for any readable personal info): **28 of 28 passed**. Plus a click-through of every screen in a browser, at computer and phone sizes.
