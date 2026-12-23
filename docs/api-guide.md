# API guide

Read this first, whichever part you own. The API is already there: 72 operations
with paths, validation, permissions and status codes. What is missing is the logic
behind them, and that is what the backend and DevOps developers write.

```
browser -> app/api/routes/*.py  -> app/services/*.py -> PostgreSQL, GitHub, Redis
           finished                 yours: every method answers 501 for now
```

| Path | Contents | Who edits it |
|---|---|---|
| `app/api/schemas/` | Request and response models: the contract | Anyone, after telling the frontend |
| `app/api/routes/` | Paths, permissions, status codes, cookies | Rarely needed |
| `app/api/deps.py` | Current user, admin check, CSRF check | DevOps |
| `app/api/errors.py` | `ApiError` and ready-made errors | Anyone |
| `app/services/` | Business logic, one class per module | Backend and DevOps |
| `devserver/` | The same classes in memory, as a worked example | Whoever changes the contract |

## See it working

```bash
python -m devserver
```

Opens the whole platform on `http://127.0.0.1:8100` with made-up data: no Docker,
PostgreSQL, Redis, GitHub or SMTP. Interactive API documentation is at `/docs`.
Sign-in shortcuts are in `devserver/README.md`.

## Fill in a method

1. Open your class in `app/services/`. The docstring says what the interface
   expects and which errors to raise.
2. Compare with the class of the same module in `devserver/`.
3. Replace `raise not_implemented(...)`. `self.session` is the database session of
   the request; commit it yourself.
4. Run your module for real next to made-up versions of the others:

```bash
python -m devserver --real backlog
```

ORM rows can be returned as they are: response models read attributes.

## Rules of the contract

**Errors.** Raise `ApiError(status, code, detail)`. The browser translates `code`;
`detail` is for developers and is never shown.

```json
{"detail": "Task not found", "code": "not_found"}
```

`field` names the input to highlight, with dots for nesting (`task.title`).
Validation errors keep FastAPI's own shape, a list in `detail`.

| Status | Code | Meaning for the user |
|---|---|---|
| 401 | `not_signed_in` | Sent to the login page |
| 403 | `forbidden`, `csrf_failed` | Not allowed |
| 404 | `not_found`, `link_invalid` | Nothing here |
| 409 | `conflict` | Changed in GitHub; `current` holds the fresh `TaskDetail` |
| 422 | `cyrillic_not_allowed` | Hint under `field` |
| 429 | `rate_limited` | Wait `retry_after` seconds |
| 501 | `not_implemented` | The method is still a stub |
| 502 | `github_error` | GitHub refused; `github_message` says why |

A new code needs a translation in `frontend/locales/en.json` and `pt.json` under
`errors`. Without one the user sees a general message.

**Filters use ids and keys, never names.** Names from GitHub may contain Cyrillic,
and the guard rejects Cyrillic in a query string. For labels, milestones and
statuses the key is `name_key(name)` from `app/api/schemas/common.py`.

**PATCH changes only what was sent.** Use `data.model_fields_set`: a missing key
means "leave it", `null` means "clear it". The interface sends changed fields only,
so a task with an imported Cyrillic title can still get a new status.

**A change names what the user saw.** A task sends `expected_updated_at`. A project
field sends `expected_value`, because in GitHub it does not touch `updated_at` of the
issue; the key is required, and `null` means "it was empty". When GitHub holds something
else, answer 409 `conflict`. The user then applies the change on top, which repeats the
request with the value from `current`, or drops it. A field that already holds the new
value is no conflict. A decision on a proposal sends `expected_status`; when another
administrator was faster, answer 409 `already_decided` with the fresh proposal in
`current` and create no task.

**Lists** come as `{items, total, page, page_size}`, 50 rows by default, 100 at most.

**Markdown** travels raw. The browser renders and sanitises it, so do not send HTML.

**Dates** are ISO 8601 with a time zone. Return `updated_at` with the precision you
store: the browser sends it back as `expected_updated_at`. A period in a filter is two
moments, `created_from` (inclusive) and `created_before` (exclusive): only the browser
knows when the day of the user begins.

**Every change** needs the header `X-Orbit-Request: 1`, or it is refused as a
possible forgery. In `/docs` changes fail for that reason; use curl or the interface.

```bash
curl -X POST http://127.0.0.1:8100/api/auth/logout -H "X-Orbit-Request: 1"
```

## Changing the contract

Edit the schema, the route, the stub and the class in `devserver/` in one pull
request and mention the frontend developer. `tests/test_api_access.py` fails when a
method is missing in `devserver/` or a new route has the wrong permissions.
