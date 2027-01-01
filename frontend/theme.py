"""
frontend/theme.py
-----------------
Elegant, modern, animated light / dark theme for Smart DOI Checker.
Uses true color tokens for both light and dark modes (no CSS filter invert),
glassmorphic cards, subtle aurora gradients, and smooth CSS keyframe animations.
"""
import html

import streamlit as st

from backend.models import (
    STATUS_DUPLICATE, STATUS_MATCHED, STATUS_MISMATCH, STATUS_MISSING_DOI,
    STATUS_NOT_FOUND, STATUS_PARTIAL, STATUS_TECH_FAIL, STATUS_UNRESOLVED,
)

LIGHT = dict(
    bg="#f4f6fb",
    bg_grad="radial-gradient(circle at 12% 10%, rgba(99,102,241,0.12), transparent 38%), "
            "radial-gradient(circle at 88% 12%, rgba(14,165,233,0.11), transparent 34%), "
            "radial-gradient(circle at 50% 92%, rgba(16,185,129,0.08), transparent 42%)",
    sidebar="rgba(255,255,255,0.82)",
    text="#0f172a",
    muted="#475569",
    card="rgba(255,255,255,0.82)",
    card_hover="rgba(255,255,255,0.96)",
    border="rgba(148,163,184,0.28)",
    border_hover="rgba(79,70,229,0.45)",
    primary="#4f46e5",
    primary_2="#0ea5e9",
    input_bg="#ffffff",
    shadow="0 10px 30px -12px rgba(15,23,42,0.10), 0 2px 6px rgba(15,23,42,0.04)",
    shadow_hover="0 20px 40px -16px rgba(79,70,229,0.22), 0 4px 12px rgba(15,23,42,0.06)",
    dl_bg="#0f172a",
    dl_hover="#1e293b",
    dl_text="#f8fafc",
)

DARK = dict(
    bg="#0b1020",
    bg_grad="radial-gradient(circle at 15% 12%, rgba(99,102,241,0.22), transparent 40%), "
            "radial-gradient(circle at 85% 15%, rgba(14,165,233,0.18), transparent 36%), "
            "radial-gradient(circle at 50% 95%, rgba(16,185,129,0.12), transparent 45%)",
    sidebar="rgba(15,23,42,0.82)",
    text="#e2e8f0",
    muted="#94a3b8",
    card="rgba(17,24,39,0.72)",
    card_hover="rgba(30,41,59,0.88)",
    border="rgba(148,163,184,0.18)",
    border_hover="rgba(129,140,248,0.55)",
    primary="#6366f1",
    primary_2="#38bdf8",
    input_bg="#0f172a",
    shadow="0 12px 32px -12px rgba(0,0,0,0.45), 0 1px 0 rgba(255,255,255,0.04) inset",
    shadow_hover="0 22px 44px -14px rgba(99,102,241,0.35), 0 1px 0 rgba(255,255,255,0.08) inset",
    dl_bg="#6366f1",
    dl_hover="#818cf8",
    dl_text="#ffffff",
)

# status -> (light_bg, light_fg, dark_bg, dark_fg)
STATUS_COLOURS = {
    STATUS_MATCHED: ("#dcfce7", "#166534", "rgba(34,197,94,0.18)", "#86efac"),
    STATUS_MISMATCH: ("#ffedd5", "#9a3412", "rgba(249,115,22,0.20)", "#fdba74"),
    STATUS_NOT_FOUND: ("#fee2e2", "#991b1b", "rgba(239,68,68,0.20)", "#fca5a5"),
    STATUS_UNRESOLVED: ("#fce7f3", "#9d174d", "rgba(236,72,153,0.20)", "#f9a8d4"),
    STATUS_TECH_FAIL: ("#e2e8f0", "#334155", "rgba(148,163,184,0.18)", "#cbd5e1"),
    STATUS_PARTIAL: ("#fef3c7", "#92400e", "rgba(245,158,11,0.20)", "#fcd34d"),
    STATUS_MISSING_DOI: ("#dbeafe", "#1e40af", "rgba(59,130,246,0.20)", "#93c5fd"),
    STATUS_DUPLICATE: ("#ede9fe", "#5b21b6", "rgba(139,92,246,0.22)", "#c4b5fd"),
}


