#!/usr/bin/env python3
"""Owned-loopback Chromium capture for rendered design_lint rules.

Phase R1 launches a temporary headless Chromium instance with an isolated
profile, captures load-time script failures and computed clip-path values,
then always terminates the owned process. Only file:// and loopback HTTP(S)
targets are accepted; remote capture is deliberately out of scope.
"""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import shutil as _shutil
import time
import urllib.parse
import urllib.request

_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def validate_local_target(url):
    parsed = urllib.parse.urlparse(str(url))
    if parsed.scheme in ("http", "https"):
        host = (parsed.hostname or "").lower()
        if host not in _LOOPBACK_HOSTS:
            raise ValueError(
                "rendered capture is restricted to file or loopback URLs")
    elif parsed.scheme not in ("file", ""):
        raise ValueError(f"unsupported rendered target scheme: {parsed.scheme}")
    return str(url)


def target_to_url(target):
    text = str(target)
    if text.startswith(("http://", "https://", "file://")):
        return validate_local_target(text)
    path = Path(text)
    if path.is_dir():
        path = path / "index.html"
    if not path.is_file():
        raise ValueError(f"rendered target not found: {target}")
    return path.resolve().as_uri()


def _venv_site_packages(extension_root=None):
    """Existing site-packages dirs in the extension's isolated venv.

    Both Windows (`Lib/site-packages`) and POSIX (`lib/pythonX.Y/site-packages`)
    layouts are accepted independent of the host running the linter so tests
    and cross-platform checkouts can inspect either shape.
    """
    root = Path(extension_root) if extension_root else Path(__file__).resolve().parent
    venv = root / ".venv"
    candidates = [venv / "Lib" / "site-packages"]
    candidates.extend(sorted((venv / "lib").glob("python*/site-packages")))
    return [path for path in candidates if path.is_dir()]


def _import_websocket(extension_root=None):
    """Import websocket-client, falling back to the extension venv.

    Installers intentionally isolate extension dependencies. The lint skill is
    nevertheless invoked with the ambient Python, so without this fallback the
    installed dependency is present but unreachable on a clean system Python.
    """
    try:
        import websocket
        return websocket
    except ImportError as first_error:
        for site in _venv_site_packages(extension_root):
            text = str(site)
            if text not in sys.path:
                sys.path.insert(0, text)
        if sys.modules.get("websocket") is None:
            sys.modules.pop("websocket", None)
        try:
            import websocket
            return websocket
        except ImportError:
            raise first_error


