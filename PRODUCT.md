# Product

## Platform

web

## Users

Lawyers and paralegals at boutique Spanish law firms specialising in technology
and cybercrime matters (bank fraud, online scams, crypto fraud, data breaches,
content removal, tech criminal defence, national and international litigation).
They work at a desk on a laptop or large monitor most of the day, and check a
case on a phone between hearings or meetings. Their job inside the product is
to know, quickly and with certainty, where a matter stands: what happened, what
the documents prove, what the other side claims, what is due next, and what to
tell the client.

The interface is in Spanish (Spain) and uses Spanish legal and procedural
terminology.

## Product Purpose

BriefCite AI is a case-file workspace: each matter (expediente) gathers its
documents (uploaded or received by email, processed with OCR), its procedural
tracking (stages, waits, internal actions with due dates) and an AI-generated
summary in which every statement is cited to the exact page and fragment of a
source document and verified server-side.

Success means a lawyer opens a case and, within a minute, can brief a partner
or a client without opening the underlying documents, and can trust every line
because its source is one click away.

## Positioning

Verifiable citations, not a chatbot. Every AI statement links to the precise
fragment it comes from, unverifiable claims are flagged rather than hidden,
contradictions between the client's and the other side's account are surfaced
without taking sides, and the AI never recommends legal strategy. Built for the
duty of human supervision that Spanish bar guidance (CGAE) expects.

## Operating Context

- Main surfaces: login, dashboard (panel), cases list (expedientes), case
  detail with documents, tracking and the AI summary tab (sections, inline
  citation chips, citation dialog / bottom sheet on mobile, version history).
- Demo cases are fictional (`is_demo`), e.g. BC-DEMO-006, a smishing bank
  fraud claim. Real client data is never sent to an AI provider.
- Lawyers print or export summaries; print CSS exists and must be kept.
- Roles today: ADMIN and LAWYER. Technical warnings are visible only to ADMIN.

## Capabilities and Constraints

- Stack: React 19 + Vite + TypeScript, plain CSS (`style.css`,
  `summary-reader.css`), no UI library.
- No external runtime requests beyond the app's own API (no CDN fonts unless
  self-hosted).
- Existing behaviours that must survive any redesign: inline citation chips
  with 44 px touch targets, collapsed sections on mobile remembered in
  `localStorage`, side index (chips on mobile), timeline, «Según el cliente /
  Según la entidad» attention points, print styles, ADMIN-only warnings.

## Brand Commitments

Name: **BriefCite AI**. The visual system is documented in `DESIGN.md`.

## Evidence on Hand

- Demo case BC-DEMO-006 with eight fictional documents inspired by a public
  court ruling, and a verified AI summary (57 statements, 160/160 citations).
- Screenshots in `docs/images/`.
- No customers, testimonials, pricing or certifications exist; none may be
  invented.

## Product Principles

1. Trust is the product: sources, verification state and uncertainty are always
   visible, never decorative.
2. A lawyer's minute matters: the situation of a matter must be graspable at a
   glance, details one step away.
3. Calm, professional authority: the interface belongs in a law office, not a
   startup landing page.
4. The AI informs, the lawyer decides: no element should suggest the AI is
   giving legal advice.

## Accessibility & Inclusion

WCAG 2.2 AA: keyboard navigation, visible focus, 44 px touch targets, sufficient
contrast for long reading sessions, and `prefers-reduced-motion` respected.
