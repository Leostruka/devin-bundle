"""Text-occlusion DOM snapshot fragment.

Interpolated into RENDERED_SNAPSHOT_JS after the shared capture helpers are
defined. The browser-only elementFromPoint probe stays in capture; Python keeps
thresholding and report shaping pure.
"""

RENDERED_SNAPSHOT_OCCLUSION_JS = r"""
  const occlusionSkipTags = new Set(['script', 'style', 'noscript', 'template', 'title']);
  const occlusionDirectText = (el) => {
    let text = '';
    for (const node of Array.from(el.childNodes || [])) {
      if (node.nodeType === 3) text += node.textContent;
    }
    return text.trim();
  };
  const occlusionPainted = (el) => {
    for (let cur = el; cur && cur.nodeType === 1; cur = cur.parentElement) {
      const style = getComputedStyle(cur);
      const visibility = String(style.visibility || '').toLowerCase();
      if (style.display === 'none' || visibility === 'hidden' || visibility === 'collapse') return false;
      if ((parseFloat(style.opacity || '1') || 0) <= 0.05) return false;
      if (String(style.contentVisibility || '').toLowerCase() === 'hidden') return false;
    }
    return true;
  };
  const occlusionLayered = (el, includeSticky) => {
    for (let cur = el; cur && cur.nodeType === 1 && cur !== document.body; cur = cur.parentElement) {
      const position = String(getComputedStyle(cur).position || 'static');
      if (position === 'absolute' || position === 'fixed' || (includeSticky && position === 'sticky')) return true;
    }
    return false;
  };
  const occlusionPinned = (el) => {
    for (let cur = el; cur && cur.nodeType === 1 && cur !== document.body; cur = cur.parentElement) {
      const position = String(getComputedStyle(cur).position || 'static');
      if (position === 'fixed' || position === 'sticky') return true;
    }
    return false;
  };
  const occlusionMarqueeish = (el, style) => {
    if (el.tagName === 'MARQUEE') return true;
    const ident = `${el.getAttribute('class') || ''} ${el.getAttribute('id') || ''}`;
    if (/\b(marquee|ticker|scroller|carousel|conveyor)\b/i.test(ident)) return true;
    return /marquee|ticker|scroll/.test(String(style.animationName || '').toLowerCase());
  };
  const occlusionOpaqueBox = (style) => {
    if (cssAlpha(style.backgroundColor) > 0.6) return true;
    const sides = ['Top', 'Right', 'Bottom', 'Left'].filter((side) => {
      if ((parseFloat(style['border' + side + 'Width']) || 0) <= 0) return false;
      return cssAlpha(style['border' + side + 'Color']) > 0.3;
    });
    return sides.length >= 2;
  };
  const occlusionSrOnly = (el, style, rect) => {
    const overflowValues = [style.overflow, style.overflowX, style.overflowY].map((v) => String(v || '').toLowerCase());
    const clips = overflowValues.some((v) => v === 'hidden' || v === 'clip');
    const tiny = rect.width <= 2 && rect.height <= 2;
    if (String(style.position || '').toLowerCase() === 'absolute' && tiny && clips) return true;
    const clipPath = String(style.clipPath || style.webkitClipPath || '').replace(/\s+/g, '').toLowerCase();
    const clip = String(style.clip || '').replace(/\s+/g, '').toLowerCase();
    return /^inset\((?:50%|100%)/.test(clipPath) || /^rect\((?:0px?,?){3,4}\)/.test(clip);
  };
  const occlusionProbes = [];
  const occlusionStructures = [];
  const occlusionTexts = [];
  const vw = window.innerWidth || 1280;
  const vh = window.innerHeight || 800;
  for (const el of Array.from(document.body ? document.body.querySelectorAll('*') : [])) {
    if (occlusionTexts.length >= 250) break;
    const tag = el.tagName.toLowerCase();
    if (occlusionSkipTags.has(tag)) continue;
    const inSvg = !!el.closest('svg');
    if (inSvg && tag !== 'text') continue;
    const text = inSvg ? (el.textContent || '').trim() : occlusionDirectText(el);
    if (text.length < 2 || !occlusionPainted(el)) continue;
    const rect = el.getBoundingClientRect();
    if (rect.width < 6 || rect.height < 6 || rect.bottom <= 0 || rect.top >= vh) continue;
    occlusionTexts.push({el, rect, text, inSvg});
  }
  for (const victim of occlusionTexts) {
    if (occlusionProbes.length >= 100) break;
    const el = victim.el;
    const rect = victim.rect;
    const style = getComputedStyle(el);
    if (occlusionSrOnly(el, style, rect)) continue;
    const cols = Math.max(6, Math.min(30, Math.round(rect.width / 12)));
    const rows = Math.max(1, Math.min(4, Math.round(rect.height / 14)));
    let total = 0;
    let occluded = 0;
    let occluder = null;
    let occluderKind = '';
    for (let i = 0; i < cols; i += 1) {
      const x = rect.left + rect.width * ((i + 0.5) / cols);
      if (x < 1 || x > vw - 1) continue;
      for (let j = 0; j < rows; j += 1) {
        const y = rect.top + rect.height * ((j + 0.5) / rows);
        if (y < 1 || y > vh - 1) continue;
        total += 1;
        const top = document.elementFromPoint(x, y);
        if (!top || top === el || el.contains(top) || top.contains(el)) continue;
        const topStyle = getComputedStyle(top);
        const floatValue = String(topStyle.cssFloat || topStyle.float || 'none').toLowerCase();
        if (floatValue === 'left' || floatValue === 'right' || occlusionMarqueeish(top, topStyle) || occlusionPinned(top)) continue;
        const topTag = top.tagName.toLowerCase();
        if (['img', 'video', 'canvas', 'picture'].includes(topTag)) continue;
        const topHasText = occlusionDirectText(top).length > 0 || !!top.closest('svg');
        let kind = '';
        if (occlusionOpaqueBox(topStyle)) kind = 'box';
        else if (topHasText) kind = 'text';
        if (!kind) continue;
        occluded += 1;
        if (!occluder) {
          occluder = top;
          occluderKind = kind;
        }
      }
    }
    if (!total || !occluded || !occluder) continue;
    const victimSvg = el.closest('svg');
    const occluderSvg = occluder.closest('svg');
    occlusionProbes.push({
      victim_index: indexOf.get(el),
      victim_selector: nameOf(el),
      victim_text: victim.text.slice(0, 80),
      victim_rect: rectData(rect),
      occluder_index: indexOf.get(occluder),
      occluder_selector: nameOf(occluder),
      occluder_kind: occluderKind,
      sample_total: total,
      occluded_count: occluded,
      victim_layered: occlusionLayered(el, true),
      occluder_layered: occlusionLayered(occluder, true),
      same_svg: !!(victimSvg && occluderSvg && victimSvg === occluderSvg),
    });
  }
  const occlusionCards = [];
  for (const el of Array.from(document.body ? document.body.querySelectorAll('*') : [])) {
    if (occlusionCards.length >= 80) break;
    if (el.closest('svg') || !occlusionPainted(el) || occlusionPinned(el)) continue;
    const style = getComputedStyle(el);
    if (cssAlpha(style.backgroundColor) <= 0.7) continue;
    const image = String(style.backgroundImage || '');
    if (image && image !== 'none' && /(gradient|url)\(/i.test(image)) continue;
    const hasBorder = ['Top', 'Right', 'Bottom', 'Left'].some((side) => borderSideShows(el, side));
    if (!hasBorder && !visibleShadow(style.boxShadow)) continue;
    const rect = el.getBoundingClientRect();
    if (rect.width < 100 || rect.width > 0.8 * vw || rect.height < 60) continue;
    occlusionCards.push({el, rect});
  }
  for (const victim of occlusionTexts) {
    if (occlusionStructures.length >= 100) break;
    const style = getComputedStyle(victim.el);
    const fontSize = parseFloat(style.fontSize) || 16;
    if (fontSize < 40) continue;
    let lineHeight = parseFloat(style.lineHeight);
    if (!Number.isFinite(lineHeight)) lineHeight = fontSize * 1.2;
    const rect = victim.rect;
    const centerX = rect.left + rect.width / 2;
    for (const card of occlusionCards) {
      if (card.el === victim.el || victim.el.contains(card.el) || card.el.contains(victim.el)) continue;
      const ix = Math.max(0, Math.min(rect.right, card.rect.right) - Math.max(rect.left, card.rect.left));
      const iy = Math.max(0, Math.min(rect.bottom, card.rect.bottom) - Math.max(rect.top, card.rect.top));
      if (ix <= 0 || iy <= 0) continue;
      occlusionStructures.push({
        kind: 'headline-card',
        victim_index: indexOf.get(victim.el),
        victim_selector: nameOf(victim.el),
        victim_text: victim.text.slice(0, 80),
        overlap_x: ix,
        overlap_y: iy,
        line_height: lineHeight,
        victim_width: rect.width,
        center_inside_card: centerX >= card.rect.left && centerX <= card.rect.right,
        card_selector: nameOf(card.el),
      });
      break;
    }
  }
  for (const el of Array.from(document.body ? document.body.querySelectorAll('*') : [])) {
    if (occlusionStructures.length >= 160) break;
    if (el.closest('svg') || !occlusionPainted(el)) continue;
    const style = getComputedStyle(el);
    if (style.display !== 'inline' || cssAlpha(style.backgroundColor) <= 0.6) continue;
    const paddingVertical = (parseFloat(style.paddingTop) || 0) + (parseFloat(style.paddingBottom) || 0);
    if (paddingVertical < 12) continue;
    const rect = el.getBoundingClientRect();
    if (rect.width < 1 || rect.height < 1) continue;
    const fontSize = parseFloat(style.fontSize) || 16;
    let lineHeight = parseFloat(style.lineHeight);
    if (!Number.isFinite(lineHeight)) lineHeight = fontSize * 1.4;
    let overlapSelector = '';
    for (const other of Array.from(el.parentElement ? el.parentElement.children : [])) {
      if (other === el || el.contains(other) || other.contains(el)) continue;
      if (getComputedStyle(other).display === 'none') continue;
      const otherRect = other.getBoundingClientRect();
      const ix = Math.max(0, Math.min(rect.right, otherRect.right) - Math.max(rect.left, otherRect.left));
      const iy = Math.max(0, Math.min(rect.bottom, otherRect.bottom) - Math.max(rect.top, otherRect.top));
      if (ix > 4 && iy > 4 && (other.textContent || '').trim()) {
        overlapSelector = nameOf(other);
        break;
      }
    }
    occlusionStructures.push({
      kind: 'inline-leak',
      victim_index: indexOf.get(el),
      victim_selector: nameOf(el),
      victim_text: occlusionDirectText(el).slice(0, 80),
      rendered_width: rect.width,
      rendered_height: rect.height,
      line_height: lineHeight,
      padding_vertical: paddingVertical,
      overlap_selector: overlapSelector,
    });
  }
"""
