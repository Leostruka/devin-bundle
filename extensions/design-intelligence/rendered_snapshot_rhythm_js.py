"""Heading-rhythm DOM snapshot fragment.

This JavaScript fragment is interpolated into RENDERED_SNAPSHOT_JS after the
shared geometry/paint helpers are defined. Keeping it separate preserves the
repository file-size guardrail while the capture remains one browser round trip.
"""

RENDERED_SNAPSHOT_RHYTHM_JS = r"""
  const rhythmSplitLayers = (value) => {
    const out = [];
    let depth = 0;
    let current = '';
    for (const ch of String(value || '')) {
      if (ch === '(') depth += 1;
      if (ch === ')') depth = Math.max(0, depth - 1);
      if (ch === ',' && depth === 0) {
        out.push(current.trim());
        current = '';
      } else {
        current += ch;
      }
    }
    out.push(current.trim());
    return out;
  };
  const rhythmImageBand = (style) => {
    const image = String(style.backgroundImage || '');
    if (!image || image === 'none') return false;
    if (String(style.backgroundClip || '').includes('text') || String(style.webkitBackgroundClip || '').includes('text')) return false;
    const images = rhythmSplitLayers(image);
    const sizes = rhythmSplitLayers(style.backgroundSize);
    const repeats = rhythmSplitLayers(style.backgroundRepeat);
    return images.some((img, index) => {
      if (!img || img === 'none') return false;
      const size = String(sizes[index] || sizes[sizes.length - 1] || 'auto').toLowerCase();
      const repeat = String(repeats[index] || repeats[repeats.length - 1] || 'repeat').toLowerCase();
      if (size === 'cover') return true;
      if (img.includes('gradient(') && ['auto', 'auto auto', '100% 100%'].includes(size)) return true;
      return repeat === 'repeat' || repeat === 'repeat repeat';
    });
  };
  const rhythmPaintsEdge = (el, style, side) => {
    if (style.display === 'contents') return false;
    return cssAlpha(style.backgroundColor) > 0.05 || rhythmImageBand(style) ||
      borderSideShows(el, side) || visibleShadow(style.boxShadow);
  };
  const rhythmShadowLaysOut = (el) => {
    const style = getComputedStyle(el);
    const rect = el.getBoundingClientRect();
    return style.display !== 'none' && style.position !== 'absolute' && style.position !== 'fixed' &&
      rect.width >= 1 && rect.height >= 1;
  };
  const rhythmShadowEmptyBox = (el, depth) => {
    const tag = el.tagName ? el.tagName.toLowerCase() : '';
    const style = getComputedStyle(el);
    if ((el.textContent || '').trim() || tag === 'hr' || parseFloat(style.borderTopWidth) > 0 ||
        ['img', 'picture', 'video', 'canvas', 'svg', 'iframe', 'input', 'textarea', 'select', 'button', 'meter', 'progress'].includes(tag)) {
      return false;
    }
    if (rhythmShadowContent(el, depth)) return false;
    const kids = Array.from(el.children).filter(rhythmShadowLaysOut);
    return kids.length === 0 || (depth > 0 && kids.every((kid) => rhythmShadowEmptyBox(kid, depth - 1)));
  };
  const rhythmShadowContent = (host, depth) => {
    const root = host.shadowRoot;
    if (!root) return false;
    return Array.from(root.children).some((kid) => {
      const tag = kid.tagName ? kid.tagName.toLowerCase() : '';
      if (!rhythmShadowLaysOut(kid) || ['style', 'script', 'noscript', 'template'].includes(tag)) return false;
      return !!(kid.textContent || '').trim() || !rhythmShadowEmptyBox(kid, depth);
    });
  };
  const rhythmBlocks = [];
  const rhythmColorScheme = document.documentElement ? getComputedStyle(document.documentElement).colorScheme : '';
  const rhythmRoots = document.body ? [document.body, ...Array.from(document.body.querySelectorAll('*')).slice(0, 1199)] : [];
  for (const el of rhythmRoots) {
    if (rhythmBlocks.length >= 1200) break;
    const style = getComputedStyle(el);
    const rect = el.getBoundingClientRect();
    const tag = el.tagName.toLowerCase();
    const text = (el.textContent || '').trim().replace(/\s+/g, ' ');
    const directText = Array.from(el.childNodes)
      .filter((node) => node.nodeType === 3)
      .map((node) => node.textContent)
      .join('').trim().replace(/\s+/g, ' ');
    let lines = [];
    if (directText.length >= 2 && directText.length <= 1200 && rect.width > 0 && rect.height > 0 &&
        !['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'SVG', 'CANVAS'].includes(el.tagName)) {
      lines = lineRectsOf(el).slice(0, 12);
    }
    const oneLine = lines.length > 0 && lines.every((line) => Math.abs(line.top - lines[0].top) <= 2);
    const mediaSelf = ['img', 'picture', 'video', 'canvas', 'svg', 'iframe'].includes(tag);
    const controlSelf = ['input', 'textarea', 'select', 'button', 'meter', 'progress'].includes(tag);
    const descendantMedia = el.querySelector('img,picture,video,canvas,svg,iframe');
    const descendantControl = el.querySelector('input,textarea,select,button,meter,progress');
    let clippedOut = false;
    for (let parent = el.parentElement; parent; parent = parent.parentElement) {
      const parentStyle = getComputedStyle(parent);
      if (!isClip(parentStyle.overflowX) && !isClip(parentStyle.overflowY)) continue;
      const parentRect = parent.getBoundingClientRect();
      if (rect.right <= parentRect.left + 1 || rect.left >= parentRect.right - 1 ||
          rect.bottom <= parentRect.top + 1 || rect.top >= parentRect.bottom - 1) {
        clippedOut = true;
        break;
      }
    }
    let inlineFollowingTextLen = 0;
    let inlineFollowingTextOverlap = false;
    if (style.display === 'inline') {
      let textNode = el.nextSibling;
      while (textNode && textNode.nodeType === 3 && !textNode.textContent.trim()) {
        textNode = textNode.nextSibling;
      }
      if (textNode && textNode.nodeType === 3) {
        inlineFollowingTextLen = textNode.textContent.trim().replace(/\s+/g, ' ').length;
        if (inlineFollowingTextLen > 0) {
          const range = document.createRange();
          range.selectNodeContents(textNode);
          const first = range.getClientRects()[0];
          inlineFollowingTextOverlap = !!first && first.top < rect.bottom;
          range.detach();
        }
      }
    }
    rhythmBlocks.push({
      index: indexOf.get(el),
      parent_index: indexOf.get(el.parentElement) ?? null,
      previous_index: indexOf.get(el.previousElementSibling) ?? null,
      next_index: indexOf.get(el.nextElementSibling) ?? null,
      tag,
      role: el.getAttribute('role') || '',
      class_name: el.getAttribute('class') || '',
      display: style.display,
      position: style.position,
      visibility: style.visibility,
      opacity: parseFloat(style.opacity || '1') || 0,
      rendered: renderedForBrowserRule(el),
      clipped_out: clippedOut,
      inline_following_text_len: inlineFollowingTextLen,
      inline_following_text_overlap: inlineFollowingTextOverlap,
      rect: rectData(rect),
      text: text.slice(0, 240),
      text_len: text.length,
      direct_text: directText.slice(0, 160),
      direct_text_len: directText.length,
      font_size: parseFloat(style.fontSize) || 16,
      letter_spacing: parseFloat(style.letterSpacing) || 0,
      text_transform: style.textTransform || 'none',
      color_scheme: rhythmColorScheme,
      background_color: style.backgroundColor,
      font_weight: parseFloat(style.fontWeight) || 400,
      font_style: style.fontStyle || 'normal',
      color: style.color,
      line_count: lines.length,
      one_line: oneLine,
      padding_top: parseFloat(style.paddingTop) || 0,
      padding_bottom: parseFloat(style.paddingBottom) || 0,
      border_top_width: parseFloat(style.borderTopWidth) || 0,
      border_right_width: parseFloat(style.borderRightWidth) || 0,
      border_bottom_width: parseFloat(style.borderBottomWidth) || 0,
      border_left_width: parseFloat(style.borderLeftWidth) || 0,
      edge_border_top: borderSideShows(el, 'Top'),
      edge_border_bottom: borderSideShows(el, 'Bottom'),
      edge_image_band: rhythmImageBand(style),
      edge_shadow: visibleShadow(style.boxShadow),
      paints_top: rhythmPaintsEdge(el, style, 'Top'),
      paints_bottom: rhythmPaintsEdge(el, style, 'Bottom'),
      media_self: mediaSelf,
      has_media: mediaSelf || !!descendantMedia,
      has_control: controlSelf || !!descendantControl,
      shadow_content: rhythmShadowContent(el, 4),
    });
  }
"""
