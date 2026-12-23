# Third-party libraries

Copied from npm as they are, minus the source map comments, so the browser loads
nothing from other sites and there is no build step. To update one, download the
package with `npm pack <name>@<version>`, replace the file and change this table.

| File | Package | From | Licence |
|---|---|---|---|
| `markdown-it.js` | markdown-it 15.2.1 | `dist/browser/markdown-it.esm.min.mjs` | MIT |
| `dompurify.js` | dompurify 3.5.2 | `dist/purify.es.mjs` | Apache-2.0 or MPL-2.0 |
| `qrcode.js` | qrcode-generator 2.0.4 | `dist/qrcode.mjs` | MIT, notice in the file |
| `cytoscape.js` | cytoscape 3.35.1 | `dist/cytoscape.esm.min.mjs` | MIT |
