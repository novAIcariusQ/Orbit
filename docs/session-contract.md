# Session and audit contract

Draft for review by the backend developer. The specification names exactly two
seams between the zones, and both are described here: the session contract (the
current user plus their OAuth token) and the `write_audit_log(...)` helper. The
frontend relies on the error shapes in section 5.

## 1. Where sessions live

Decision: server-side sessions in Redis. No new table is introduced, because the
specification's entity list has none, and a signed cookie alone cannot be
revoked.

| Key | Contents | TTL |
|---|---|---|
| `orbit:session:<session_id>` | JSON: `user_id`, `role`, `locale`, `created_at` | 14 days (member), 12 hours (admin) |
| `orbit:user:<user_id>:sessions` | set of that user's session ids | 14 days, refreshed on sign-in |

The cookie carries only the session id: 32 random bytes, base64url encoded. Flags:
`HttpOnly`, `Secure`, `SameSite=Lax`. Name comes from `SESSION_COOKIE_NAME`.

Revocation: disabling an account deletes `orbit:user:<user_id>:sessions` and every
session key in it. The same routine serves "sign out everywhere".

## 2. The current user

Implemented in `app/services/auth.py`; `AuthService.resolve_session` builds it.

```python
@dataclass(frozen=True)
class CurrentUser:
    id: uuid.UUID
    role: str                  # "member" | "admin"
    locale: str                # "en" | "pt"
    is_active: bool
    github_login: str | None
    email: str | None
    person_id: uuid.UUID | None
    github_token: str | None   # decrypted user-to-server token; None after e-mail sign-in
```

Dependencies the modules use, from `app/api/deps.py`:

| Dependency | Behaviour |
|---|---|
| `get_current_user` | returns `CurrentUser`; raises 401 when there is no valid session |
| `get_current_user_optional` | returns `CurrentUser | None`; for guest pages and the proposal form |
| `require_admin` | returns `CurrentUser`; raises 403 for a member |

`github_token` is decrypted on read from `users.github_token_encrypted`. The
encryption scheme is decided in stage 3 and does not change this contract: the
session always exposes plain text or `None`.

## 3. Writing to GitHub on behalf of a user

* `github_token` is present: the REST or GraphQL call goes out with that token, so
  GitHub records the user as the author of the change.
* `github_token` is absent (e-mail sign-in): the call goes out as the GitHub App and
  the platform appends `via platform by <name>` to the issue body or the comment.

## 4. Audit helper

Implemented in `app/db/audit.py`:

```python
await write_audit_log(
    session,
    entity="task",
    entity_id=task.id,
    entity_label=task.title,
    action="update",
    actor_id=user.id,
    before={"title": old_title},
    after={"title": new_title},
)
```

Rules:

* the helper takes the caller's session and flushes, never commits - a rolled-back
  change leaves no audit entry;
* `actor_id=None` when a guest acted (a proposal) or the platform itself acted;
* `entity` is a singular lowercase name (`task`, `person`, `proposal`, `share_link`);
* `entity_label` is what people call the object at that moment (after a rename, the new
  name): the title of a task, the name of a person or an account, the full name of a
  repository. A graph edge is `<from> - <to>`; a comment and a guest link carry the title
  of their task. The helper cuts it to the length of the column;
* `before` and `after` hold names, not ids: `{"parent": "Engineering"}`. An id says
  nothing once the object is gone;
* `action` comes from a fixed set: `create`, `update`, `delete`, `approve`,
  `decline`, `hold`, `revoke`, `login`, `disable`.

## 5. Error shapes the frontend relies on

Cyrillic rejected:

```json
{
  "detail": "Cyrillic characters are not allowed",
  "code": "cyrillic_not_allowed",
  "field": "title"
}
```

`field` is a path into the submitted payload (`fields.1.name` for a list element),
which is what the frontend needs to highlight the offending input and show the
hint under it.

Other errors carry a `code` as well; the list is in `docs/api-guide.md`. Validation
errors keep FastAPI's default shape.

Exemptions: paths listed in `CYRILLIC_EXEMPT_PREFIXES`, by default
`/api/webhooks`. GitHub sends Cyrillic in issue titles and comments, so those
payloads must pass untouched. Exempt paths are never read by the guard, which
keeps the raw bytes available for the HMAC signature check.

## 6. Tables owned by DevOps

| Table | Purpose |
|---|---|
| `users` | The allowlist and the accounts: `login`, `github_login`, `email`, `role`, `password_hash`, `totp_secret`, `is_active`, `locale`, `last_login_at`, failed-login throttling, encrypted OAuth token |
| `share_links` | Guest links: `token_hash` (SHA-256 only, never the token), `task_id`, `created_by`, `show_comments`, `expires_at`, `revoked_at`, `views` |
| `audit_logs` | The change journal: `actor_id`, `entity`, `entity_id`, `entity_label`, `action`, `before`, `after`, `created_at` |

Two foreign keys are intentionally missing until the other side lands:

* `users.person_id` -> `persons.id` (People module);
* `share_links.task_id` -> `tasks.id` (Backlog module).

Both columns already store the right identifier, so the migration that adds the
constraint later changes nothing in the application code.
