"""The little CSS that has to stay global, loaded once by the app shell.

Everything else is a style prop on its own component (see ui.py). What's here
can't be: it reaches across every element (reduced motion), into Radix's
shared table rows, or coordinates navigation states and keyframes. Clickable
cards switch off their own hover "lift" (ui.NO_MOTION), since a global transform
reset would also undo layout transforms like the skip link's.
"""

GLOBAL_CSS = """
/* Tabs that use ui.wide_page get the wide layout (the container is outside them). */
.rt-ContainerInner:has(> .portal-wide){max-width:min(1600px,calc(100vw - 48px))}
.portal-table tbody .rt-TableRow{transition:background .12s}
.portal-table tbody .rt-TableRow:hover{background:var(--gray-a2)}
/* Navigation panels stay mounted for their closing keyframe animation. */
.portal-nav-trigger{transition:background-color .16s,color .16s}
.portal-nav-trigger[data-state="open"]{background:var(--gray-4);color:var(--gray-12)}
.portal-nav-chevron{transition:transform .16s;flex:none}
.portal-nav-trigger[data-state="open"] .portal-nav-chevron{transform:rotate(180deg)}
.portal-nav-menu{width:260px;max-width:calc(100vw - 24px);padding:6px;border:1px solid var(--gray-a5);
  border-radius:12px;background:var(--color-panel-solid);box-shadow:var(--shadow-5);z-index:50;
  transform-origin:var(--radix-dropdown-menu-content-transform-origin)}
.portal-nav-menu[data-state="open"]{animation:portal-nav-in .16s cubic-bezier(.16,1,.3,1) both}
.portal-nav-menu[data-state="closed"]{animation:portal-nav-out .14s ease-in both;pointer-events:none}
.portal-nav-menu .portal-nav-item{position:relative;display:flex;align-items:center;gap:10px;min-height:64px;
  padding:10px 12px;border-radius:8px;margin:2px 0;white-space:normal;line-height:1.3;
  color:var(--gray-12);transition:background-color .16s,color .16s}
.portal-nav-menu .portal-nav-item:hover,.portal-nav-menu .portal-nav-item[data-highlighted],
.portal-nav-menu .portal-nav-item[aria-current="page"]{background:var(--accent-3);color:var(--accent-12);text-decoration:none}
.portal-nav-menu .portal-nav-item[aria-current="page"][data-highlighted]{background:var(--accent-4)}
.portal-nav-item[aria-current="page"]::before{content:"";position:absolute;left:1px;top:12px;bottom:12px;
  width:3px;border-radius:3px;background:var(--accent-9)}
.portal-nav-icon{display:flex;align-items:center;justify-content:center;flex:none;width:34px;height:34px;
  border-radius:9px;background:var(--gray-3);color:var(--gray-11);transition:background-color .16s,color .16s}
.portal-nav-item:hover .portal-nav-icon,.portal-nav-item[data-highlighted] .portal-nav-icon,
.portal-nav-item[aria-current="page"] .portal-nav-icon{background:var(--accent-4);color:var(--accent-11)}
.portal-nav-label{font-size:13px;font-weight:600}
.portal-nav-description{display:block;margin-top:3px;font-size:11px;font-weight:400;color:var(--gray-11)}
.portal-nav-current{flex:none;margin-left:auto;color:var(--accent-11)}
@keyframes portal-nav-in{from{opacity:0;transform:translateY(-4px)}to{opacity:1;transform:translateY(0)}}
@keyframes portal-nav-out{from{opacity:1;transform:translateY(0)}to{opacity:0;transform:translateY(-4px)}}
/* The bar under the header while a page opens (tdi_portal.topbar). It fades in
   after 150ms, so a tab that opens at once doesn't flash it. */
.portal-page-progress{position:absolute;left:0;right:0;bottom:-1px;height:2px;overflow:hidden;pointer-events:none;
  opacity:0;animation:portal-progress-show .2s .15s forwards}
.portal-page-progress::before{content:"";position:absolute;top:0;bottom:0;left:-40%;width:40%;border-radius:2px;
  background:var(--accent-9);animation:portal-progress-slide 1.1s ease-in-out infinite}
@keyframes portal-progress-show{to{opacity:1}}
@keyframes portal-progress-slide{to{left:100%}}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{transition:none!important;animation-duration:.01ms!important;
  scroll-behavior:auto!important}.portal-nav-menu{animation:none!important}
  /* A still, full-width bar instead of one sliding across. */
  .portal-page-progress::before{animation:none!important;left:0;width:100%}}
"""