def badge(status: str) -> str:
    """HTML for a refined status pill badge (safe escaped text)."""
    mode = st.session_state.get("dark_mode", False)
    colors = STATUS_COLOURS.get(status, ("#e2e8f0", "#334155", "rgba(148,163,184,0.18)", "#cbd5e1"))
    bg, fg = (colors[2], colors[3]) if mode else (colors[0], colors[1])
    return (
        f'<span class="doi-badge" style="background:{bg};color:{fg} !important;'
        f'border:1px solid {fg}33;">'
        f'<span class="doi-dot" style="background:{fg};"></span>'
        f'{html.escape(status)}</span>'
    )


def apply_theme(mode: str) -> None:
    p = DARK if mode == "dark" else LIGHT
    st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap');

@keyframes doiFadeUp {{
  from {{ opacity: 0; transform: translateY(14px); }}
  to   {{ opacity: 1; transform: translateY(0); }}
}}
@keyframes doiFloat {{
  0%, 100% {{ transform: translateY(0px) rotate(0deg); }}
  50%      {{ transform: translateY(-6px) rotate(2deg); }}
}}
@keyframes doiShimmer {{
  0%   {{ background-position: 0% 50%; }}
  50%  {{ background-position: 100% 50%; }}
  100% {{ background-position: 0% 50%; }}
}}
@keyframes doiPulse {{
  0%, 100% {{ opacity: 1; transform: scale(1); }}
  50%      {{ opacity: 0.65; transform: scale(0.92); }}
}}

html, body, [class*="css"] {{
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
}}

.stApp {{
  background-color: {p['bg']};
  background-image: {p['bg_grad']};
  background-attachment: fixed;
  color: {p['text']};
}}
[data-testid="stHeader"] {{
  background: transparent;
  backdrop-filter: blur(8px);
}}
[data-testid="stSidebar"] {{
  background: {p['sidebar']};
  backdrop-filter: blur(18px);
  -webkit-backdrop-filter: blur(18px);
  border-right: 1px solid {p['border']};
}}

.stApp h1, .stApp h2, .stApp h3, .stApp h4 {{
  font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
  color: {p['text']};
  letter-spacing: -0.02em;
}}
.stApp p, .stApp li, .stApp label, .stApp span,
.stApp [data-testid="stMetricValue"], .stApp [data-testid="stMetricLabel"] {{
  color: {p['text']};
}}
.stApp [data-testid="stCaptionContainer"],
.stApp [data-testid="stCaptionContainer"] p {{
  color: {p['muted']};
}}

/* Elevated Metric Tiles */
.stApp [data-testid="stMetric"] {{
  background: {p['card']};
  backdrop-filter: blur(12px);
  border: 1px solid {p['border']};
  border-radius: 14px;
  padding: 14px 16px;
  box-shadow: {p['shadow']};
  transition: transform 0.25s cubic-bezier(.22,1,.36,1), border-color 0.25s ease, box-shadow 0.25s ease;
  animation: doiFadeUp 0.55s cubic-bezier(.22,1,.36,1) both;
}}
.stApp [data-testid="stMetric"]:hover {{
  transform: translateY(-3px);
  border-color: {p['border_hover']};
  box-shadow: {p['shadow_hover']};
}}
.stApp [data-testid="stMetricValue"] {{
  font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
  font-weight: 800;
  font-size: 1.75rem;
}}

