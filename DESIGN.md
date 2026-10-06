# Design System

## Direction

CyberColleague is a focused desktop workbench used for long research and execution sessions in normal office or home lighting. Use a quiet light-first product surface with native platform behavior and a restrained green accent reserved for active, successful, and primary states. Dark mode follows the existing semantic theme tokens.

## Color

- Continue using the app's semantic tokens (`background`, `card`, `foreground`, `border`, `muted`, `success`, `warning`, `destructive`) so every state supports both themes.
- Treat the current green success/accent as an action and live-state color, never decoration.
- New raw colors, when unavoidable, use OKLCH and tinted neutrals rather than pure black or white.
- Every live state combines color with an icon or label.

## Typography

- Use the native system sans stack already provided by the desktop shell.
- Default body and controls: 14px. Supporting status text: 12px. Section titles: 16px to 18px with clear weight contrast.
- Keep explanatory copy below 70 characters per line where layout permits.

## Layout

- The main workbench has an unframed three-stage navigation band and a current-work column. At desktop widths of 880px and above, shared project memory stays in a 260px right column; narrower windows stack memory beneath the collaboration surface.
- Stage navigation changes the inspected view only. The actual phase is labeled independently and comes from persisted task state. Continuation actions reuse the existing colleague conversation and its permission gates.
- Research findings disclose source excerpts and distinguish unread or unverified evidence. Execution shows real pending/completed steps and expandable records; never synthesize progress from a loading timer.
- Persistent collaboration surfaces such as a live meeting use a compact bottom-right floating panel so the underlying task remains visible.
- The screen-and-voice entry point precedes stage navigation. Keep the shared desktop stream connected after initial intake, through spoken clarification and execution, until the user explicitly stops sharing. Surface spoken questions before history, not below the text composer.
- Use 8px, 12px, 16px, and 24px spacing intentionally; dense controls may use 8px while content groups need 16px or more.
- Avoid nested card stacks. Borders separate functional regions; whitespace establishes hierarchy.
- Keep large research and execution histories scrollable within their region so they cannot push collaboration controls far below the current work.

## Components

- Buttons use existing application variants and consistent icon sizing.
- Device state rows show label, current state, and immediate recovery guidance.
- Live media uses clear preview labels and an explicit permission/error state.
- Loading, unavailable, connected, muted, listening, and failed states must each have distinct copy and semantics.

## Motion

- Transitions last 150ms to 220ms with ease-out-quart behavior.
- Motion communicates live input, speaking, opening, minimizing, or status change only.
- Disable nonessential animation for reduced-motion users.

## Accessibility

- Preserve keyboard focus order inside floating panels.
- Use `role="status"` for changing device feedback and `aria-pressed` for toggles.
- Maintain a typed fallback for every voice action and never use color as the only status cue.
