// Icona del Cruscotto Daily, retrofuturista: sole a strisce al tramonto, griglia al neon in prospettiva,
// monitor CRT con quattro tessere e un "?" ambra che brilla. 1024 px.
ObjC.import('AppKit');
function col(h, a) {
  const r = parseInt(h.substr(1, 2), 16) / 255, g = parseInt(h.substr(3, 2), 16) / 255, b = parseInt(h.substr(5, 2), 16) / 255;
  return $.NSColor.colorWithSRGBRedGreenBlueAlpha(r, g, b, a === undefined ? 1 : a);
}
const R = (x, y, w, h) => $.NSMakeRect(x, y, w, h);
function tondo(x, y, w, h, rad) { return $.NSBezierPath.bezierPathWithRoundedRectXRadiusYRadius(R(x, y, w, h), rad, rad); }
function bagliore(c, raggio) { const s = $.NSShadow.alloc.init; s.shadowColor = c; s.shadowBlurRadius = raggio; s.shadowOffset = $.NSMakeSize(0, 0); s.set; }
function nessunBagliore() { const s = $.NSShadow.alloc.init; s.shadowColor = $.NSColor.clearColor; s.set; }
function linea(x1, y1, x2, y2, c, w) { const p = $.NSBezierPath.bezierPath; p.moveToPoint($.NSMakePoint(x1, y1)); p.lineToPoint($.NSMakePoint(x2, y2)); p.lineWidth = w; c.setStroke; p.stroke; }
function sfumatura(path, c1, c2, ang) { $.NSGradient.alloc.initWithStartingColorEndingColor(c1, c2).drawInBezierPathAngle(path, ang); }

function run(argv) {
  const S = 1024;
  const rep = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(null, S, S, 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
  $.NSGraphicsContext.saveGraphicsState;
  $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep));

  // fondo: cielo notturno viola-blu dentro il quadrato arrotondato di macOS
  const fondo = tondo(100, 100, 824, 824, 185);
  sfumatura(fondo, col('#0a0b1e'), col('#3a1250'), 90);
  fondo.addClip;

  // sole a strisce dietro l'orizzonte
  const sole = $.NSBezierPath.bezierPathWithOvalInRect(R(312, 360, 400, 400));
  sfumatura(sole, col('#ff3d7f'), col('#ffb347'), 90);
  col('#1a0d33').setFill;
  [430, 465, 495, 522, 546].forEach((y, i) => $.NSRectFill(R(300, y, 424, 8 + i * 3)));

  // pavimento e griglia al neon in prospettiva
  col('#0b0820').setFill; $.NSRectFill(R(100, 100, 824, 330));
  bagliore(col('#ff2bd6', 0.9), 14);
  const oriz = 430, cx = 512;
  for (let i = -7; i <= 7; i++) linea(cx + i * 22, oriz, cx + i * 150, 100, col('#ff2bd6', 0.85), 4);
  [0, 30, 66, 112, 172, 250].forEach(d => linea(100, oriz - d, 924, oriz - d, col('#ff2bd6', 0.85), 4));
  linea(100, oriz, 924, oriz, col('#ff7ae5'), 6);

  // monitor CRT
  bagliore(col('#22e6ff', 0.8), 30);
  const corpo = tondo(262, 250, 500, 380, 60);
  sfumatura(corpo, col('#2a2d3e'), col('#151724'), 90);
  nessunBagliore();
  const vetro = tondo(300, 290, 424, 300, 40);
  col('#06121a').setFill; vetro.fill;
  bagliore(col('#22e6ff', 0.9), 10);
  col('#22e6ff').setStroke; vetro.lineWidth = 6; vetro.stroke;

  // quattro tessere sullo schermo
  const t = [[330, 450, '#22e6ff'], [522, 450, '#ff2bd6'], [330, 310, '#ffb347']];
  t.forEach(([x, y, c]) => { bagliore(col(c, 0.9), 16); col(c, 0.9).setFill; tondo(x, y, 172, 110, 16).fill; });
  bagliore(col('#ffd23f'), 26);
  col('#ffd23f').setStroke; const q = tondo(522, 310, 172, 110, 16); q.lineWidth = 6; q.stroke;
  const a = $.NSMutableDictionary.alloc.init;
  a.setObjectForKey($.NSFont.systemFontOfSizeWeight(120, 0.6), $.NSFontAttributeName);
  a.setObjectForKey(col('#ffd23f'), $.NSForegroundColorAttributeName);
  $.NSString.alloc.initWithUTF8String('?').drawAtPointWithAttributes($.NSMakePoint(578, 300), a);
  nessunBagliore();

  // righe di scansione del CRT
  for (let y = 292; y < 590; y += 9) { col('#000000', 0.22).setFill; $.NSRectFillUsingOperation(R(300, y, 424, 3), $.NSCompositingOperationSourceOver); }

  // piedino del monitor
  col('#151724').setFill; tondo(452, 214, 120, 40, 12).fill;

  $.NSGraphicsContext.restoreGraphicsState;
  rep.representationUsingTypeProperties($.NSBitmapImageFileTypePNG, $()).writeToFileAtomically(argv[0], true);
}
