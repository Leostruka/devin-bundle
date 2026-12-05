---
name: fluid-design
description: Use when designing or reshaping a product experience that must feel fully fluid - persistent elements with personality, purpose-driven transformations, cosmetic-async frontend states, and a user-chosen narrative. Thin composition layer over frontend-design, impeccable, animation-direction, unslop, web performance, and a11y practice.
triggers: [user, model]
---

# Fluid Design

Use this as the continuity contract for a UI or product flow. It does not
replace `frontend-design` (aesthetic direction), `impeccable` (production
polish), or `animation-direction` (video/motion graphics). It composes them
around three normative contracts: motion semantics, cosmetic-async, and
user-chosen narrative.

Core interpretation: **constancy, not constant motion**. Important elements
keep identity, personality, and continuity 100% of the time. They move when
movement explains causality, state, affordance, or destination. Ambient motion
is allowed only when it carries identity or information, and never when it
costs readability, battery, frame budget, or `prefers-reduced-motion` access.

## Composition order

1. `frontend-design`: establish subject, audience, named negatives, type,
   layout, and point of view.
2. This skill: write the three fluid contracts before implementation.
3. Implement with the project's existing frontend/backend skills.
4. `impeccable audit|harden|polish`: verify production finish. When a local
   page is available, include `design_lint.py <target> --rendered --json` so
   rendered script errors, clip-path approximations, buried raster material,
   overflow geometry, clipped positioned content, and heading rhythm are
   evidence, not taste.
5. `unslop`/`humanizer`: check copy and visible labels against the approved
   narrative voice.

## 1. Motion semantics contract

Record this in `DESIGN.md` before motion implementation:

| element role | persistent identity | allowed transformations | meaning | timing/easing | reduced-motion fallback |
|---|---|---|---|---|---|
| navigation shell | yes/no | morph/fade/slide | where the user is going | ms + curve | instant/opacity-only |
| primary action | yes/no | press/confirm/progress | what the action causes | ms + curve | static state text |
| object/card/list item | yes/no | shared-element morph/reorder | what changed or moved | ms + curve | reorder without animation |

Rules:

- A transformation must answer: what changed, what caused it, and where did
  the element go? If it cannot answer those, cut it.
- Shared identity beats unmount/remount. Reuse stable keys/layout identity for
  persistent objects.
- Entrances explain arrival; exits explain departure; confirmations are short
  and quiet. Decorative loops, constant floating, and generic staggered
  fade-up sections are anti-patterns.
- Motion has a budget. Define maximum concurrent animations per viewport and
  target compositor properties (`transform`, `opacity`) unless another property
  is the point of the effect.
- Every animation has a `prefers-reduced-motion` fallback that preserves the
  same state and information.

## 2. Cosmetic-async contract

The interface may feel continuous, but the logical flow decides truth. Write
this table for important flows before implementation:

| flow | logical truth | cosmetic async allowed? | optimistic? | reversible? | required states |
|---|---|---|---|---|---|
| save settings | server confirmed | yes | no/yes | yes/no | initial,pending,success,error,retry |
| irreversible publish/delete | server confirmed | limited | never | no | initial,confirm,pending,success,error |
| upload/render/export | job progress | yes | no | cancel/retry if supported | initial,pending,progress,success,error,cancel |

Rules:

- Never simulate success for an irreversible or unconfirmed operation.
- Never hide failure behind animation. Error, retry, cancel, offline, degraded,
  and rollback states are part of the design.
- Cosmetic continuity means preserving context while truth resolves: keep the
  user's place, element identity, progress meaning, and available actions. It
  does not mean pretending work completed.
- Prefer real progress or an explainable state over decorative spinners and
  skeletons. Skeletons are acceptable only when layout stability matters and
  the loading shape honestly represents the incoming content.
- Optimistic UI requires a rollback design before implementation.

## 3. User-chosen narrative contract

Record this in `PRODUCT.md` (or the project's equivalent product brief):

- Narrative promise: what transformation the user is being offered.
- Protagonist: the user role/persona making the journey.
- Beats: the small sequence of meaningful moments, not a marketing storyline.
- Choice points: where the user chooses tone, direction, depth, or outcome.
- Desired tone and forbidden tone, with verbatim anti-references.
- The user chooses the final creative direction. The agent may propose,
  stress-test, and document alternatives, but does not treat its taste as the
  decision.

Story is information architecture plus emotional continuity. If a beautiful
animation does not advance the chosen beat or explain the product, it is
decoration and must justify itself or go.

## Approval and verification gate

Before implementation, obtain approval for the three contracts. During review,
verify:

- every important element has continuity or an explained exit;
- every animation has semantic purpose, timing, easing, and reduced-motion
  fallback;
- every async flow names logical truth, cosmetic permission, failure handling,
  and rollback/cancel behavior;
- copy and labels match the user-approved narrative, not generic AI voice;
- performance, accessibility, keyboard/screen-reader operation, overflow,
  extreme data, empty/error/offline states, and small viewports pass the
  project's normal hardening gates.

Thin-layer boundary: do not copy large motion systems, external design
frameworks, or video scene schemas into the product UI. Pull the specific
technique needed from the composed skill and leave the rest out.