/* Buttons */
.stApp button p, .stApp button span {{ color: inherit; }}
.stApp .stButton > button {{
  border-radius: 11px;
  font-weight: 600;
  letter-spacing: -0.01em;
  transition: transform 0.2s cubic-bezier(.22,1,.36,1), box-shadow 0.2s ease, background 0.2s ease, border-color 0.2s ease;
}}
.stApp .stButton > button[kind="secondary"] {{
  background: {p['card']};
  color: {p['text']};
  border: 1px solid {p['border']};
}}
.stApp .stButton > button[kind="secondary"]:hover {{
  background: {p['card_hover']};
  border-color: {p['border_hover']};
  transform: translateY(-1px);
  box-shadow: {p['shadow']};
}}
.stApp .stButton > button[kind="primary"] {{
  background: linear-gradient(125deg, {p['primary']} 0%, {p['primary_2']} 100%);
  background-size: 180% 180%;
  color: #ffffff;
  border: 0;
  box-shadow: 0 8px 20px -8px {p['primary']}aa;
}}
.stApp .stButton > button[kind="primary"]:hover {{
  background-position: 100% 50%;
  transform: translateY(-2px);
  box-shadow: 0 14px 28px -10px {p['primary']}cc;
}}
.stApp .stButton > button:disabled {{ opacity: 0.45; transform: none; }}

.stApp [data-testid="stDownloadButton"] button {{
  background: {p['dl_bg']};
  color: {p['dl_text']};
  border: 1px solid transparent;
  border-radius: 11px;
  font-weight: 600;
  transition: transform 0.2s ease, background 0.2s ease, box-shadow 0.2s ease;
}}
.stApp [data-testid="stDownloadButton"] button p,
.stApp [data-testid="stDownloadButton"] button span {{ color: {p['dl_text']}; }}
.stApp [data-testid="stDownloadButton"] button:hover {{
  background: {p['dl_hover']};
  transform: translateY(-2px);
  box-shadow: {p['shadow_hover']};
}}

/* Inputs */
.stApp textarea, .stApp input[type="text"], .stApp input[type="number"] {{
  background: {p['input_bg']} !important;
  color: {p['text']} !important;
  border: 1px solid {p['border']} !important;
  border-radius: 12px !important;
  transition: border-color 0.2s ease, box-shadow 0.2s ease;
}}
.stApp textarea:focus, .stApp input:focus {{
  border-color: {p['primary']} !important;
  box-shadow: 0 0 0 3px {p['primary']}26 !important;
}}

/* Glassmorphic Feature Cards */
.doi-card {{
  background: {p['card']};
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  border: 1px solid {p['border']};
  border-radius: 16px;
  padding: 20px 22px;
  height: 100%;
  box-shadow: {p['shadow']};
  transition: transform 0.28s cubic-bezier(.22,1,.36,1), border-color 0.25s ease, box-shadow 0.28s ease, background 0.25s ease;
  animation: doiFadeUp 0.6s cubic-bezier(.22,1,.36,1) both;
}}
.doi-card:hover {{
  transform: translateY(-5px);
  background: {p['card_hover']};
  border-color: {p['border_hover']};
  box-shadow: {p['shadow_hover']};
}}
.doi-card h4 {{
  margin: 0 0 8px 0;
  font-size: 1.05rem;
  font-weight: 700;
  display: flex;
  align-items: center;
  gap: 8px;
}}
.doi-card p {{ margin: 0; color: {p['muted']}; font-size: 0.94rem; line-height: 1.55; }}
.doi-icon-pill {{
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: linear-gradient(135deg, {p['primary']}1f, {p['primary_2']}1f);
  border: 1px solid {p['primary']}30;
  font-size: 1.1rem;
  margin-bottom: 12px;
}}

/* Status Pill Badges */
.doi-badge {{
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 11px;
  border-radius: 999px;
  font-size: 0.8rem;
  font-weight: 600;
  letter-spacing: 0.01em;
  transition: transform 0.18s ease;
}}
.doi-badge:hover {{ transform: scale(1.03); }}
.doi-dot {{
  width: 7px;
  height: 7px;
  border-radius: 50%;
  display: inline-block;
  animation: doiPulse 2.4s ease-in-out infinite;
}}

