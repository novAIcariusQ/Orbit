# Backend guide

Your part: data, GitHub and business logic. Read `docs/api-guide.md` first.

## What you fill in

| File | Class | Stage |
|---|---|---|
| `app/services/backlog.py` | `BacklogService` | 1 |
| `app/services/people.py` | `PeopleService` | 1 |
| `app/services/proposals.py` | `ProposalService`, except the spam checks | 1 |
| `app/services/github.py` | `GithubService` | 1 |
| `app/services/graph.py` | `GraphService` | 2 |

Models go to `app/models/`, jobs to `app/worker.py`. The webhook route is yours too:
create it outside `api_router`, under `/api/webhooks`, because GitHub sends neither a
session nor the CSRF header, and the Cyrillic guard skips that prefix only.

## Suggested order

Each step makes one more screen work on real data, so you can check it by eye with
`python -m devserver --real <module>`.

1. Models and migrations: Org, Repo, Project, Task, ProjectItem, Person, TaskAssignment.
2. `BacklogService.filters`, `list_tasks`, `get_task`: the list and the task page.
3. First full import from GitHub, then `GithubService.settings` and `start_sync`.
4. `update_task`, `create_task`, comments, `update_project_item`, `board`.
5. Webhooks and the 15-minute sync.
6. `PeopleService`, including the `assignee:<slug>` label.
7. `ProposalService`.
8. `GraphService` (stage 2).

Two foreign keys wait for your tables: `users.person_id` and `share_links.task_id`.

## Easy to miss

* **GitHub first.** Write to GitHub, then to the database. On refusal raise
  `github_failed(message)` and store nothing.
* **Whose name.** `user.github_token` is set: call GitHub with it. It is `None` after
  an e-mail sign-in: call as the App and add `via platform by <name>`.
* **Conflicts.** Compare `expected_updated_at` with the time GitHub reports, not with
  the local copy. When GitHub is newer, save its version and raise `conflict(task)`.
  GitHub keeps whole seconds, so store and compare whole seconds.
* **Conflicts in project fields.** Compare `expected_value` with the value read from
  GitHub just before the write, not with the local copy. `updated_at` says nothing here.
* **Two admins, one proposal.** Lock the row, compare `expected_status` with the stored
  status and raise `already_decided(proposal)` when they differ, before creating a task.
* **Drafts** have no repository, number, labels or milestone. `kind` is `draft`.
* **People without GitHub** never appear in GitHub assignees. They are the label
  `assignee:<slug>`; when the label disappears in GitHub, drop the assignment.
  Keep these labels out of `filters` and `repository_options`.
* **Status and other project fields** hold option ids, not names. A new Status on the
  board arrives as `PATCH /api/project-items/{item_id}`.
* **Cyrillic from GitHub** is stored and returned as it is.
* **The audit journal.** Call `write_audit_log(...)` for every change, in the same
  transaction. `entity_label`, `before` and `after` hold names, not ids: see section 4 of
  `docs/session-contract.md`.
* **Departments on the graph.** `GraphNode.department_ids` repeats the People card. The
  department filter of the graph has no other source.
* **5,000 tasks.** The list must answer within 300 ms: index `updated_at`, `state`
  and `repo_id`, use a GIN index for search, and avoid one query per row.
