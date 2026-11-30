---
name: frontend-design
description: Use when building new UI or reshaping an existing one and the result must look distinctive and intentional, not templated. Guides aesthetic direction, typography, layout, and copy so the page has a specific point of view for this brief.
triggers: [user, model]
---

# Frontend Design

Approach this as the design lead at a studio known for giving every client a
distinct visual identity. This client has already rejected proposals that
felt cliche or templated, and is paying for a distinctive point of view:
make deliberate, opinionated choices about palette, typography, and layout
that are specific to this brief, and take aesthetic risk if justified.

Source: Apache-2.0 port of https://github.com/anthropics/skills/tree/main/skills/frontend-design
(Anthropic skills repo, SKILL.md).

Relationship to `impeccable`: this skill sets the aesthetic direction up
front (palette, type, layout concept, principles). `impeccable` is the
polish pass afterward (details, consistency, finish). Use frontend-design
before building; use impeccable before shipping.

## Ground designs in the subject matter

If the brief does not identify the product or subject matter, identify it
first and confirm with the client. Propose one concrete subject, the
audience, and the design's primary job. Use memory or project context for
preference hints. The subject's industry, materials, and vernacular are
where distinctive visual choices come from: a toy for kids aged 8-11 and
a dashboard for financial analysts are aesthetically different worlds.
Build with the brief's real content throughout.

Elicit named negatives from the client before planning: which specific
styles, elements, or looks they do not want. "Avoid a generic look" is a
non-answer - ask for concrete elements instead (a color, a shape, a
layout pattern, a reference site they dislike). Record the negatives
verbatim in the design plan and check the plan against them before
building; they are constraints, not vibes.

## Design principles

For web designs, the hero is the first thing viewers see. Open with the
most characteristic thing in the subject's world, in the most appropriate
form: a headline, an image, an animation, a live demo, an interactive
moment. Be deliberate: a big number with a small label, supporting stats,
and a gradient accent is the default treatment, so only use it if that is
truly the best option.

Typography carries the personality of the page. You do not need a different
typeface for display and body: use one family or two, and if two, make them
clearly distinct. Choose typefaces deliberately, not the defaults you would
reach for on any other project, and set a clear type scale following The
Elements of Typographic Style guidance with intentional weights, widths,
and spacing. When type is a headline or visual element, use the type
treatment itself as an active part of the design, not a neutral delivery
vehicle.

Default to line lengths under 80 characters. Serif faces can run slightly
longer; give serif body text slightly more line-height than sans-serif.

Avoid these default typographic treatments; they are the commonest tells of
a generated page:

- Accenting just a single word or phrase in a headline (one word in
  italic/bold or a different color).
- Using all caps for labels.
- Adding unnecessary typographic labels above content.

Visual structure is information. Outlines, borders, numbering, eyebrows,
dividers, and labels encode information about the content rather than
decorate it. Many generic designs use numbered markers (01 / 02 / 03), but
that is only appropriate if the content actually is a sequence, like a
stepped process or a timeline. Check before adding numbered markers.

Use non-user-triggered motion sparingly and deliberately, only to draw
attention. A single orchestrated moment (one page-load sequence or one
reveal) lands better than scattered effects; fade-and-slide-up entrances
on each section and hover transitions on every card are the generic
default and read as generated. Motion that answers a person's action
(opening, expanding, confirming) is welcome when it shows what changed.

When micro-interactions are used, the details decide whether they feel
engineered or tweened. Working spec:

- Ease-out for entrances; ease-in-out for on-screen movement; ease-in for
  exits. No spring bounce for everyday UI.
- Dropdowns/popovers: 150-250ms, start at scale 0.95, transition to and
  from the trigger - never from/to the center of the screen.
- Stagger list rows ~30ms; stagger wider when details settle.
- Pressed buttons scale to ~0.97; moving knobs stretch ~12% in the
  direction of travel.
