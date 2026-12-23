# Administrator two-factor authentication

The existing [app].PASSWORD and a six-digit Google Authenticator code are both
required. The login uses the six-slot Shadcn OTP widget when installed,
with the native masked text field as a fallback if the package is absent.
The app deliberately refuses entry until a valid TOTP secret exists.

## First-time setup (on a trusted local machine)

From the repository directory, using the application's Python environment:

```sh
source stafftrain/bin/activate
uv pip install -r requirements.txt
python setup_totp.py
```

The setup script inserts a randomly generated TOTP_SECRET in
.streamlit/secrets.toml without replacing the existing password or API keys.
In Google Authenticator, tap + and scan the terminal QR code (or use the
displayed manual setup key with the time-based option). Keep both the QR
code and key private; clear the terminal, and never share the key or commit
the secrets file. Restart Streamlit after enrolment.

To display an existing key again on a trusted terminal, explicitly run
`python setup_totp.py --show-existing`. If a device is lost or the key is
exposed, remove the existing TOTP_SECRET setting from the secrets file,
run setup again to generate a fresh key and restart the app to revoke sessions.

## Behaviour

- Codes change every 30 seconds. A one-step tolerance allows small clock drift.
- Accepted time steps cannot be reused. Five failures cause a one-minute
  shared-account lockout, enforced across browser sessions and app restarts.
- Sessions expire after eight hours, enforced on the next app interaction.
  Sign out clears session state.
- A missing or invalid configuration or unavailable state database denies entry.

## Hosting

Deploy behind HTTPS and restrict direct access to Streamlit. Keep secrets out
of the image and repository. Preserve the writable SQLite authentication
state at .streamlit/auth-state.sqlite3 across container replacements (e.g.
mount the .streamlit directory with restricted permissions). Run one app
instance using this database; a multi-instance deployment would require
shared transactional authentication state. Keep server time synchronized.

This is still a single shared administrator account, not individual identity
or per-user access control. The account-wide lockout can also temporarily
block a legitimate administrator. Use this together with network-level
access restrictions for staff records; it is not a complete security review.
