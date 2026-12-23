// Requests to /api. Failures always arrive as ApiError.
//
//   const page = await api.get('/tasks', { query: { state: 'open', label: ['a', 'b'] }, signal });
//   await api.patch(`/tasks/${id}`, { title, expected_updated_at });

import { hasText, t } from './i18n.js';

export class ApiError extends Error {
  constructor(status, payload, retryAfter) {
    super(typeof payload.detail === 'string' ? payload.detail : `HTTP ${status}`);
    this.status = status;
    this.code = payload.code ?? (status === 422 ? 'invalid' : `http_${status}`);
    this.payload = payload;
    this.retryAfter = retryAfter;
  }

  // Problems by input name: { title: 'invalid' }.
  get fields() {
    const { detail, field } = this.payload;
    if (field) return { [field]: this.code };
    if (!Array.isArray(detail)) return {};
    return Object.fromEntries(
      detail
        .map((problem) => [problem.loc.slice(1).join('.'), problem.type])
        .filter(([name]) => name)
        .map(([name, type]) => [name, hasText(`errors.${type}`) ? type : 'invalid']),
    );
  }
}

let onSignedOut = () => {};
export const whenSignedOut = (handler) => { onSignedOut = handler; };

function buildUrl(path, query = {}) {
  const url = new URL(`/api${path}`, location.origin);
  for (const [name, value] of Object.entries(query)) {
    for (const item of [value].flat()) {
      if (item !== undefined && item !== null && item !== '') url.searchParams.append(name, item);
    }
  }
  return url;
}

async function request(method, path, { body, query, signal } = {}) {
  const headers = { 'X-Orbit-Request': '1' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  let response;
  try {
    response = await fetch(buildUrl(path, query), {
      method, headers, signal, body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new ApiError(0, { code: 'offline' });
  }
  const isJson = response.headers.get('content-type')?.includes('application/json');
  // 204 is announced as JSON too, but has no body to parse.
  const data = isJson && response.status !== 204 ? await response.json() : null;
  if (response.ok) return data;
  const error = new ApiError(response.status, data ?? {}, Number(response.headers.get('retry-after')));
  if (error.code === 'not_signed_in') onSignedOut();
  throw error;
}

export const api = {
  get: (path, options) => request('GET', path, options),
  post: (path, body, options) => request('POST', path, { ...options, body }),
  patch: (path, body, options) => request('PATCH', path, { ...options, body }),
  put: (path, body, options) => request('PUT', path, { ...options, body }),
  delete: (path, options) => request('DELETE', path, options),
};

// What to tell the user. Never the English `detail` of the server.
export function errorText(error) {
  if (!(error instanceof ApiError)) {
    console.error(error);
    return t('errors.unexpected');
  }
  if (error.code === 'rate_limited') {
    return t('errors.rate_limited', { count: Math.max(1, Math.ceil(error.retryAfter / 60)) });
  }
  if (error.code === 'github_error') {
    return t('errors.github_error', { message: error.payload.github_message });
  }
  return t(hasText(`errors.${error.code}`) ? `errors.${error.code}` : 'errors.unexpected');
}