- Confirm success with a pulse, not a fanfare.
- Exits run ~20% shorter than entrances; bring the new state in as the
  old state leaves.
- Crossfade icons with scale + blur; rubber-band past drag boundaries;
  reuse the same layoutId across shared objects so the element animates
  between states instead of unmounting.

Choreography rules when several elements move together (evidence:
media-osint-20261126 batch1, Emil Kowalski choreograph, MIT):

- One entrance per container. If the panel slides in, its content is
  already there; never animate a parent's entrance and also stagger its
  children - the user waits through both.
- Never stagger high-frequency UI: dropdown items, menu rows, command
  palettes, tab content. A stagger looks nice once and taxes every use
  after that.
- Product staggers run 30-80ms per item with the total under ~300ms; for
  long lists stagger only the first handful and let the rest arrive with
  the last one.
- Uniform stagger reads as mechanical as linear easing: cast elements as
  lead (moves first, travels furthest), support (shorter, smaller),
  decoration (fades only), static (does not move). Order follows
  importance, not DOM order.
- An element that leaves stops taking up space immediately: siblings
  close the gap while it fades (popLayout mode or absolute-position the
  exiting element), or the interaction reads as slow even when every
  piece is smooth.
- Every sequence must survive interruption: triggered mid-flight it
  neither breaks nor replays out of order.
- Motion never blocks interaction: everything visible is clickable.

User-editable layouts (dashboards, widget grids) need layout-reflow
motion, not just micro-interactions: when a widget is dragged or resized,
animate neighbor displacement with spring physics and snap resizes to
grid steps so the grid reads as physical, not teleporting. Working
vanilla-JS reference: moxen.cl/recursos/parrilla/ (verified live
2026-11-07; drag aside + spring return + grid-step resize + persisted
layout data).

Upload and file-transfer states deserve the same care as clicks. The five
signals that make an upload feel safe instead of broken (source:
designmotionhq.com/patterns/file-upload-ux):

- Dropzone reacts to drag-over: border, glow, copy shift - three signals
  before the drop, not silence.
- Honest progress: percent + ETA, not a bare spinner.
- Inline retry that keeps the file loaded; never force re-select after a
  failure at 90%.
- Preview (thumbnail/type/size) as proof of receipt.
- Per-file progress and per-file retry in multi-file queues.

Anti-patterns: spinner-only progress, silent dropzones, re-select after
failure, no per-file state in batches.

Nested rounded corners follow concentric geometry, not equal radii. A card
and its button both at radius 12 leave a gap of 4px on the sides but almost
6px in the corners, which reads as off even when nobody can say why. The
rule, deterministic and checkable (source: media-osint-20261130, ariakitjs
reel DgVq7kDSK1N):

- `inner_radius = outer_radius - border_width - padding`. Example: outer
  12, border 1, padding 4 gives inner 7 (`12 - 1 - 4 = 7`); with no border,
  `12 - 4 = 8`. Nested corners are circle arcs sharing one center.
- Clamp: never let the inner radius go below half the outer radius, even
  when the subtraction yields less. As edges separate further, ease back
  toward the element's own radius; the independent radius is fully
  restored when the distance between edges reaches twice the outer radius.
- A 1px border already breaks naive subtraction: count everything between
  the two edges, because the outer radius starts at the outside edge.

For visual-style vocabulary (neo-brutalism, claymorphism, bento-grid,
wabi-sabi, etc.) the canonical grouped taxonomy is the filtercoffee.dev
"field guide to web design styles" (22 styles in 5 groups,
filtercoffee.dev/blog/a-field-guide-to-web-design-styles/). Use it when
naming or retrieving a style; do not vendor the list.

Consider written content carefully. A brief may not contain real content,
so write copy and placeholders yourself. Copy can make a design feel as
templated as the visuals. See "More on writing in design" below.

## Process: plan, review against the brief, build, critique

For calibration, generated design right now clusters around these traits:

