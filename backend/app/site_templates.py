"""Website templates for the public pharmacy pages.

Every pharmacy gets the "classic" template. Premium pharmacies can pick any of the ten from the
dashboard. A template only changes the look (colours, fonts, header and layout); the FSDA content
(licence, pharmacist, premises, current stock) is the same in all of them.

The chosen template is stored in Pharmacy.theme as {"template": "<id>"} (a JSON column, so no
migration). Older theme values from the colour picker have no "template" key and fall back to classic.

Each template has:
  vars     CSS custom properties read by site/base.html
  css      extra rules for things variables can't express (layout, nav style, fonts)
  swatch   a few colours the dashboard uses to draw a small preview card
"""

DEFAULT_TEMPLATE = "classic"

_SERIF = 'Georgia,"Times New Roman","Noto Serif Devanagari",serif'

TEMPLATES: dict[str, dict] = {
    "classic": {
        "name": "Classic Green",
        "description": "The standard Dawayein look: green header with tabs. Clear and familiar.",
        "theme_color": "#0F7B5F",
        "vars": {},
        "css": "",
        "swatch": {"header": "#0F7B5F", "header_text": "#ffffff", "bg": "#f9fafb", "card": "#ffffff", "accent": "#0F7B5F"},
    },
    "clinic": {
        "name": "Clinic Blue",
        "description": "White header with a blue stripe, underlined menu and soft shadows. Clean, hospital-like.",
        "theme_color": "#1d4ed8",
        "vars": {"--g": "#1d4ed8", "--gd": "#1e3a8a", "--hbg": "#ffffff", "--htx": "#0f172a", "--bg": "#f1f5f9",
                 "--tabon": "transparent"},
        "css": """header{border-top:6px solid var(--g);box-shadow:0 1px 0 var(--b)}header p{color:#475569}
nav.tabs a{color:#334155;border-radius:0;border-bottom:3px solid transparent}
nav.tabs a.on{color:var(--g);border-bottom-color:var(--g)}
.card{border:0;box-shadow:0 1px 3px rgba(15,23,42,.08),0 4px 12px rgba(15,23,42,.05)}""",
        "swatch": {"header": "#ffffff", "header_text": "#0f172a", "bg": "#f1f5f9", "card": "#ffffff", "accent": "#1d4ed8"},
    },
    "midnight": {
        "name": "Midnight",
        "description": "Dark background with bright teal highlights. Easy on the eyes at night.",
        "theme_color": "#0b1220",
        "vars": {"--g": "#2dd4bf", "--gd": "#5eead4", "--hbg": "#0b1220", "--htx": "#e2e8f0", "--bg": "#0f172a",
                 "--card": "#111c33", "--tx": "#e2e8f0", "--m": "#94a3b8", "--b": "#1e293b", "--th": "#16233f",
                 "--tabon": "#0f172a", "--btntx": "#042f2e", "--inp": "#0b1220"},
        "css": """nav.tabs a.on{color:var(--g)}
.st.current{background:#052e2b;border-color:#115e59;color:#99f6e4}.st.due{background:#0c2540;border-color:#1e3a5f;color:#bae6fd}
.st.overdue{background:#3b0d0d;border-color:#7f1d1d;color:#fecaca}.st.never{background:var(--card)}
.badge.verified{background:#064e3b;color:#a7f3d0}.badge.other{background:#1e293b;color:#cbd5e1}
.av-available{color:#6ee7b7}.av-low_stock{color:#fcd34d}.av-out_of_stock{color:#fca5a5}
.noimg{background:#1e293b}form.f input,form.f select{color:var(--tx);border-color:var(--b)}""",
        "swatch": {"header": "#0b1220", "header_text": "#e2e8f0", "bg": "#0f172a", "card": "#111c33", "accent": "#2dd4bf"},
    },
    "saffron": {
        "name": "Saffron",
        "description": "Warm orange gradient header, rounded pill menu and a cream background.",
        "theme_color": "#ea580c",
        "vars": {"--g": "#ea580c", "--gd": "#9a3412", "--hbg": "linear-gradient(120deg,#f97316,#f59e0b)",
                 "--bg": "#fffbf5", "--b": "#fde6cf", "--th": "#fff1e2"},
        "css": """header{padding-bottom:16px}nav.tabs a{border-radius:99px;background:rgba(255,255,255,.18)}
nav.tabs a.on{background:#fff;color:var(--gd)}.card{border-radius:16px}""",
        "swatch": {"header": "linear-gradient(120deg,#f97316,#f59e0b)", "header_text": "#ffffff", "bg": "#fffbf5",
                   "card": "#ffffff", "accent": "#ea580c"},
    },
    "herbal": {
        "name": "Herbal",
        "description": "Olive green and natural beige with classic serif headings. Calm and traditional.",
        "theme_color": "#4d7c0f",
        "vars": {"--g": "#4d7c0f", "--gd": "#365314", "--hbg": "#3f6212", "--bg": "#f7f5ee", "--b": "#e4dfcc",
                 "--th": "#efeadb", "--hfont": _SERIF, "--tabon": "#f7f5ee"},
        "css": """header h1{font-size:30px;letter-spacing:.2px}.card{border-radius:18px 4px 18px 4px}
.card h2{color:var(--gd)}""",
        "swatch": {"header": "#3f6212", "header_text": "#ffffff", "bg": "#f7f5ee", "card": "#ffffff", "accent": "#4d7c0f"},
    },
    "minimal": {
        "name": "Minimal",
        "description": "Black and white, lots of space, thin lines and no coloured header. Modern and simple.",
        "theme_color": "#111111",
        "vars": {"--g": "#111111", "--gd": "#111111", "--hbg": "#ffffff", "--htx": "#111111", "--bg": "#ffffff",
                 "--b": "#e5e5e5", "--th": "#fafafa", "--tabon": "transparent", "--r": "2px"},
        "css": """header{border-bottom:1px solid var(--b);padding-top:32px}header h1{font-size:30px;font-weight:800;letter-spacing:-.5px}
nav.tabs a{color:#737373;text-transform:uppercase;letter-spacing:.08em;font-size:13px;padding:10px 0;margin-right:20px}
nav.tabs a.on{color:#111;box-shadow:inset 0 -2px 0 #111}.card{border-width:0 0 1px;padding:20px 0;background:transparent}
.card h2{text-transform:uppercase;letter-spacing:.06em;font-size:14px}""",
        "swatch": {"header": "#ffffff", "header_text": "#111111", "bg": "#ffffff", "card": "#ffffff", "accent": "#111111"},
    },
    "lavender": {
        "name": "Lavender Care",
        "description": "Soft purple to pink gradient, very rounded cards and gentle shadows. Friendly and caring.",
        "theme_color": "#7c3aed",
        "vars": {"--g": "#7c3aed", "--gd": "#5b21b6", "--hbg": "linear-gradient(135deg,#7c3aed,#db2777)",
                 "--bg": "#faf5ff", "--b": "#ede9fe", "--th": "#f5f3ff", "--r": "20px", "--tabon": "#faf5ff"},
        "css": """header{padding-top:28px}.card{border:0;box-shadow:0 6px 24px rgba(124,58,237,.10)}
.btn{border-radius:99px}nav.tabs a{border-radius:16px 16px 0 0}""",
        "swatch": {"header": "linear-gradient(135deg,#7c3aed,#db2777)", "header_text": "#ffffff", "bg": "#faf5ff",
                   "card": "#ffffff", "accent": "#7c3aed"},
    },
    "heritage": {
        "name": "Heritage",
        "description": "Deep maroon with gold lines, serif lettering and a centred heading. Established family store feel.",
        "theme_color": "#7f1d1d",
        "vars": {"--g": "#7f1d1d", "--gd": "#7f1d1d", "--hbg": "#7f1d1d", "--bg": "#fdf8f0", "--b": "#e8d9b5",
                 "--th": "#f8efdc", "--hfont": _SERIF, "--font": _SERIF, "--tabon": "#fdf8f0"},
        "css": """header{text-align:center;border-bottom:4px double #d4a537}header h1{font-size:32px;color:#fde68a}
nav.tabs{justify-content:center}.card{border:1px solid var(--b);outline:1px solid var(--b);outline-offset:3px;border-radius:4px}
.card h2{color:var(--g);border-bottom:1px solid #d4a537;padding-bottom:6px}""",
        "swatch": {"header": "#7f1d1d", "header_text": "#fde68a", "bg": "#fdf8f0", "card": "#ffffff", "accent": "#d4a537"},
    },
    "coastal": {
        "name": "Coastal",
        "description": "Fresh teal and aqua with a curved header and centred menu. Bright and airy.",
        "theme_color": "#0e7490",
        "vars": {"--g": "#0e7490", "--gd": "#155e75", "--hbg": "linear-gradient(180deg,#0e7490,#06b6d4)",
                 "--bg": "#f0fdff", "--b": "#cdeff5", "--th": "#e6f9fc"},
        "css": """header{text-align:center;padding:28px 0 22px;border-radius:0 0 50% 50%/0 0 28px 28px}
nav.tabs{justify-content:center}nav.tabs a{border-radius:99px;border:1px solid rgba(255,255,255,.5)}
nav.tabs a.on{background:#fff;color:var(--gd)}.card{border-radius:14px}""",
        "swatch": {"header": "linear-gradient(180deg,#0e7490,#06b6d4)", "header_text": "#ffffff", "bg": "#f0fdff",
                   "card": "#ffffff", "accent": "#0e7490"},
    },
    "sidebar": {
        "name": "Modern Sidebar",
        "description": "Indigo side menu on computers (top menu on phones). Looks like a modern web app.",
        "theme_color": "#312e81",
        "vars": {"--g": "#4f46e5", "--gd": "#3730a3", "--hbg": "#1e1b4b", "--bg": "#f5f5fb", "--b": "#e0e0f0",
                 "--th": "#eef0fb", "--tabon": "rgba(255,255,255,.14)"},
        "css": """nav.tabs a.on{color:#fff}
@media(min-width:900px){body{display:grid;grid-template-columns:270px minmax(0,1fr);grid-auto-flow:row dense;align-items:start}
.demo,.preview{grid-column:1/-1}header{grid-column:1;grid-row:span 2;align-self:stretch;padding:28px 0;position:sticky;top:0;height:100vh;overflow:auto}
header .wrap{padding:0 20px}nav.tabs{flex-direction:column;margin-top:28px}nav.tabs a{border-radius:10px}
main.wrap,footer.wrap{grid-column:2;max-width:900px;margin:0;padding-left:32px;padding-right:32px;width:100%}main.wrap{padding-top:24px}}""",
        "swatch": {"header": "#1e1b4b", "header_text": "#ffffff", "bg": "#f5f5fb", "card": "#ffffff", "accent": "#4f46e5",
                   "layout": "sidebar"},
    },
}


def get(template_id: str | None) -> dict:
    t = TEMPLATES.get(template_id or "") or TEMPLATES[DEFAULT_TEMPLATE]
    return {"id": template_id if template_id in TEMPLATES else DEFAULT_TEMPLATE, **t}


def chosen_id(theme: dict | None, premium: bool) -> str:
    """The template a pharmacy's public pages use: its pick when on Premium, otherwise classic."""
    if premium and isinstance(theme, dict) and theme.get("template") in TEMPLATES:
        return theme["template"]
    return DEFAULT_TEMPLATE


def catalogue() -> list[dict]:
    return [{"id": k, "name": v["name"], "description": v["description"], "swatch": v["swatch"],
             "default": k == DEFAULT_TEMPLATE} for k, v in TEMPLATES.items()]
