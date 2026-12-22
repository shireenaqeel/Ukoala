"""Calm, cozy global theme — warm beige with muted slate-blue accents."""

from nicegui import ui

PRIMARY = "#4E6E8E"    # muted slate blue
SECONDARY = "#8FA68C"  # soft sage
ACCENT = "#CDA349"     # warm honey

_CSS = """
:root {
  --ink: #33414E; --ink-soft: #6B6152; --muted: #6F6656;
  --paper: #FBF7EF; --card: #FDFBF6; --sand: #F1E7D3; --line: rgba(78,110,142,.12);
  --slate: #4E6E8E; --slate-l: #8FB0CC; --slate-d: #3A5571;
  --euc: #6E9488; --euc-l: #A9C7B8; --euc-d: #4F7568;
  --honey: #E2A93B; --honey-l: #F4CF7A; --honey-d: #C68E3F;
  --coral: #E07856; --plum: #8E7CA8;
  --shadow-1: 0 1px 2px rgba(51,65,78,.06), 0 4px 14px rgba(51,65,78,.07);
  --shadow-2: 0 2px 4px rgba(51,65,78,.06), 0 14px 32px rgba(51,65,78,.13);
  --radius: 20px;
}
html, body {
  min-height: 100vh;
  background:
    radial-gradient(1100px 600px at 12% -8%, #EEF1F3 0%, rgba(238,241,243,0) 55%),
    radial-gradient(900px 500px at 100% 0%, rgba(169,199,184,.18) 0%, rgba(169,199,184,0) 60%),
    linear-gradient(170deg, #F8F4EC 0%, #F1EADB 60%, #ECE3D2 100%) !important;
  background-attachment: fixed !important;
  font-family: 'Nunito', system-ui, sans-serif;
  color: var(--ink);
}
.nicegui-content { padding: 0 !important; }
h1, h2, h3, .text-2xl, .text-3xl, .text-4xl, .text-5xl, .text-6xl, .koa-display {
  font-family: 'Fraunces', Georgia, serif; letter-spacing: .2px; color: var(--ink);
}
.text-gray-500 { color: #6B6152 !important; }
.text-gray-400 { color: #746A5A !important; }
.koa-on-dark .text-gray-500 { color: #E6E9F2 !important; }
:focus-visible { outline: 3px solid var(--slate); outline-offset: 3px; }
.text-primary { color: var(--slate) !important; }

/* ---- surfaces ---------------------------------------------------------- */
.q-card {
  background: var(--card) !important;
  border-radius: var(--radius) !important;
  box-shadow: var(--shadow-1) !important;
  border: 1px solid var(--line);
  transition: transform .18s ease, box-shadow .18s ease;
}
.q-card.koa-lift:hover { transform: translateY(-3px); box-shadow: var(--shadow-2) !important; }
.q-btn { border-radius: 14px !important; text-transform: none !important; font-weight: 700; font-family: 'Nunito';
  letter-spacing: .1px; }
.q-btn:active { transform: scale(.97); }
.q-linear-progress { border-radius: 99px; overflow: hidden; }
.q-tab__label { font-weight: 700; text-transform: none; font-size: 15px; }

.koa-art-wrap { display: inline-flex; line-height: 0; }
.koa-art { display: block; flex: none; transition: transform .25s cubic-bezier(.3,1.5,.5,1); }

/* ---- top bar ------------------------------------------------------------- */
.koa-nav {
  position: sticky; top: 0; z-index: 50;
  backdrop-filter: saturate(1.3) blur(14px);
  background: rgba(250,246,238,.82);
  border-bottom: 1px solid var(--line);
}
.koa-brand { color: var(--slate-d); font-family: 'Fraunces', Georgia, serif; font-weight: 600; letter-spacing: .3px;
  font-size: 22px; text-decoration: none; }
.koa-navlinks { min-width: 0; }
@media (max-width: 760px) {
  .koa-nav { padding: 6px 10px !important; row-gap: 6px !important; }
  .koa-nav { flex-wrap: nowrap !important; }
  .koa-navlinks > .koa-navbtn { display: none; }
  .koa-brand { flex-shrink: 0; margin-right: 0 !important; }
  .koa-stat-scroll { display: none !important; }
  .koa-stat { padding: 3px 9px 3px 5px !important; }
  .nicegui-content { padding-bottom: calc(84px + env(safe-area-inset-bottom)) !important; }
  .koa-brand .q-label, .koa-brand > div:last-child { display: none; }
  .koa-stat { padding: 3px 9px 3px 5px; }
}
.koa-navbtn { display: inline-flex; align-items: center; gap: 7px; border-radius: 12px; padding: 6px 11px;
  font-size: 14px; font-weight: 700; color: var(--ink-soft); text-decoration: none; cursor: pointer;
  transition: background .15s ease, color .15s ease; }
.koa-navbtn:hover { background: rgba(78,110,142,.09); color: var(--ink); }
.koa-navbtn:hover .koa-art { transform: rotate(-8deg) scale(1.1); }
.koa-navbtn.active { background: #FFFFFF; color: var(--slate-d); box-shadow: var(--shadow-1); }
.koa-menu .q-item { border-radius: 12px; margin: 2px 6px; padding: 8px 10px; }
.koa-menu { border-radius: 18px !important; padding: 6px 0; box-shadow: var(--shadow-2) !important; }
.koa-menu-desc { font-size: 12px; color: var(--muted); }
.koa-stat { display: inline-flex; align-items: center; gap: 6px; background: #FFFFFF; border: 1px solid var(--line);
  border-radius: 99px; padding: 3px 12px 3px 5px; font-weight: 800; font-size: 14px; color: var(--ink);
  text-decoration: none; box-shadow: 0 1px 2px rgba(51,65,78,.05); transition: transform .15s ease; }
.koa-stat:hover { transform: translateY(-1px); }
.koa-stat:hover .koa-art { transform: scale(1.15) rotate(-6deg); }

/* ---- phone tab bar ---------------------------------------------------- */
.koa-tabbar { display: none; }
@media (max-width: 760px) {
  .koa-tabbar { display: flex; position: fixed; left: 0; right: 0; bottom: 0; z-index: 60;
    padding: 6px 6px calc(6px + env(safe-area-inset-bottom)); background: rgba(253,251,246,.96);
    backdrop-filter: blur(14px); border-top: 1px solid var(--line); box-shadow: 0 -6px 20px rgba(51,65,78,.08); }
  .koa-tab { flex: 1; min-width: 0; min-height: 52px; display: flex; flex-direction: column; align-items: center;
    justify-content: center; gap: 2px; border-radius: 14px; font-size: 12px; font-weight: 800; color: var(--ink-soft);
    text-decoration: none; cursor: pointer; }
  .koa-tab.active { background: rgba(78,110,142,.12); color: var(--slate-d); }
}

/* ---- page title ---------------------------------------------------------- */
.koa-squircle { display: inline-flex; align-items: center; justify-content: center; border-radius: 30%;
  flex: none; }
.koa-page-title, .koa-section { font-family: 'Fraunces', Georgia, serif; color: var(--ink); }
.koa-page-title { font-size: 36px; line-height: 1.1; font-weight: 600; }
.koa-section { font-size: 24px; font-weight: 600; }
.koa-tag { display: inline-flex; align-items: center; border-radius: 99px; padding: 1px 9px; font-size: 11.5px;
  font-weight: 800; letter-spacing: .2px; white-space: nowrap; }
.koa-tag-easy { background: #E3EEE8; color: #3F6458; }
.koa-tag-medium { background: #F8EED6; color: #8A5F16; }
.koa-tag-hard { background: #F9E3DA; color: #A44A35; }
.koa-tag-chord { background: #EEF1F3; color: var(--slate-d); }
.koa-tag-mine { background: #ECE6F3; color: #5E4E7A; }
.koa-tag-done { background: #E3EEE8; color: #3F6458; }
.koa-eyebrow { font-size: 12px; font-weight: 800; letter-spacing: 1.2px; text-transform: uppercase;
  color: var(--slate); }

/* ---- cards used across pages ---------------------------------------------- */
.koa-mode { cursor: pointer; padding: 18px !important; }
.koa-mode:hover .koa-art { transform: rotate(-8deg) scale(1.12); }
.koa-chip { display: inline-flex; align-items: center; gap: 5px; border-radius: 99px; padding: 3px 10px;
  font-size: 12px; font-weight: 700; background: rgba(78,110,142,.08); color: var(--slate-d); }

.koala-bob { animation: koala-bob 3.4s ease-in-out infinite; filter: drop-shadow(0 8px 12px rgba(78,110,142,.18)); }
@keyframes koala-bob { 0%,100% { transform: translateY(0); } 50% { transform: translateY(-8px); } }
.chest-pop { animation: chest-pop .7s cubic-bezier(.3,1.6,.5,1) both; }
@keyframes chest-pop { 0% { transform: scale(.2) rotate(-20deg); opacity: 0; } 100% { transform: scale(1) rotate(0); opacity: 1; } }
.chest-wiggle { animation: chest-wiggle 1.6s ease-in-out infinite; transform-origin: 50% 90%; }
@keyframes chest-wiggle { 0%,70%,100% { transform: rotate(0); } 75% { transform: rotate(-7deg); }
  80% { transform: rotate(6deg); } 85% { transform: rotate(-4deg); } 90% { transform: rotate(2deg); } }
.quest-done { border-color: rgba(94,158,110,.55) !important; background: #F4FAF3 !important; }
.koa-fade-up { animation: koa-fade-up .5s ease both; }
@keyframes koa-fade-up { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }

/* ---- reward toasts ----------------------------------------------------- */
#koa-toasts { position: fixed; top: 76px; right: 18px; z-index: 9998; display: flex; flex-direction: column;
  gap: 10px; pointer-events: none; }
.koa-toast { display: flex; align-items: center; gap: 12px; min-width: 240px; max-width: 360px;
  background: #FFFFFF; border-radius: 18px; padding: 10px 16px 10px 10px; box-shadow: var(--shadow-2);
  border: 1px solid var(--line); border-left: 5px solid var(--tone, var(--honey));
  animation: koa-toast-in .45s cubic-bezier(.2,1.4,.4,1) both; }
.koa-toast.out { animation: koa-toast-out .35s ease forwards; }
.koa-toast-title { font-weight: 800; font-size: 15px; color: var(--ink); line-height: 1.2; }
.koa-toast-sub { font-size: 13px; color: var(--muted); }
.koa-toast .koa-art { animation: koa-pop .6s cubic-bezier(.3,1.8,.5,1) both .1s; }
@keyframes koa-toast-in { from { opacity: 0; transform: translateX(40px) scale(.95); } to { opacity: 1; transform: none; } }
@keyframes koa-toast-out { to { opacity: 0; transform: translateX(40px); } }
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation-duration: .01ms !important; animation-iteration-count: 1 !important;
    animation-delay: 0s !important; transition-duration: .01ms !important; scroll-behavior: auto !important; }
}
@media (max-width: 760px) {
  .koa-page-title { font-size: 30px; }
}
@keyframes koa-pop { from { transform: scale(.3) rotate(-25deg); } to { transform: none; } }
"""


def apply_theme() -> None:
    ui.colors(
        primary=PRIMARY, secondary=SECONDARY, accent=ACCENT,
        positive="#5E9E6E", negative="#C25B4C", warning="#CDA349",
    )
    ui.add_head_html(
        '<link rel="preconnect" href="https://fonts.googleapis.com">'
        '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
        '<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,600'
        '&family=Nunito:wght@400;500;600;700;800&display=swap" rel="stylesheet">'
    )
    ui.add_css(_CSS)
