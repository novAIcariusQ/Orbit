# Frontend guide

Plain HTML, CSS and JavaScript modules. No framework, no build step, no CDN: what is
in `frontend/` is what the browser runs. `app/web.py` serves it.

```bash
python -m devserver          # then open http://127.0.0.1:8100
cd frontend && node --test   # Cyrillic rules, translations
```

| Path | Contents |
|---|---|
| `js/main.js` | The list of addresses and the start |
| `js/lib/` | Requests, texts, router, session, elements, formats. No interface |
| `js/ui/` | Shared parts: forms, dialogs, menus, pickers, paging, states, shell |
| `js/screens/` | One module per screen, loaded when first opened |
| `css/` | `base` tokens, `shell` page frame, `components` shared parts, `screens` the rest |
| `locales/` | `en.json` and `pt.json`: every text of the interface |
| `vendor/` | Third-party libraries, unchanged |

## A screen

```js
export async function screen({ params, query, signal }) {
  const person = await api.get(`/people/${params.id}`, { signal });
  return {
    title: () => person.name,          // heading, tab title
    content: h('section', { class: 'panel' }, ...),
    actions: [h('button', ...)],       // optional, next to the heading
    update({ params, query }) {},      // optional: a new address without a rebuild
    destroy() {},                      // optional: timers, graph instances
  };
}
```

Errors thrown while loading become an error page with a retry button. Do not catch
what you cannot handle better.

## Rules

* **Elements** come from `h()`. Never use `innerHTML`: data from GitHub and guests
  stays text. Markdown goes through `renderMarkdown()` and nowhere else.
* **Texts** come from the locale files. In elements use `tr('key')`, not `t('key')`:
  it is live and follows the language switch without a reload. Dates and numbers are
  live as functions: `() => formatDate(value)`. Data from the API is not translated.
* **The Cyrillic ban** covers every field on its own. Fields from `textField` and
  `textArea` also mark Cyrillic that came from GitHub and block saving.
* **Forms** use `buildForm()`, which shows server errors at the field named by the API.
* **The address holds the state** a user may want to share or return to: filters,
  page, open tab. Use links for navigation and buttons for actions.
* **PATCH sends changed fields only.** See `docs/api-guide.md`.
* **Unsaved text** is protected with `setLeaveGuard(confirmLeaving)`.
* **After a change** say so with `toast()`. After a failure keep what the user typed.

## Look

Black on white, 2px frames, 3px corners. No shadows, gradients or accent colours.
Headings and buttons are upper case through CSS; texts are written in sentence case.
States differ by fill: `badge-solid` is active or final, `badge` neutral,
`badge-faint` secondary.

| Width | Layout |
|---|---|
| 1024px and up | Tables, side panel, tabs on top |
| 768 to 1023px | Tables turn into cards, the side panel into a page |
| 360 to 767px | One column, tabs at the bottom, filters in a drawer, buttons 44x44px |

Everything works with a keyboard and keeps WCAG AA contrast.
