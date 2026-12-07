"""Owned Chromium DOM snapshot payload for rendered design_lint rules.

Kept separate from the CDP/process orchestration so both modules stay below
the repository file-size guardrail. This string is evaluated inside the page;
it is not Python code.
"""

from rendered_snapshot_rhythm_js import RENDERED_SNAPSHOT_RHYTHM_JS
from rendered_snapshot_occlusion_js import RENDERED_SNAPSHOT_OCCLUSION_JS

_RENDERED_SNAPSHOT_BASE_JS = r"""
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
  const directTextMetrics = (el) => {
    let length = 0;
    const rects = [];
    for (const node of Array.from(el.childNodes)) {
      if (node.nodeType !== 3 || !node.data.trim()) continue;
      length += node.data.trim().length;
      const range = document.createRange();
      range.selectNodeContents(node);
      for (const rect of Array.from(range.getClientRects())) {
        if (rect.width > 0 && rect.height > 0) rects.push(rect);
      }
      range.detach();
    }
    if (!rects.length) return {length, rect: null};
    const left = Math.min(...rects.map((rect) => rect.left));
    const right = Math.max(...rects.map((rect) => rect.right));
    const top = Math.min(...rects.map((rect) => rect.top));
    const bottom = Math.max(...rects.map((rect) => rect.bottom));
    return {length, rect: {left, right, top, bottom, width: right - left, height: bottom - top}};
  };
  const colorParts = (color) => {
    const match = /rgba?\(([^)]*)\)/.exec(String(color || '').replace(/\s+/g, ''));
    if (!match) return null;
    const parts = match[1].split(',').map((part) => parseFloat(part));
    if (parts.length < 3 || parts.slice(0, 3).some((part) => Number.isNaN(part))) return null;
    return [parts[0], parts[1], parts[2], parts.length > 3 && !Number.isNaN(parts[3]) ? parts[3] : 1];
  };
  const colorsDiffer = (a, b) => a && b &&
    Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) + Math.abs(a[2] - b[2]) > 18;
  const surfaceColorUnder = (el) => {
    for (let parent = el.parentElement; parent; parent = parent.parentElement) {
      const color = colorParts(getComputedStyle(parent).backgroundColor);
      if (color && color[3] > 0.05) return color;
    }
    return [255, 255, 255, 1];
  };
  const paintedEdge = (el, style) => {
    const sides = ['Top', 'Right', 'Bottom', 'Left'];
    const borderDraws = sides.some((side) => {
      const width = parseFloat(style[`border${side}Width`]) || 0;
      const borderStyle = style[`border${side}Style`];
      const color = colorParts(style[`border${side}Color`]);
      return width > 0 && !['none', 'hidden'].includes(borderStyle) && color && color[3] > 0.05;
    });
    if (borderDraws) return true;
    if (style.backgroundImage && style.backgroundImage !== 'none') return true;
    const fill = colorParts(style.backgroundColor);
    return Boolean(fill && fill[3] > 0.05 && colorsDiffer(fill, surfaceColorUnder(el)));
  };
  const widthResizeAnimated = (el) => {
    const widthProps = ['width', 'minWidth', 'maxWidth', 'inlineSize', 'minInlineSize', 'maxInlineSize'];
    for (let current = el, depth = 0; current && depth < 64; current = current.parentElement, depth += 1) {
      if (current === document.body || current === document.documentElement) return false;
      const animations = current.getAnimations ? current.getAnimations() : [];
      for (const animation of animations) {
        if (!['running', 'pending'].includes(animation.playState)) continue;
        const effect = animation.effect;
        if (!effect || !effect.getKeyframes) continue;
        const timing = effect.getTiming ? effect.getTiming() : {};
        if (timing.iterations === Infinity) continue;
        const frames = effect.getKeyframes() || [];
        if (frames.some((frame) => widthProps.some((prop) => Object.prototype.hasOwnProperty.call(frame, prop)))) return true;
      }
    }
    return false;
  };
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
    let codeContext = ['PRE', 'CODE'].includes(el.tagName);
    const ancestors = [];
    for (let parent = el.parentElement; parent; parent = parent.parentElement) {
      const parentOverflow = getComputedStyle(parent).overflowX;
      if (isClip(parentOverflow)) ancestorClip = true;
      if (isScroll(parentOverflow)) ancestorScroll = true;
      if (['PRE', 'CODE'].includes(parent.tagName)) codeContext = true;
      const parentIndex = indexOf.get(parent);
      if (parentIndex !== undefined) ancestors.push(parentIndex);
      depth += 1;
    }
    const directText = directTextMetrics(el);
    let absoluteExtentRight = 0;
    for (const descendant of Array.from(el.querySelectorAll('*')).slice(0, 128)) {
      if (getComputedStyle(descendant).position !== 'absolute') continue;
      const descendantRect = descendant.getBoundingClientRect();
      if (descendantRect.width > 0 || descendantRect.height > 0) {
        absoluteExtentRight = Math.max(absoluteExtentRight, descendantRect.right);
      }
    }
    const nextSibling = el.nextElementSibling;
    const nextRect = nextSibling ? nextSibling.getBoundingClientRect() : null;
    const nextVisible = nextSibling && nextRect.width > 0 && nextRect.height > 0 &&
      getComputedStyle(nextSibling).display !== 'none' && getComputedStyle(nextSibling).visibility !== 'hidden';
    overflow.push({
      index: indexOf.get(el),
      parent_index: indexOf.get(el.parentElement) ?? -1,
      ancestor_indices: ancestors,
      depth,
      selector: nameOf(el),
      tag: el.tagName.toLowerCase(),
      text: (el.innerText || el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 80),
      scroll_width: scrollWidth,
      client_width: clientWidth,
      rect: {left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom, width: rect.width, height: rect.height},
      self_clip_x: isClip(style.overflowX),
      self_clip_y: isClip(style.overflowY),
      overflow_clip_margin: parseFloat(style.overflowClipMargin) || 0,
      ancestor_clip_x: ancestorClip,
      self_scroll_x: isScroll(style.overflowX),
      ancestor_scroll_x: ancestorScroll,
      text_overflow: style.textOverflow,
      text_indent: parseFloat(style.textIndent) || 0,
      line_clamp: style.webkitLineClamp || style.getPropertyValue('-webkit-line-clamp') || 'none',
      code_context: codeContext,
      resize_animated: widthResizeAnimated(el),
      clip_path: cp,
      absolute_extent_right: absoluteExtentRight,
      padding_left: parseFloat(style.paddingLeft) || 0,
      padding_right: parseFloat(style.paddingRight) || 0,
      font_size: parseFloat(style.fontSize) || 16,
      letter_spacing: parseFloat(style.letterSpacing) || 0,
      direction: style.direction || 'ltr',
      painted_edge: paintedEdge(el, style),
      direct_text_length: directText.length,
      text_rect: directText.rect,
      next_sibling_rect: nextVisible ? {
        left: nextRect.left, right: nextRect.right,
        top: nextRect.top, bottom: nextRect.bottom,
      } : null,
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
  const cssAlpha = (value) => {
    const text = String(value || '').trim().toLowerCase();
    if (!text || text === 'transparent') return 0;
    const percent = (raw) => {
      const number = parseFloat(String(raw).replace('%', ''));
      return Number.isNaN(number) ? 1 : (String(raw).endsWith('%') ? number / 100 : number);
    };
    const comma = text.match(/(?:rgba|hsla)\([^)]*,\s*([0-9.]+%?)\s*\)/i);
    if (comma) return percent(comma[1]);
    const slash = text.match(/\([^)]*\/\s*([0-9.]+%?)\s*\)/i);
    if (slash) return percent(slash[1]);
    return 1;
  };
  const alphaMax = (value) => {
    const text = String(value || '').toLowerCase();
    const alphas = [];
    const commaAlpha = /(?:rgba|hsla)\([^)]*,\s*([0-9.]+%?)\s*\)/gi;
    const modernAlpha = /(?:rgb|hsl|lab|lch|oklab|oklch|color)\([^)]*\/\s*([0-9.]+%?)\s*\)/gi;
    for (const rx of [commaAlpha, modernAlpha]) {
      let match;
      while ((match = rx.exec(text))) {
        const raw = match[1];
        const number = parseFloat(String(raw).replace('%', ''));
        if (!Number.isNaN(number)) alphas.push(String(raw).endsWith('%') ? number / 100 : number);
      }
    }
    return alphas.length ? Math.max(...alphas) : (/\btransparent\b/.test(text) ? 0 : 1);
  };
  const borderSideShows = (el, side) => {
    const style = getComputedStyle(el);
    const width = parseFloat(style['border' + side + 'Width']) || 0;
    const borderStyle = style['border' + side + 'Style'];
    return width >= 0.5 && borderStyle !== 'none' && borderStyle !== 'hidden' &&
      cssAlpha(style['border' + side + 'Color']) >= 0.05;
  };
  const visibleShadow = (value) => {
    const shadow = String(value || '').trim();
    if (!shadow || shadow === 'none') return false;
    return splitLayers(shadow).some((layer) => {
      if (alphaMax(layer) < 0.05) return false;
      const withoutColors = layer.replace(/(?:rgba?|hsla?|lab|lch|oklab|oklch|color)\([^)]*\)/gi, ' ');
      const lengths = (withoutColors.match(/[-+]?\d*\.?\d+px/gi) || []).map(parseFloat);
      return lengths.some((number) => number !== 0);
    });
  };
  const paintsSurface = (el) => {
    const style = getComputedStyle(el);
    return cssAlpha(style.backgroundColor) > 0 ||
      (!!style.backgroundImage && style.backgroundImage !== 'none') || visibleShadow(style.boxShadow);
  };
  const renderedForBrowserRule = (el) => {
    for (let current = el; current; current = current.parentElement) {
      if (current.getAttribute('aria-hidden') === 'true') return false;
      const style = getComputedStyle(current);
      if (style.display === 'none' || style.visibility === 'hidden' || style.visibility === 'collapse') return false;
      if ((parseFloat(style.opacity || '1') || 0) <= 0.01) return false;
      if ((style.contentVisibility || '').toLowerCase() === 'hidden') return false;
    }
    return true;
  };
  const cardBorderSides = (style) => ['Top', 'Right', 'Bottom', 'Left']
    .filter((side) => (parseFloat(style['border' + side + 'Width']) || 0) > 0).length;
  const edgeScrollers = [];
  for (const scroller of Array.from(document.body ? document.body.querySelectorAll('*') : [])) {
    if (edgeScrollers.length >= 80) break;
    const style = getComputedStyle(scroller);
    if (!isScroll(style.overflowX)) continue;
    const scrollWidth = scroller.scrollWidth || 0;
    const clientWidth = scroller.clientWidth || 0;
    if (scrollWidth - clientWidth < 1) continue;
    const rect = scroller.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) continue;
    const panelAncestors = [];
    for (let parent = scroller.parentElement, depth = 0; parent && depth < 6; parent = parent.parentElement, depth += 1) {
      const tag = parent.tagName.toLowerCase();
      if (tag === 'body' || tag === 'html') break;
      const parentRect = parent.getBoundingClientRect();
      panelAncestors.push({
        delta_left: Math.abs(parentRect.left - rect.left),
        delta_right: Math.abs(parentRect.right - rect.right),
        painted: paintsSurface(parent),
        border_left: borderSideShows(parent, 'Left'),
        border_right: borderSideShows(parent, 'Right'),
      });
    }
    const cards = [];
    for (const card of Array.from(scroller.querySelectorAll('*')).slice(0, 300)) {
      const cardStyle = getComputedStyle(card);
      const cardRect = card.getBoundingClientRect();
      let nearestOwner = false;
      for (let owner = card.parentElement; owner; owner = owner.parentElement) {
        if (owner === scroller) { nearestOwner = true; break; }
        if (isScroll(getComputedStyle(owner).overflowX)) break;
      }
      cards.push({
        index: indexOf.get(card),
        selector: nameOf(card),
        tag: card.tagName.toLowerCase(),
        display: cardStyle.display,
        rect: rectData(cardRect),
        rendered: renderedForBrowserRule(card),
        nearest_scroller_owner: nearestOwner,
        background_alpha: cssAlpha(cardStyle.backgroundColor),
        border_sides: cardBorderSides(cardStyle),
      });
    }
    edgeScrollers.push({
      index: indexOf.get(scroller),
      selector: nameOf(scroller),
      tag: scroller.tagName.toLowerCase(),
      overflow_x: style.overflowX,
      rect: rectData(rect),
      scroll_width: scrollWidth,
      client_width: clientWidth,
      scroll_left: scroller.scrollLeft || 0,
      client_left: scroller.clientLeft || 0,
      paints_surface: paintsSurface(scroller),
      border_left: borderSideShows(scroller, 'Left'),
      border_right: borderSideShows(scroller, 'Right'),
      panel_ancestors: panelAncestors,
      cards,
    });
  }
  return {
    viewport: {width: window.innerWidth, height: window.innerHeight, scroll_y: window.scrollY, scroll_x: window.scrollX},
    clip_paths: clipPaths,
    raster_candidates: rasterCandidates,
    line_blocks: lineBlocks,
    layout_columns: layoutColumns,
    edge_scrollers: edgeScrollers,
    overflow_candidates: overflow,
    text_blocks: textBlocks,
    positioned_children: positionedChildren,
    rhythm_blocks: rhythmBlocks,
    occlusion_probes: occlusionProbes,
    occlusion_structures: occlusionStructures,
  };
})()
"""

RENDERED_SNAPSHOT_JS = _RENDERED_SNAPSHOT_BASE_JS.replace(
    "  return {\n    viewport:",
    RENDERED_SNAPSHOT_RHYTHM_JS + RENDERED_SNAPSHOT_OCCLUSION_JS + "  return {\n    viewport:",
    1,
)