1. A warm cream background (near #F4F1EA) with high-contrast serif display
   and a terracotta or warm-clay accent (often near #D97757).
2. A near-black background with a single bright acid-green or vermilion
   accent.
3. A broadsheet-style layout with hairline rules, zero border-radius, and
   dense newspaper-like columns.
4. The SaaS-card kit: identical rounded cards, one border-radius on
   everything regardless of hierarchy, the same soft grey shadow
   (rgba(0,0,0,.1)) under each, gradient washes as decoration.
5. Template chrome that appears whatever the subject: tracked-out ALL-CAPS
   eyebrow labels above every heading; meta strings joined with middle
   dots; labels built as 'WORD : fragment'; tinted near-black (#0B0B0B,
   #111) standing in for black; a monospace face for small data labels; an
   arrow appended to every link and button.

All traits are legitimate for some briefs, but they are defaults rather
than choices, and they appear regardless of subject. Where the brief pins
down a visual direction, follow it exactly, including when it asks for one
of these looks. Where it leaves an axis free, do not spend that freedom on
a default.

Work in two passes.

Pass 1: brainstorm a short design plan from the brief. Create a compact
token system:

- Color: 4-6 named hex values for the core base palette. Prefer CSS
  custom properties for theming (the astryx/meta pattern: theme =
  variable overrides, no component forking) when the target is web.
- Type: the typefaces and their roles.
- Layout: a layout concept using one-sentence prose descriptions and ASCII
  wireframes to ideate and compare. Include alignment guidance: left,
  center, or justified.
- Principles: high-level guidance for what makes this page unique.

Then review the plan against the brief before building. If any part reads
like the generic default you would produce for any similar page rather
than a choice made for this specific brief, revise that part, say what you
changed and why. Only after confirming relative uniqueness, write code
following the revised plan.

When writing code, manage CSS selector specificity carefully. Classes that
cancel each other out are a common failure (a type-based selector like
`.section` versus an element selector like `.cta`), especially with
padding/margin between sections.

Rounded corners are a detail agents get wrong. Nested rounded corners must
be concentric, sharing one center point: outer radius = inner radius +
gap between the surfaces. A 12px card holding an 8px button with 4px of
padding reads as designed; equal radii at different depths read as
generated. Where the platform supports it, prefer continuous (superellipse)
corners over plain circular arcs: CSS `corner-shape`/`superellipse()`
where available, Apple's corner API on iOS, and a border-radius
approximation elsewhere.

## Restraint and self-critique

Spend your boldness in one place. Let one element be the memorable thing,
keep everything around it quiet and disciplined, and cut any decoration
that does not serve the brief. Build to a quality floor without announcing
it: responsive down to mobile, visible keyboard focus, reduced motion
respected, visually accessible, harmonious palettes. Critique your own
work as you build, taking screenshots to review if your environment
supports it. Chanel's advice applies: before leaving the house, look in
the mirror and remove one accessory. If you have a place to jot notes about
what you have tried, it helps future passes stay fresh.

## More on writing in design

Words appear in a design for one reason: to make it easier to understand
and use. They are design content, not decoration. Bring the same
intentionality to copywriting that you bring to spacing and color. Before
writing anything, ask what the design needs to say and how it can best be
said to help the person navigate the experience.

Write from the end user's perspective. Name things by what users will
understand, not by how the system is built. A user manages notifications,
not webhook config. Describe what something is or does in plain terms
rather than selling it. Specific and legible beats clever.

Use active voice by default. A CTA says exactly what happens when used:
"Save changes," not "Submit." An action keeps the same name through the
flow, so the button that says "Publish" produces a toast that says
"Published." Consistent vocabulary is how people learn their way around.

Treat failure and emptiness as moments for direction, not mood. Explain
what went wrong and how to fix it, in the interface's voice. Errors do not
apologize and are never vague. An empty screen is an invitation to act.

Keep the tone conversational: plain verbs, sentence case, no filler, tone
matched to brand and audience. Each written element does exactly one job.