def find_browser():
    override = os.environ.get("DESIGN_LINT_BROWSER")
    candidates = []
    if override:
        candidates.append(override)
    candidates.extend(["chrome", "chromium", "chromium-browser", "msedge"])
    if sys.platform == "win32":
        roots = [os.environ.get("PROGRAMFILES", ""),
                 os.environ.get("PROGRAMFILES(X86)", ""),
                 os.environ.get("LOCALAPPDATA", "")]
        candidates.extend(str(Path(root) / "Google" / "Chrome" / "Application" / "chrome.exe")
                          for root in roots if root)
        candidates.extend(str(Path(root) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
                          for root in roots if root)
    for candidate in candidates:
        found = shutil.which(candidate) or (candidate if Path(candidate).is_file() else None)
        if found:
            return found
    return None


def _free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _http_json(url, timeout=1.0):
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


class _MiniCDP:
    def __init__(self, ws):
        self.ws = ws
        self.next_id = 0
        self.events = []

    def _recv(self):
        msg = json.loads(self.ws.recv())
        if msg.get("method"):
            self.events.append(msg)
        return msg

    def call(self, method, params=None, session_id=None):
        self.next_id += 1
        mid = self.next_id
        frame = {"id": mid, "method": method, "params": params or {}}
        if session_id:
            frame["sessionId"] = session_id
        self.ws.send(json.dumps(frame))
        while True:
            msg = self._recv()
            if msg.get("id") != mid:
                continue
            if "error" in msg:
                raise RuntimeError(f"cdp {method}: {msg['error']}")
            return msg.get("result") or {}

    def pump_until(self, method_name, deadline):
        while time.monotonic() < deadline:
            try:
                msg = self._recv()
            except Exception:
                return False
            if msg.get("method") == method_name:
                return True
        return False


_SNAPSHOT_JS = r"""
(() => {
  const nameOf = (el) => {
    let s = el.tagName.toLowerCase();
    if (el.id) return s + '#' + el.id;
    if (el.classList && el.classList.length) return s + '.' + Array.from(el.classList).slice(0, 2).join('.');
    return s;
  };
  const elements = Array.from(document.querySelectorAll('*'));
  const indexOf = new Map();
  elements.forEach((el, index) => indexOf.set(el, index));
  const clipPaths = [];
  const overflow = [];
  const isScroll = (value) => value === 'auto' || value === 'scroll';
  const isClip = (value) => value === 'hidden' || value === 'clip';
  const splitLayers = (value) => {
    const layers = [];
    let depth = 0;
    let quote = null;
    let start = 0;
    for (let index = 0; index < value.length; index += 1) {
      const ch = value[index];
      if (quote) {
        if (ch === quote && value[index - 1] !== '\\') quote = null;
        continue;
      }
      if (ch === '"' || ch === "'") { quote = ch; continue; }
      if (ch === '(') depth += 1;
      else if (ch === ')') depth = Math.max(0, depth - 1);
      else if (ch === ',' && depth === 0) {
        layers.push(value.slice(start, index).trim());
        start = index + 1;
      }
    }
    layers.push(value.slice(start).trim());
    return layers.filter(Boolean);
  };
  const alphaMin = (layer) => {
    const text = layer.toLowerCase();
    if (/\btransparent\b/.test(text)) return 0;
    const alphas = [];
    const commaAlpha = /(?:rgba|hsla)\([^)]*,\s*([0-9.]+%?)\s*\)/gi;
    const modernAlpha = /(?:rgb|hsl|lab|lch|oklab|oklch)\([^)]*\/\s*([0-9.]+%?)\s*\)/gi;
    for (const rx of [commaAlpha, modernAlpha]) {
      let match;
      while ((match = rx.exec(text))) {
        const raw = match[1];
        const value = parseFloat(raw.replace('%', ''));
        if (!Number.isNaN(value)) alphas.push(raw.endsWith('%') ? value / 100 : value);
      }
    }
    return alphas.length ? Math.min(...alphas) : 1;
  };
  const layerType = (layer) => {
    const lower = layer.trim().toLowerCase();
    if (/^(?:repeating-)?(?:linear|radial|conic)-gradient\(/.test(lower)) return 'gradient';
    if (/^(?:url|image|image-set|-webkit-image-set)\(/.test(lower)) return 'image';
    return 'other';
  };
  const opacityState = (el) => {
    let effective = 1;
    let animated = false;
    for (let current = el; current; current = current.parentElement) {
      const style = getComputedStyle(current);
      const opacity = parseFloat(style.opacity || '1');
      if (!Number.isNaN(opacity)) effective *= opacity;
      const transition = (style.transitionProperty || '').toLowerCase();
      const hasTime = (value) => String(value || '').split(',').some((part) => parseFloat(part) > 0);
      const animates = style.animationName !== 'none' && hasTime(style.animationDuration);
      const transitions = (transition.includes('opacity') || transition.includes('all')) && hasTime(style.transitionDuration);
      if (animates || transitions) animated = true;
    }
    return {effective, animated};
  };
  const rasterCandidates = [];
  const pushRaster = (el, kind, source, layers) => {
    if (rasterCandidates.length >= 200) return;
    const style = getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden') return;
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    const opacity = opacityState(el);
    rasterCandidates.push({
      index: indexOf.get(el),
      selector: nameOf(el),
      kind,
      source: (source || '').slice(0, 160),
      rect: {left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom, width: rect.width, height: rect.height},
      effective_opacity: opacity.effective,
      opacity_animated: opacity.animated,
      background_layers: layers || [],
    });
  };
  for (const img of Array.from(document.querySelectorAll('img'))) {
    pushRaster(img, 'img', img.currentSrc || img.src || '', []);
  }
  for (const el of elements) {
    const background = getComputedStyle(el).backgroundImage;
    if (!background || background === 'none' || !background.includes('url(')) continue;
    const layers = splitLayers(background).map((text) => ({
      type: layerType(text),
      alpha_min: layerType(text) === 'gradient' ? alphaMin(text) : null,
      source: layerType(text) === 'image' ? text.slice(0, 160) : '',
    }));
    if (!layers.some((layer) => layer.type === 'image')) continue;
    const imageLayer = layers.find((layer) => layer.type === 'image');
    pushRaster(el, 'background', imageLayer ? imageLayer.source : '', layers);
  }
  for (const el of elements) {
    const style = getComputedStyle(el);
    const rect = el.getBoundingClientRect();
    const cp = style.clipPath;
    if (cp && cp !== 'none') {
      clipPaths.push({selector: nameOf(el), clip_path: cp, width: rect.width, height: rect.height});
    }
    const scrollWidth = el.scrollWidth || 0;
    const clientWidth = el.clientWidth || 0;
    if (style.display === 'none' || style.visibility === 'hidden' ||
        clientWidth <= 0 || scrollWidth - clientWidth < 1) {
      continue;
    }
    let depth = 0;
    let ancestorClip = false;
    let ancestorScroll = false;
    const ancestors = [];
    for (let parent = el.parentElement; parent; parent = parent.parentElement) {
      const parentOverflow = getComputedStyle(parent).overflowX;
      if (isClip(parentOverflow)) ancestorClip = true;
      if (isScroll(parentOverflow)) ancestorScroll = true;
      const parentIndex = indexOf.get(parent);
      if (parentIndex !== undefined) ancestors.push(parentIndex);
      depth += 1;
    }
    overflow.push({
      index: indexOf.get(el),
      parent_index: indexOf.get(el.parentElement) ?? -1,
      ancestor_indices: ancestors,
      depth,
      selector: nameOf(el),
      text: (el.innerText || el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 80),
      scroll_width: scrollWidth,
      client_width: clientWidth,
      rect: {left: rect.left, right: rect.right, width: rect.width},
      self_clip_x: isClip(style.overflowX),
      ancestor_clip_x: ancestorClip,
      self_scroll_x: isScroll(style.overflowX),
      ancestor_scroll_x: ancestorScroll,
      text_overflow: style.textOverflow,
    });
  }
  const textBlocks = [];
  const excludedTags = new Set(['HEADER', 'NAV', 'FOOTER', 'ASIDE', 'FORM', 'BUTTON', 'A', 'LABEL', 'SELECT', 'TEXTAREA', 'INPUT', 'SVG', 'CANVAS']);
  const structuralTags = new Set(['DIV', 'SECTION', 'ARTICLE', 'MAIN']);
  const candidates = Array.from(document.querySelectorAll('p,li,blockquote,div,section,article,main'));
  for (const el of candidates) {
    if (textBlocks.length >= 300) break;
    const style = getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden') continue;
    const directTextLength = Array.from(el.childNodes)
      .filter((node) => node.nodeType === Node.TEXT_NODE)
      .reduce((total, node) => total + node.textContent.trim().length, 0);
    const structural = structuralTags.has(el.tagName);
    if (structural && directTextLength < 24) continue;
    const text = (el.innerText || el.textContent || '').trim().replace(/\s+/g, ' ');
    if (text.length < 24) continue;
    let depth = 0;
    let excluded = false;
    let positioned = false;
    const ancestors = [];
    for (let parent = el.parentElement; parent; parent = parent.parentElement) {
      if (excludedTags.has(parent.tagName)) excluded = true;
      const parentStyle = getComputedStyle(parent);
      if (['fixed', 'absolute', 'sticky'].includes(parentStyle.position)) positioned = true;
      const parentIndex = indexOf.get(parent);
      if (parentIndex !== undefined) ancestors.push(parentIndex);
      depth += 1;
    }
    if (['fixed', 'absolute', 'sticky'].includes(style.position)) positioned = true;
    const rects = [];
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      if (!node.textContent.trim()) continue;
      if (structural && node.parentElement !== el) continue;
      const range = document.createRange();
      range.selectNodeContents(node);
      for (const rect of range.getClientRects()) {
        if (rect.width > 0 && rect.height > 0) rects.push(rect);
      }
      range.detach();
    }
    if (!rects.length) continue;
    const left = Math.min(...rects.map((rect) => rect.left));
    const right = Math.max(...rects.map((rect) => rect.right));
    if (right - left < 80) continue;
    textBlocks.push({
      index: indexOf.get(el),
      parent_index: indexOf.get(el.parentElement) ?? -1,
      ancestor_indices: ancestors,
      depth,
      selector: nameOf(el),
      text: text.slice(0, 120),
      rect: {left, right, width: right - left},
      font_size: parseFloat(style.fontSize) || 0,
      excluded,
      positioned,
    });
  }
  const positionedChildren = [];
  for (const el of elements) {
    if (positionedChildren.length >= 100) break;
    const style = getComputedStyle(el);
    if (style.position !== 'absolute') continue;
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) continue;
    const hidden = style.display === 'none' || style.visibility === 'hidden' ||
      parseFloat(style.opacity || '1') === 0 || el.getAttribute('aria-hidden') === 'true';
    let clip = null;
    let clipStyle = null;
    for (let parent = el.parentElement; parent; parent = parent.parentElement) {
      const parentStyle = getComputedStyle(parent);
      if (isClip(parentStyle.overflowX) || isClip(parentStyle.overflowY)) {
        clip = parent;
        clipStyle = parentStyle;
        break;
      }
    }
    if (!clip) continue;
    const clipRect = clip.getBoundingClientRect();
    positionedChildren.push({
      index: indexOf.get(el),
      selector: nameOf(el),
      text: (el.innerText || el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 100),
      position: style.position,
      interactive: !!(el.matches('button,a,input,select,textarea,[role]') ||
        el.querySelector('button,a,input,select,textarea,[role]')),
      role: el.getAttribute('role') || '',
      rect: {left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom},
      clip_rect: {left: clipRect.left, right: clipRect.right, top: clipRect.top, bottom: clipRect.bottom},
      clip_selector: nameOf(clip),
      clip_index: indexOf.get(clip),
      hidden,
    });
  }
  const mergeLineRects = (rects) => {
    const lines = [];
    const sorted = rects.slice().sort((a, b) => (a.top - b.top) || (a.left - b.left));
    for (const rect of sorted) {
      let target = null;
      for (const line of lines) {
        const overlap = Math.min(line.bottom, rect.bottom) - Math.max(line.top, rect.top);
        const shorter = Math.min(line.bottom - line.top, rect.height);
        if (shorter > 0 && overlap > shorter / 2) { target = line; break; }
      }
      if (target) {
        const left = Math.min(target.left, rect.left);
        const right = Math.max(target.right, rect.right);
        target.left = left;
        target.right = right;
        target.top = Math.min(target.top, rect.top);
        target.bottom = Math.max(target.bottom, rect.bottom);
        target.width = right - left;
        target.height = target.bottom - target.top;
      } else {
        lines.push({left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom, width: rect.width, height: rect.height});
      }
    }
    return lines.sort((a, b) => (a.top - b.top) || (a.left - b.left));
  };
  const lineRectsOf = (el) => {
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    const rects = [];
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      if (!node.data || !node.data.trim()) continue;
      const range = document.createRange();
      range.selectNodeContents(node);
      for (const rect of Array.from(range.getClientRects())) {
        if (rect.width > 0 && rect.height > 0) rects.push(rect);
      }
      range.detach();
    }
    return mergeLineRects(rects);
  };
  const nonPhrasingTags = new Set(['DIV', 'P', 'SECTION', 'ARTICLE', 'MAIN', 'ASIDE', 'HEADER', 'FOOTER', 'NAV', 'UL', 'OL', 'LI', 'DL', 'DD', 'DT', 'TABLE', 'THEAD', 'TBODY', 'TR', 'TD', 'TH', 'FORM', 'BLOCKQUOTE', 'H1', 'H2', 'H3', 'H4', 'H5', 'H6']);
  const lastWordRectsOf = (el) => {
    const backwards = function*(node) {
      for (let child = node.lastChild; child; child = child.previousSibling) {
        if (child.nodeType === 3) yield child;
        else if (child.nodeType === 1) {
          const childStyle = getComputedStyle(child);
          if (childStyle.display !== 'none' && childStyle.visibility !== 'hidden') yield* backwards(child);
        }
      }
    };
    const space = (c) => c === '\u0085' || (c !== '\ufeff' && /\s/.test(c));
    const ink = (c) => !space(c) && c !== '\u00ad' && c !== '\u200b';
    const words = [];
    let end = null;
    let start = null;
    outer: for (const node of backwards(el)) {
      const data = node.data;
      for (let i = data.length - 1; i >= 0; i -= 1) {
        const c = data[i];
        if (space(c)) {
          if (end) {
            words.push([start, end]);
            end = start = null;
            if (words.length === 2) break outer;
          }
        } else if (ink(c)) {
          if (!end) end = [node, i + 1];
          start = [node, i];
        } else if (end) start = [node, i];
      }
    }
    if (end && words.length < 2) words.push([start, end]);
    if (words.length < 2) return null;
    const lowest = (pair) => {
      const range = document.createRange();
      range.setStart(pair[0][0], pair[0][1]);
      range.setEnd(pair[1][0], pair[1][1]);
      let best = null;
      for (const rect of range.getClientRects()) {
        if (rect.width >= 1 && rect.height >= 1 && (!best || rect.top >= best.top)) {
          best = {left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom, width: rect.width, height: rect.height};
        }
      }
      range.detach();
      return best;
    };
    const last = lowest(words[0]);
    const before = lowest(words[1]);
    return last && before ? [before, last] : null;
  };
  const lineBlocks = [];
  for (const el of Array.from(document.querySelectorAll('h1,h2,h3,h4,h5,h6,p,li,dd,blockquote,figcaption'))) {
    if (lineBlocks.length >= 150) break;
    const style = getComputedStyle(el);
    const rect = el.getBoundingClientRect();
    const hidden = style.display === 'none' || style.visibility === 'hidden' || rect.width <= 0 || rect.height <= 0;
    if (hidden) continue;
    const text = (el.innerText || el.textContent || '').trim().replace(/\s+/g, ' ');
    if (!text) continue;
    let clipped = false;
    for (let parent = el.parentElement, depth = 0; parent && depth < 4; parent = parent.parentElement, depth += 1) {
      const parentStyle = getComputedStyle(parent);
      if (isClip(parentStyle.overflowY)) clipped = true;
    }
    let hasNonPhrasing = false;
    let hasAtomicInline = false;
    let mixedFace = false;
    const baseFamily = style.fontFamily;
    const baseSize = style.fontSize;
    for (const child of Array.from(el.querySelectorAll('*'))) {
      const childStyle = getComputedStyle(child);
      if (nonPhrasingTags.has(child.tagName) || ['block', 'flow-root', 'flex', 'grid', 'table', 'list-item'].includes(childStyle.display)) hasNonPhrasing = true;
      if (child.matches('img,svg,canvas,video,input,button,select,textarea') || childStyle.display.startsWith('inline-')) hasAtomicInline = true;
      if ((child.textContent || '').trim() && (childStyle.fontFamily !== baseFamily || childStyle.fontSize !== baseSize)) mixedFace = true;
    }
    const lines = lineRectsOf(el);
    if (!lines.length) continue;
    lineBlocks.push({
      index: indexOf.get(el),
      selector: nameOf(el),
      tag: el.tagName.toLowerCase(),
      text,
      line_rects: lines,
      last_word_rects: lastWordRectsOf(el),
      white_space: style.whiteSpace,
      text_wrap: style.textWrap || '',
      text_wrap_style: style.textWrapStyle || '',
      has_break: !!el.querySelector('br'),
      has_non_phrasing: hasNonPhrasing,
      has_atomic_inline: hasAtomicInline,
      mixed_face: mixedFace,
      hidden,
      clipped,
    });
  }
  const rectData = (rect) => ({left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom, width: rect.width, height: rect.height});
  const textChars = (el) => String(el.textContent || '').split(/\s+/).filter(Boolean).join('').length;
  const isPaintedBox = (el) => {
    const style = getComputedStyle(el);
    const rect = el.getBoundingClientRect();
    return style.display !== 'none' && style.visibility !== 'hidden' && rect.width > 0 && rect.height > 0;
  };
  const linkListRail = (column) => {
    let total = textChars(column);
    if (!(total > 0)) return false;
    const links = Array.from(column.querySelectorAll('a'));
    const outer = links.filter((link) => !links.some((other) => other !== link && other.contains(link)));
    const shown = [];
    const hiddenLinks = [];
    for (const link of outer) {
      if (isPaintedBox(link)) shown.push(link);
      else hiddenLinks.push(link);
    }
    if (shown.length < 3) return false;
    for (const link of hiddenLinks) total -= textChars(link);
    const linkChars = shown.reduce((sum, link) => sum + textChars(link), 0);
    return total > 0 && linkChars >= 0.9 * total && linkChars / shown.length <= 40;
  };
  const directText = (el) => Array.from(el.childNodes)
    .filter((node) => node.nodeType === 3)
    .map((node) => node.data)
    .join('');
  const wrappedRail = (column) => {
    let current = column;
    for (let depth = 0; depth < 4; depth += 1) {
      const kids = Array.from(current.children);
      if (kids.length !== 1 || directText(current).trim()) return false;
      current = kids[0];
      const role = (current.getAttribute('role') || '').toLowerCase().split(/\s+/);
      if (current.tagName.toLowerCase() === 'nav' || role.includes('navigation')) return true;
    }
    return false;
  };
  const inClosedDetails = (el, within) => {
    let current = el;
    let inSummary = false;
    while (current) {
      const tag = current.tagName ? current.tagName.toLowerCase() : '';
      if (tag === 'summary') inSummary = true;
      else if (tag === 'details') {
        if (current !== el && !current.hasAttribute('open') && !inSummary) return true;
        inSummary = false;
      }
      if (current === within) break;
      current = current.parentElement;
    }
    return false;
  };
  const visibleBottomWithin = (el, rect, row) => {
    let bottom = rect.bottom;
    for (let parent = el.parentElement; parent; parent = parent.parentElement) {
      const style = getComputedStyle(parent);
      if (['hidden', 'clip', 'auto', 'scroll'].includes(style.overflowY) && style.display !== 'inline') {
        bottom = Math.min(bottom, parent.getBoundingClientRect().bottom);
      }
      if (parent === row) break;
    }
    return bottom;
  };
  const columnContentHeight = (column, columnRect) => {
    let contentBottom = columnRect.top;
    const lifted = [];
    const descendants = Array.from(column.querySelectorAll('*')).slice(0, 800);
    for (const descendant of descendants) {
      const style = getComputedStyle(descendant);
      const position = style.position;
      if (position === 'absolute' || position === 'fixed') {
        lifted.push(descendant);
        continue;
      }
      if (lifted.some((layer) => layer.contains(descendant))) continue;
      if (style.display === 'none' || style.visibility === 'hidden') continue;
      if (inClosedDetails(descendant, column)) continue;
      const rect = descendant.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) {
        contentBottom = Math.max(contentBottom, visibleBottomWithin(descendant, rect, column));
      }
    }
    return Math.max(0, contentBottom - columnRect.top);
  };
  const layoutColumns = [];
  for (const el of Array.from(document.body ? document.body.querySelectorAll('*') : [])) {
    if (layoutColumns.length >= 80) break;
    const style = getComputedStyle(el);
    if (!/(^|inline-)(grid|flex)$/.test(style.display)) continue;
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) continue;
    const columns = [];
    for (const child of Array.from(el.children).slice(0, 40)) {
      const childStyle = getComputedStyle(child);
      const childRect = child.getBoundingClientRect();
      columns.push({
        index: indexOf.get(child),
        selector: nameOf(child),
        tag: child.tagName.toLowerCase(),
        role: child.getAttribute('role') || '',
        position: childStyle.position,
        display: childStyle.display,
        rect: rectData(childRect),
        content_height: columnContentHeight(child, childRect),
        link_list_rail: linkListRail(child),
        wrapped_rail: wrappedRail(child),
      });
    }
    layoutColumns.push({
      index: indexOf.get(el),
      selector: nameOf(el),
      display: style.display,
      rect: rectData(rect),
      columns,
    });
  }
  return {
    viewport: {width: window.innerWidth, height: window.innerHeight, scroll_y: window.scrollY, scroll_x: window.scrollX},
    clip_paths: clipPaths,
    raster_candidates: rasterCandidates,
    line_blocks: lineBlocks,
    layout_columns: layoutColumns,
    overflow_candidates: overflow,
    text_blocks: textBlocks,
    positioned_children: positionedChildren,
  };
})()
"""


def _load_error_events(events):
    errors = []
    for msg in events:
        method = msg.get("method")
        params = msg.get("params") or {}
        if method == "Runtime.exceptionThrown":
            detail = params.get("exceptionDetails") or {}
            exc = detail.get("exception") or {}
            text = detail.get("text") or ""
            description = exc.get("description") or exc.get("value") or ""
            message = description if text in ("", "Uncaught") and description else (text or description or "uncaught exception")
            errors.append({
                "kind": "exception", "message": message,
                "url": detail.get("url") or "",
                "line": detail.get("lineNumber") or 0,
                "column": detail.get("columnNumber") or 0,
            })
        elif method == "Log.entryAdded":
            entry = params.get("entry") or {}
            source = entry.get("source")
            if entry.get("level") == "error" and source in ("javascript", "other"):
                errors.append({
                    "kind": "log", "message": entry.get("text") or "script error",
                    "url": entry.get("url") or "",
                    "line": entry.get("lineNumber") or 0,
                    "column": 0,
                })
    return errors


def _terminate_owned_tree(proc):
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=5)
        return
    try:
        proc.terminate()
        proc.wait(timeout=2)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _cleanup_owned_browser(proc, profile):
    """Kill only browser processes carrying this capture's unique profile.

    On Windows the chrome.exe launcher often exits after spawning the real
    browser process, so taskkill on the launcher PID is insufficient. The
    temp profile path is unique to this capture and never appears in the
    user's normal browser command lines.
    """
    _terminate_owned_tree(proc)
    if sys.platform == "win32":
        escaped = str(profile).replace("'", "''")
        command = (
            "Get-CimInstance Win32_Process | Where-Object {"
            "($_.Name -in 'chrome.exe','msedge.exe') -and "
            f"$_.CommandLine -like '*{escaped}*'"
            "} | ForEach-Object { Stop-Process -Id $_.ProcessId -Force "
            "-ErrorAction SilentlyContinue }")
        try:
            subprocess.run(["powershell", "-NoProfile", "-Command", command],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=8)
        except Exception:
            pass


