"""The little CSS that has to stay global, loaded once by the app shell.

Everything else is a style prop on its own component (see ui.py). What's here
can't be: it reaches across every element (reduced motion), or into Radix's
own table rows from three different tables. The hover "lift" of the clickable
cards is switched off by those cards themselves (ui.NO_MOTION), since a global
transform reset would also undo layout transforms like the skip link's.
"""

GLOBAL_CSS = """
.portal-table tbody .rt-TableRow{transition:background .12s}
.portal-table tbody .rt-TableRow:hover{background:var(--gray-a2)}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{transition:none!important;animation-duration:.01ms!important;
  scroll-behavior:auto!important}}
"""
