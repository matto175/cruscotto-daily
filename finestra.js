// Cruscotto Daily: finestra propria (WebKit) con opzione "sempre sopra". Applet stay-open: un clic sull'icona
// quando è già aperta la riporta davanti, non ne apre un'altra. Lo stato "sempre sopra" sta in sopra.txt (1/0).
ObjC.import('Cocoa'); ObjC.import('WebKit');
var W = null, SOPRA = $.NSHomeDirectory().js + '/dai-tools/cruscotto/sopra.txt', ult = '';
// porta: variabile d'ambiente, altrimenti porta.txt scritto dall'installatore (dal Dock l'ambiente non c'è), altrimenti 8765
function porta() {
  var e = $.NSProcessInfo.processInfo.environment.objectForKey('CRUSCOTTO_PORTA');
  if (!e.isNil() && /^[0-9]{2,5}$/.test(e.js)) return e.js;
  var f = $.NSString.stringWithContentsOfFileEncodingError($.NSHomeDirectory().js + '/dai-tools/cruscotto/porta.txt', 4, null);
  if (!f.isNil() && /^[0-9]{2,5}$/.test(f.js.trim())) return f.js.trim();
  return '8765';
}
function leggiSopra() { var s = $.NSString.stringWithContentsOfFileEncodingError(SOPRA, 4, null); return s.isNil() ? '0' : s.js.trim(); }
function applica() { var v = leggiSopra(); if (v === ult) return; ult = v; W.level = (v === '1') ? 3 : 0; }
function run() {
  var sc = $.NSScreen.mainScreen.visibleFrame, w = 620, h = Math.min(1200, sc.size.height);
  var r = $.NSMakeRect(sc.origin.x + sc.size.width - w, sc.origin.y, w, h);
  W = $.NSWindow.alloc.initWithContentRectStyleMaskBackingDefer(r, 15, 2, false);
  W.title = 'Cruscotto Daily'; W.releasedWhenClosed = false; W.frameAutosaveName = 'CruscottoDaily';
  W.collectionBehavior = 1; // visibile in tutte le Scrivanie
  W.backgroundColor = $.NSColor.colorWithSRGBRedGreenBlueAlpha(0.086, 0.082, 0.075, 1); // scuro come il cruscotto: niente lampo bianco all'avvio
  var web = $.WKWebView.alloc.initWithFrameConfiguration(W.contentView.bounds, $.WKWebViewConfiguration.alloc.init);
  web.autoresizingMask = 18; W.contentView.addSubview(web);
  web.loadRequest($.NSURLRequest.requestWithURL($.NSURL.URLWithString('http://127.0.0.1:' + porta() + '/')));
  applica(); W.makeKeyAndOrderFront(null); $.NSApplication.sharedApplication.activateIgnoringOtherApps(true);
  $.NSTimer.scheduledTimerWithTimeIntervalRepeatsBlock(1, true, function () { applica(); });
}
function reopen() { if (W) { W.makeKeyAndOrderFront(null); $.NSApplication.sharedApplication.activateIgnoringOtherApps(true); } }
