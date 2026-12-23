// Downloads the visible part of the graph as a picture.

import { h } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { menuButton } from '../../ui/menu.js';
import { toast } from '../../ui/toast.js';
import { drawGraph, toSvgFile } from './drawing.js';

const fileName = (extension) => `org-graph-${new Date().toISOString().slice(0, 10)}.${extension}`;

function download(file, name) {
  const href = URL.createObjectURL(file);
  h('a', { href, download: name }).click();
  // The browser reads the address after the click: taking it back at once cancels the download.
  setTimeout(() => URL.revokeObjectURL(href), 60000);
  toast(t('graph.exported', { name }));
}

const makeSvg = async (canvas) => toSvgFile(drawGraph(canvas.describe(), t('graph.title')));

async function save(make, canvas, extension) {
  try {
    download(await make(canvas), fileName(extension));
  } catch (error) {
    console.error(error);
    toast(t('graph.export_failed'), { isError: true });
  }
}

export const exportButton = (canvas) => menuButton({
  label: tr('graph.export'),
  text: tr('graph.export'),
  items: () => [
    { text: tr('graph.export_png'), onSelect: () => save(() => canvas.toPng(), canvas, 'png') },
    { text: tr('graph.export_svg'), onSelect: () => save(makeSvg, canvas, 'svg') },
  ],
});
