# Dev server

The production API on made-up data, kept in memory and lost on restart.

```bash
python -m devserver                    # http://127.0.0.1:8100
python -m devserver --real backlog     # the real BacklogService, the rest made up
```

Modules for `--real`: `access`, `audit`, `auth`, `backlog`, `github`, `graph`,
`people`, `proposals`, `sharing`. Real modules need `DATABASE_URL`.

## Signing in

| As | How |
|---|---|
| Member with GitHub | The GitHub button signs in at once |
| Member without GitHub | `helena.dias@example.org`, code `123456` |
| Administrator | `/admin/login`: `admin` / `orbit-dev-admin`; 2FA code `123456` once enabled |

The link from the sign-in mail is printed in the console.

## Real modules and sign-in

With `--real auth` the real `AuthService` runs, so the GitHub button answers
`oauth_failed` until a GitHub App is configured. Create an administrator and sign
in with the password instead:

```bash
python -m app.cli create-admin --login admin --email admin@example.org
```

Then open `/admin/login` and use that password. Without SMTP, the e-mail sign-in
code is written to the worker log rather than mailed.

## Trying the difficult cases

| To see | Do |
|---|---|
| The conflict dialog | Save the task whose title starts with `[conflict]`: once for the task, once for a project field |
| A refusal from GitHub | Change the task whose title starts with `[github-down]` |
| Imported Cyrillic | Open the task whose title mentions the login redirect |
| The spam limit | Send six proposals within an hour |
| The admin lockout | Enter a wrong password five times; restart to unlock |
