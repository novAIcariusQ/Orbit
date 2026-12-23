// Building elements without templates or innerHTML: text stays text, so data from
// GitHub or from guests can never turn into markup.
//
//   h('button', { type: 'button', class: 'button', onclick: save }, tr('common.save'))
//
// A function given as a child or a property (event handlers aside) is a live value:
// it runs now and again after every language change.

const SVG_NAMESPACE = 'http://www.w3.org/2000/svg';
const PROPERTIES = new Set(['value', 'checked', 'selected', 'disabled', 'indeterminate']);

let liveValues = [];
let pruneAt = 2000;

function bind(node, read, write) {
  write(node, read());
  liveValues.push({ node: new WeakRef(node), read, write });
  if (liveValues.length > pruneAt) {
    liveValues = liveValues.filter((entry) => entry.node.deref());
    pruneAt = Math.max(2000, liveValues.length * 2);
  }
}

export function refreshLiveValues() {
  liveValues = liveValues.filter((entry) => {
    const node = entry.node.deref();
    if (node) entry.write(node, entry.read());
    return Boolean(node);
  });
}

function writeProperty(element, name, value) {
  if (PROPERTIES.has(name) && name in element) element[name] = value ?? '';
  else if (value === false || value === null || value === undefined) element.removeAttribute(name);
  else element.setAttribute(name, value === true ? '' : value);
}

function setProperty(element, name, value) {
  if (name.startsWith('on')) element.addEventListener(name.slice(2), value);
  else if (name === 'style') Object.entries(value).forEach(([key, v]) => element.style.setProperty(key, v));
  else if (name === 'dataset') Object.assign(element.dataset, value);
  else if (typeof value === 'function') bind(element, value, (node, v) => writeProperty(node, name, v));
  else writeProperty(element, name, value);
}

function appendChildren(element, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    if (typeof child === 'function') {
      const text = document.createTextNode('');
      bind(text, child, (node, value) => { node.data = value; });
      element.append(text);
    } else element.append(child);
  }
}

function build(element, props, children) {
  // Children first: a <select> can take its value only after its options exist.
  appendChildren(element, children);
  Object.entries(props ?? {}).forEach(([name, value]) => setProperty(element, name, value));
  return element;
}

export const h = (tag, props, ...children) => build(document.createElement(tag), props, children);

export const svg = (tag, props, ...children) =>
  build(document.createElementNS(SVG_NAMESPACE, tag), props, children);

let lastId = 0;
export const uniqueId = (prefix) => `${prefix}-${(lastId += 1)}`;

export function debounce(action, delay) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => action(...args), delay);
  };
}
