---
name: vue-component-analysis
description: Analyzes the structure of Vue 3 components in client/src and suggests optimizations for performance and code reuse. Use this skill when asked to review, audit, optimize or find duplication in .vue files, views or components. Produces a report only and never edits files.
---

# Vue Component Analysis

Analyze Vue 3 components of the Factory Inventory Management frontend (`client/src/views/*.vue`, `client/src/components/*.vue`) and report concrete optimizations for **performance** and **code reuse**. This skill only reads files: it never modifies them.

## When to use

- The user asks to review, audit or optimize a component or view
- The user asks where code is duplicated or what could be extracted
- Before a refactor of a large view (for example `Dashboard.vue`)

## Process

1. **Scope.** Take the files named by the user; if none, analyze every file in `client/src/views/` and `client/src/components/`.
2. **Measure structure.** For each file note the line count, the size of `<template>`, `<script>` and `<style>`, the number of `ref`/`computed`/`watch`, and the number of functions returned from `setup()`.
3. **Apply the checklists** below. Report only findings you verified by reading the code; never report a pattern you only suspect.
4. **Check reuse across files.** Search the other views for the same function names, the same template blocks and the same CSS classes (`Grep`), so duplication is proven by file and line, not assumed.
5. **Write the report** in the format below.

## Performance checklist

- **Calls in the template.** A function called inside `v-for` or `{{ }}` that loops over a whole array (filter, find, reduce) re-runs on every render. Suggest a `computed` that builds a lookup once.
- **Repeated work.** The same expensive expression evaluated several times in one template (for example `getOrdersByStatus('Delivered').length` for several cards). Suggest one `computed` returning all the counts.
- **Watchers.** A `watch` that only copies or derives state: replace with `computed`. A `watch` on several filters that refetches: check it does not fire the request twice.
- **List keys.** `v-for` with the index as `:key`, or no key. Suggest a stable id (`sku`, `id`, `month`), as required by the project's CLAUDE.md.
- **Conditional rendering.** `v-if` on something toggled often: suggest `v-show`. `v-show` on large content that is rarely shown: suggest `v-if`.
- **Large lists.** Tables with hundreds of rows rendered at once: mention pagination or virtual scrolling only if the row count is real (check the data).
- **Heavy imports.** Components imported statically but shown rarely (modals): suggest `defineAsyncComponent`.
- **Sequential requests.** Independent `await` calls one after another: suggest `Promise.all`.
- **Leftovers.** `console.log` in production code, listeners or timers without cleanup in `onUnmounted`.

## Code reuse checklist

- **Duplicated helpers.** The same function (formatDate, status-to-class mapping, currency formatting, month names) defined in several views. Suggest a shared composable or a function in `client/src/utils/`.
- **Duplicated blocks.** Template blocks that repeat with different data (stat cards, tables with the same columns, modals with the same skeleton). Suggest a component with props and slots.
- **Duplicated state logic.** The same loading/error/fetch pattern in every view. Suggest a composable such as `useAsyncData`.
- **Duplicated CSS.** The same rules in several `<style scoped>` blocks (`.card`, `.badge`, `.stat-card`, `.table-container`). Check first what already exists globally in `App.vue`.
- **Oversized components.** A file over about 400 lines, or a template over about 100 lines, mixing several responsibilities. Suggest the sections to extract.
- **Existing utilities not used.** Logic rewritten by hand when the project already provides it (`utils/currency.js`, `useFilters`, `useI18n`).

## Report format

Start with a one-paragraph summary: files analyzed, total findings, and the single most valuable change.

Then a table, sorted by impact:

| # | File:line | Category | Finding | Suggested fix | Impact |
|---|---|---|---|---|---|

- **Category:** Performance or Reuse.
- **Impact:** High, Medium or Low, based on how often the code runs and how many files are involved.
- Reference code as `path/file.vue:line`.

Close with **"Not checked"**: what you did not verify (for example runtime profiling, since this skill reads code only).

## Rules

- Read-only: never edit, create or delete project files.
- Every finding names the file and line, and states why it matters.
- Prefer a few high-impact findings over a long list of style opinions.
- Respect the project conventions in `CLAUDE.md` (Composition API, unique keys, no emojis in the UI, text through `t()`).
- Do not suggest adding a new dependency for something Vue already does.
