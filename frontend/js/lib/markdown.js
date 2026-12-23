// Markdown from tasks, comments and proposals. This is the only place where text
// becomes markup: markdown-it drops raw HTML, DOMPurify checks the result again.

import DOMPurify from '../../vendor/dompurify.js';
import MarkdownIt from '../../vendor/markdown-it.js';
import { h } from './dom.js';
import { tr } from './i18n.js';

const parser = new MarkdownIt({ html: false, linkify: true, breaks: true });

const ALLOWED = {
  ALLOWED_TAGS: [
    'p', 'br', 'hr', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'strong', 'em', 's', 'a', 'img', 'ul',
    'ol', 'li', 'blockquote', 'code', 'pre', 'table', 'thead', 'tbody', 'tr', 'th', 'td',
  ],
  ALLOWED_ATTR: ['href', 'src', 'alt', 'title', 'start'],
  ALLOWED_URI_REGEXP: /^(?:https?:|mailto:|#)/i,
  RETURN_DOM_FRAGMENT: true,
};

const TASK_MARK = /^\[([ xX])\]\s+/;

function showCheckboxes(parts) {
  for (const item of parts.querySelectorAll('li')) {
    const text = document.createTreeWalker(item, NodeFilter.SHOW_TEXT).nextNode();
    const mark = text?.data.match(TASK_MARK);
    if (!mark) continue;
    const isDone = mark[1] !== ' ';
    text.data = text.data.slice(mark[0].length);
    text.before(h('input', {
      type: 'checkbox', checked: isDone, disabled: true, 'aria-label': tr(isDone ? 'common.item_done' : 'common.item_not_done'),
    }));
    item.classList.add('checklist-item');
  }
}

function linkInsteadOf(image) {
  const address = image.getAttribute('src');
  return h('a', { href: address }, image.alt || address);
}

// Guests write proposals: a picture there could tell a stranger's server who reads
// it and when, so `showImages: false` turns pictures into links.
export function renderMarkdown(source, { showImages = true } = {}) {
  // Still outside the page: a picture is requested the moment it enters, so it has
  // to be settled here.
  const parts = DOMPurify.sanitize(parser.render(source), ALLOWED);
  for (const image of parts.querySelectorAll('img')) {
    if (showImages) {
      image.loading = 'lazy';
      image.referrerPolicy = 'no-referrer';
    } else image.replaceWith(linkInsteadOf(image));
  }
  for (const link of parts.querySelectorAll('a')) {
    link.target = '_blank';
    link.rel = 'noopener noreferrer nofollow';
  }
  for (const table of parts.querySelectorAll('table')) {
    const scroller = h('div', { class: 'table-scroll', tabindex: '0' });
    table.replaceWith(scroller);
    scroller.append(table);
  }
  // Wide code scrolls sideways, and not every browser lets the keyboard do that by itself.
  for (const code of parts.querySelectorAll('pre')) code.tabIndex = 0;
  showCheckboxes(parts);
  return h('div', { class: 'markdown' }, parts);
}