/* Animated Home Hero */
.doi-hero {{
  text-align: center;
  padding: 40px 20px 22px 20px;
  animation: doiFadeUp 0.65s cubic-bezier(.22,1,.36,1) both;
}}
.doi-hero .doi-eyebrow {{
  display: inline-block;
  padding: 5px 14px;
  border-radius: 999px;
  background: {p['primary']}18;
  border: 1px solid {p['primary']}38;
  color: {p['primary']};
  font-size: 0.74rem;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  margin-bottom: 14px;
}}
.doi-hero .logo {{
  font-size: 3.1rem;
  display: inline-block;
  animation: doiFloat 4.2s ease-in-out infinite;
  filter: drop-shadow(0 8px 18px {p['primary']}44);
}}
.doi-hero h1 {{
  margin: 6px 0 8px 0;
  font-size: 3rem;
  font-weight: 800;
  line-height: 1.1;
  background: linear-gradient(120deg, {p['text']} 10%, {p['primary']} 55%, {p['primary_2']} 100%);
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
}}
.doi-hero .tagline {{
  color: {p['muted']};
  font-size: 1.15rem;
  max-width: 620px;
  margin: 0 auto;
  line-height: 1.55;
}}
@media (max-width: 640px) {{
  .doi-hero h1 {{ font-size: 2.05rem; }}
}}

/* Find References Animated Hero Banner */
.find-hero {{
  padding: 26px 30px;
  border-radius: 20px;
  margin: 4px 0 20px 0;
  background: linear-gradient(125deg, #0f172a 0%, #312e81 48%, #0284c7 100%);
  background-size: 220% 220%;
  animation: doiShimmer 9s ease infinite, doiFadeUp 0.5s cubic-bezier(.22,1,.36,1) both;
  color: #fff;
  box-shadow: 0 18px 36px -18px rgba(49,46,129,0.55);
}}
.find-hero h1 {{ color: #fff !important; font-size: 2rem; margin: 4px 0 6px 0; }}
.find-hero p {{ color: #e2e8f0 !important; margin: 0; font-size: 1rem; }}
.find-eyebrow {{ color: #bae6fd !important; letter-spacing: .14em; font-size: .72rem; font-weight: 700; }}
.find-empty {{
  text-align: center;
  border: 1px dashed {p['border_hover']};
  border-radius: 18px;
  padding: 44px 20px;
  margin-top: 18px;
  background: {p['card']};
  backdrop-filter: blur(10px);
  animation: doiFadeUp 0.55s ease both;
}}
.find-empty-icon {{ font-size: 2.6rem; color: {p['primary']}; animation: doiFloat 3.8s ease-in-out infinite; }}
.find-empty h3 {{ margin: 8px 0 4px 0; }}
.find-empty p {{ color: {p['muted']}; margin: 0; }}
.find-result-heading {{ display: flex; justify-content: space-between; align-items: center; margin: 22px 0 10px; }}
.find-result-heading h2 {{ margin: 2px 0; font-size: 1.55rem; }}
.find-result-heading p {{ color: {p['muted']}; margin: 0; }}

/* Sidebar & Radio Pills */
.stRadio > div {{ gap: 8px; }}
.stRadio label {{
  border: 1px solid {p['border']};
  border-radius: 10px;
  padding: 6px 12px;
  transition: transform 0.16s ease, border-color 0.2s ease, background 0.2s ease;
}}
.stRadio label:hover {{
  border-color: {p['border_hover']};
  transform: translateX(2px);
}}

/* Streamlit Alerts */
.stApp [data-testid="stAlert"] {{
  border-radius: 12px;
  animation: doiFadeUp 0.4s ease both;
}}
</style>
""", unsafe_allow_html=True)
