// The words a ShotCraft demo shows: JSX text and the string attributes/props of JSX elements (TypeScript's own parser,
// so code like `a > b && c < d` is never mistaken for text). Prints [{start,end,text,kind}] for one .tsx file, or with
// --apply <json> rewrites the file: each listed span replaced by the given text (JSX text as {"..."}).
const ts = require('typescript');
const fs = require('fs');
const [, , file, mode, spec] = process.argv;
const src = fs.readFileSync(file, 'utf8');
const sf = ts.createSourceFile(file, src, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
const out = [];
const CODE = /^(clamp|extend|identity|wrap|userSpaceOnUse|objectBoundingBox|none|auto|inherit|normal|bold|nowrap|hidden|visible|absolute|relative|flex|center|block|inline|round|butt|miter|evenodd|nonzero|forwards|both|linear|ease|ease-in|ease-out|ease-in-out|preserve-3d|uppercase|lowercase|transparent|currentColor|tabular-nums|break-word|pre|pre-wrap|solid|dashed|SourceGraphic|SourceAlpha|BackgroundImage|left|right|top|bottom|border-box|content-box|dark|light|italic|oblique|en-US|soft-light|overlay|multiply|screen|lighten|darken|start|end|middle|green|rose|blue|amber|red|orange|violet|purple|teal|cyan|gray|grey|slate|pink|lime|yellow|spin|layer|dash|stagger|swatch|pills|tri|img|span|div|svg)$/;
const wordy = (s) => { const t = s.trim(); return /[A-Za-z一-鿿]{2}/.test(t) && !/^(#|rgba?\(|hsla?\(|oklch\(|var\(|calc\()/.test(t)
  && !/(gradient|url|cubic-bezier|blur|drop-shadow|translate\w*|rotate\w*|scale\w*|matrix\w*|inset|polygon|circle|perspective|steps)\(/.test(t) && !CODE.test(t)
  && !/^[a-z]+[A-Z]\w*$/.test(t) && !/^-?[\d.,]+\s*(px|em|rem|%|deg|ms|s|x|f|fps)?$/.test(t) && !/^(M|m)[\d\s.,-]/.test(t); };
const CODEKEY = /^(icon|kind|type|side|tone|align|variant|anchor|dir|direction|mode|shape|position|pos|state|easing|ease|curve|look|theme|palette|layout|axis|edge|corner|from|to|origin|placement|style|weight|cap|join|blend|fit|repeat|cursor|glyph|sym|symbol|id|key|ref|slot|zone|lane|group|role)$/i;
const TEXTY = /^(label|labels|title|text|name|caption|heading|head|sub|subtitle|desc|description|body|value|tag|tags|cmd|command|line|lines|word|words|query|placeholder|status|note|author|quote|role|unit|cta|eyebrow|kicker|hint|meta|out|output|prompt|msg|message|item|items|step|day|date|time|when|who|from|to|price|plan|badge|chip|tab|path|file|url|host|handle|user|reply|answer|question|q|a|big|small|left|right|before|after|old|new|summary|headline)$/i;
const NOTEXT_CALL = /^(type|alpha|mix|glow|interpolate|ramp|spring|springAt|staticFile|require|useId|stagger|Easing\.\w+|EASE\.\w+|softShadow|hairline|surface|velocity|random|noise\w*|String|Number|parseInt|parseFloat|console\.\w+|\w+\.(includes|indexOf|startsWith|endsWith|split|join|replace|padStart|padEnd|toFixed|getElementById|querySelector|setAttribute))$/;
function inStyle(n) {
  for (let p = n.parent; p && !ts.isSourceFile(p); p = p.parent) {
    if (ts.isJsxAttribute(p)) return /^(style|className|d|fill|stroke|transform|filter|mask|clipPath|points|viewBox|gradientUnits|patternUnits|fontFamily|href|src|id|key)$/.test(p.name.getText(sf));
    if (ts.isPropertyAssignment(p) && /^(style|css|sx)$/.test(p.name.getText(sf))) return true;
    if (ts.isBlock(p) || ts.isArrowFunction(p)) return false;
  }
  return false;
}
function codeUse(n) {
  const p = n.parent;
  if (ts.isImportDeclaration(p) || ts.isExportDeclaration(p) || ts.isExternalModuleReference(p) || ts.isLiteralTypeNode(p)) return true;
  if (ts.isPropertyAssignment(p) && p.name === n) return true;
  if (ts.isElementAccessExpression(p) || ts.isCaseClause(p) || ts.isComputedPropertyName(p)) return true;
  if (ts.isBinaryExpression(p) && /^(===|!==|==|!=|in)$/.test(p.operatorToken.getText(sf))) return true;
  if (ts.isCallExpression(p) && p.arguments.includes(n) && NOTEXT_CALL.test(p.expression.getText(sf))) return true;
  if (ts.isPropertyAssignment(p) && /^(file|src|key|id|font|fontFamily|color|bg|background|accent|ease|easing|extrapolateLeft|extrapolateRight|transform|filter|d|path|fill|stroke)$/i.test(p.name.getText(sf).replace(/['"]/g, ''))) return true;
  if (ts.isPropertyAssignment(p) && /^[a-z-]+$/.test(n.text) && CODEKEY.test(p.name.getText(sf).replace(/['"]/g, ''))) return true;
  return inStyle(n);
}
function sentence(n) { for (let p = n.parent, k = 0; p && k < 3; p = p.parent, k++) if (ts.isArrayLiteralExpression(p)) return p.getText(sf).match(/'[A-Za-z]{3,}[,.]?'/g)?.length >= 3; return false; }
function inArray(n) { for (let p = n.parent, k = 0; p && k < 3; p = p.parent, k++) if (ts.isArrayLiteralExpression(p)) return true; return false; }
function inJsxBranch(n) { return ts.isConditionalExpression(n.parent) && n.parent.parent && (ts.isJsxExpression(n.parent.parent) || ts.isParenthesizedExpression(n.parent.parent)); }
function visit(n) {
  if (ts.isJsxText(n)) {
    const t = n.getText(sf);
    if (wordy(t) && t.trim()) out.push({ start: n.getStart(sf), end: n.getEnd(), text: t.trim(), kind: 'jsx' });
    return;
  }
  if (ts.isJsxAttribute(n) && n.initializer && ts.isStringLiteral(n.initializer)) {
    const name = n.name.getText(sf);
    const v = n.initializer.text;
    if (!/^(className|style|src|href|id|key|d|fill|stroke|viewBox|fontFamily|transform|points|mode|look|variant|filter|mask|clipPath|gradientUnits|patternUnits|in|in2|result|operator|type|values|stdDeviation|textAnchor|dominantBaseline)$/.test(name) && wordy(v) && !/^[a-z-]+$/.test(v))
      out.push({ start: n.initializer.getStart(sf), end: n.initializer.getEnd(), text: v, kind: 'attr' });
    return;
  }
  if (ts.isStringLiteral(n) || ts.isNoSubstitutionTemplateLiteral(n)) {
    const t = n.text;
    const ok = wordy(t) || (inArray(n) && /^[A-Za-z][.,!?]?$/.test(t.trim()) && sentence(n)) || (inJsxBranch(n) && /^[\d.,]+[kKmMbB%x]?$/.test(t.trim()));
    if (ok && !codeUse(n) && !/[\/\\]|\.(png|jpe?g|svg|json|mp4|wav|mp3)$/.test(t))
      out.push({ start: n.getStart(sf), end: n.getEnd(), text: t, kind: 'str' });
    return;
  }
  ts.forEachChild(n, visit);
}
visit(sf);
if (mode === '--apply') {
  const repl = JSON.parse(fs.readFileSync(spec, 'utf8'));          // [{start,end,text,kind}] in any order
  let s = src;
  for (const r of [...repl].sort((a, b) => b.start - a.start)) {
    const raw = src.slice(r.start, r.end);
    let text = r.text.replace(/&nbsp;/g, '\u00a0').replace(/&amp;/g, '&');
    if (r.kind === 'jsx') {
      const lead = /^[ \t]+/.exec(raw), trail = /[ \t]+$/.exec(raw);
      if (lead && !/\n/.test(raw.slice(0, raw.search(/\S/)))) text = ' ' + text;
      if (trail && !/\n/.test(raw.slice(raw.search(/\s*$/)))) text = text + ' ';
    }
    const lit = JSON.stringify(text);
    const put = r.kind === 'jsx' || r.kind === 'attr' ? `{${lit}}` : lit;
    s = s.slice(0, r.start) + put + s.slice(r.end);
  }
  process.stdout.write(s);
} else {
  process.stdout.write(JSON.stringify(out));
}