def capture(url, timeout=10.0):
    """Capture a local rendered page. Raises RuntimeError with typed prefix
    when the optional browser/dependency lane is unavailable."""
    url = validate_local_target(url)
    browser = find_browser()
    if not browser:
        raise RuntimeError("browser_unavailable: Chromium/Chrome/Edge executable not found")
    try:
        websocket = _import_websocket()
    except ImportError as exc:
        raise RuntimeError("dependency_unavailable: websocket-client is required for --rendered") from exc

    port = _free_port()
    profile = tempfile.mkdtemp(prefix="design-lint-browser-")
    try:
        cmd = [
            browser, "--headless=new", "--disable-gpu", "--no-first-run",
            "--no-default-browser-check", "--disable-extensions",
            "--disable-background-networking", "--mute-audio",
            f"--remote-debugging-port={port}",
            f"--user-data-dir={profile}", "about:blank",
        ]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
        ws = None
        try:
            version_url = f"http://127.0.0.1:{port}/json/version"
            deadline = time.monotonic() + timeout
            version = None
            while time.monotonic() < deadline:
                # The Windows launcher may exit after spawning the browser;
                # liveness is the loopback CDP endpoint, not this PID.
                try:
                    version = _http_json(version_url, timeout=0.5)
                    break
                except Exception:
                    time.sleep(0.05)
            if not version:
                raise RuntimeError("browser_unavailable: CDP endpoint did not start")
            ws = websocket.create_connection(
                version["webSocketDebuggerUrl"], timeout=timeout,
                suppress_origin=True)
            cdp = _MiniCDP(ws)
            target = cdp.call("Target.createTarget", {"url": "about:blank"})
            attached = cdp.call("Target.attachToTarget", {
                "targetId": target["targetId"], "flatten": True})
            session = attached["sessionId"]
            for method in ("Runtime.enable", "Log.enable", "Page.enable"):
                cdp.call(method, {}, session)
            cdp.call("Emulation.setDeviceMetricsOverride", {
                "width": 1280, "height": 800,
                "deviceScaleFactor": 1, "mobile": False}, session)
            cdp.call("Page.navigate", {"url": url}, session)
            cdp.pump_until("Page.loadEventFired", time.monotonic() + timeout)
            result = cdp.call("Runtime.evaluate", {
                "expression": _SNAPSHOT_JS, "returnByValue": True}, session)
            snapshot = ((result.get("result") or {}).get("value")) or {}
            return {
                "url": url,
                "errors": _load_error_events(cdp.events),
                "clip_paths": snapshot.get("clip_paths") or [],
                "raster_candidates": snapshot.get("raster_candidates") or [],
                "line_blocks": snapshot.get("line_blocks") or [],
                "layout_columns": snapshot.get("layout_columns") or [],
                "overflow_candidates": snapshot.get("overflow_candidates") or [],
                "text_blocks": snapshot.get("text_blocks") or [],
                "positioned_children": snapshot.get("positioned_children") or [],
                "viewport": snapshot.get("viewport") or {},
            }
        finally:
            if ws is not None:
                try:
                    ws.close()
                except Exception:
                    pass
            _cleanup_owned_browser(proc, profile)
    finally:
        # Windows browser children can take a moment to release profile files
        # after Stop-Process succeeds. Retry briefly, then leave cleanup as
        # best-effort rather than masking the lint result.
        for _attempt in range(25):
            _shutil.rmtree(profile, ignore_errors=True)
            if not Path(profile).exists():
                break
            time.sleep(0.2)
