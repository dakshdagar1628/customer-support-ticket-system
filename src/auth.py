"""Day 4 - Very simple login for the dashboard.

Two roles:
  editor : can correct category, priority, status
  viewer : can only look

Passwords are stored as salted hashes, never as plain text.
DEMO ONLY. A real system needs proper authentication (SSO, database, etc).
"""
import hashlib
import hmac

# username -> (salt, password hash, role)
USERS = {
    "support_exec": ("24a96c18e34150a0",
                     "732a00ea3c33fc75da3febd656d969b96b4f767cd55723c5526d3ec1cef74b0f",
                     "editor"),
    "viewer": ("5d794652a3ec15d4",
               "bc83843f147e2fe1fcd7515282728bf161e8919913c889dcdd997cdb92673c87",
               "viewer"),
}


def _hash(password, salt_hex):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 100_000).hex()


def authenticate(username, password):
    """Return the role ('editor' or 'viewer') if login is correct, else None."""
    user = USERS.get((username or "").strip())
    if user is None:
        return None
    salt, expected, role = user
    # compare_digest: safe comparison, avoids timing tricks
    if hmac.compare_digest(_hash(password or "", salt), expected):
        return role
    return None
