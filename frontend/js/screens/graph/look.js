// How nodes and lines look, for the canvas and for the SVG file alike.

export const INK = '#1a1a1a';
export const PAPER = '#ffffff';
export const GREY = '#666666';
export const FONT = 'Arial, Helvetica, sans-serif';
export const LINE_HEIGHT = 1.25;
export const FRAME = 2;
export const CORNER = 3;
export const ARROW_SCALE = 1.3;

export const NODES = {
  department: { width: 176, height: 60, fontSize: 15, fontWeight: 700, maxLines: 3, fill: INK, color: PAPER },
  person: { width: 128, height: 40, fontSize: 13, fontWeight: 400, maxLines: 3, fill: PAPER, color: INK },
};
export const NODE_PADDING = 10;

export const LINES = {
  solid: { width: 2, dash: null },
  dashed: { width: 2, dash: [8, 5] },
  thick: { width: 5, dash: null },
  contains: { width: 1.5, dash: null },
};

export const EDGE_LABEL = { fontSize: 12, fontWeight: 400, maxWidth: 150, maxLines: 2, padding: 3 };

export const fontOf = ({ fontSize, fontWeight }) => `${fontWeight} ${fontSize}px ${FONT}`;
