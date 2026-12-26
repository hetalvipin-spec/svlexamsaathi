"""Accurate, topic-specific SVG diagrams for CBSE Class 11 IP (065) picture-based questions."""

from __future__ import annotations

import base64
import html
import re


def _esc(s: str) -> str:
    return html.escape(str(s), quote=True)


def _svg_wrap(title: str, subtitle: str, body: str, header_color: str = "#1E3A8A", accent: str = "#EEF2FF") -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="620" height="280" viewBox="0 0 620 280">'
        f'<defs>'
        f'<marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        f'<path d="M 0 1 L 10 5 L 0 9 z" fill="#334155"/></marker>'
        f'<marker id="arrBlue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        f'<path d="M 0 1 L 10 5 L 0 9 z" fill="{header_color}"/></marker>'
        f'<marker id="arrRed" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        f'<path d="M 0 1 L 10 5 L 0 9 z" fill="#DC2626"/></marker>'
        f'</defs>'
        f'<rect width="620" height="280" rx="12" fill="#F8FAFC" stroke="{header_color}" stroke-width="2.5"/>'
        f'<path d="M0 12 Q0 0 12 0 H608 Q620 0 620 12 V46 H0 Z" fill="{header_color}"/>'
        f'<text x="310" y="29" font-family="Arial, sans-serif" font-size="16" font-weight="bold" fill="#FFFFFF" text-anchor="middle">{_esc(title)}</text>'
        f'<rect x="16" y="56" width="588" height="196" rx="8" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.2"/>'
        f'{body}'
        f'<text x="310" y="269" font-family="Arial, sans-serif" font-size="11" fill="#64748B" text-anchor="middle">{_esc(subtitle)}</text>'
        f'</svg>'
    )


def _to_data_uri(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


def _box(x, y, w, h, label, sub="", fill="#EFF6FF", stroke="#1D4ED8", text_color="#0F172A", fs=13, rx=7, dash=""):
    da = f' stroke-dasharray="{dash}"' if dash else ""
    out = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="1.8"{da}/>'
    if sub:
        out += f'<text x="{x+w/2}" y="{y+h/2-4}" font-family="Arial, sans-serif" font-size="{fs}" font-weight="bold" fill="{text_color}" text-anchor="middle">{_esc(label)}</text>'
        out += f'<text x="{x+w/2}" y="{y+h/2+13}" font-family="Arial, sans-serif" font-size="10.5" fill="#475569" text-anchor="middle">{_esc(sub)}</text>'
    else:
        out += f'<text x="{x+w/2}" y="{y+h/2+5}" font-family="Arial, sans-serif" font-size="{fs}" font-weight="bold" fill="{text_color}" text-anchor="middle">{_esc(label)}</text>'
    return out


def _line(x1, y1, x2, y2, color="#334155", sw=2, marker="arr", dash=""):
    da = f' stroke-dasharray="{dash}"' if dash else ""
    mk = f' marker-end="url(#{marker})"' if marker else ""
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}"{da}{mk}/>'


def _text(x, y, txt, fs=12, color="#1E293B", bold=False, anchor="middle", mono=False):
    ff = "Consolas, monospace" if mono else "Arial, sans-serif"
    fw = "bold" if bold else "normal"
    return f'<text x="{x}" y="{y}" font-family="{ff}" font-size="{fs}" font-weight="{fw}" fill="{color}" text-anchor="{anchor}">{_esc(txt)}</text>'


def _terminal(x, y, w, h, title, lines, prompt_color="#4ADE80"):
    out = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="#0F172A" stroke="#334155" stroke-width="1.5"/>'
    out += f'<path d="M{x} {y+8} Q{x} {y} {x+8} {y} H{x+w-8} Q{x+w} {y} {x+w} {y+8} V{y+24} H{x} Z" fill="#1E293B"/>'
    out += f'<circle cx="{x+14}" cy="{y+12}" r="4" fill="#EF4444"/><circle cx="{x+28}" cy="{y+12}" r="4" fill="#F59E0B"/><circle cx="{x+42}" cy="{y+12}" r="4" fill="#22C55E"/>'
    out += _text(x + w / 2, y + 16, title, fs=11, color="#CBD5E1", bold=True)
    ly = y + 48
    for ln in lines:
        if isinstance(ln, tuple):
            col, txt = ln
        else:
            col, txt = prompt_color, ln
        out += _text(x + 18, ly, txt, fs=13.5, color=col, anchor="start", mono=True)
        ly += 24
    return out


def _table_svg(x, y, col_w, row_h, headers, rows, header_fill="#1E3A8A", hl_row=None, hl_col=None):
    out = ""
    cx = x
    for i, h in enumerate(headers):
        fill = "#D97706" if hl_col == i else header_fill
        out += f'<rect x="{cx}" y="{y}" width="{col_w[i]}" height="{row_h}" fill="{fill}" stroke="#334155" stroke-width="1"/>'
        out += _text(cx + col_w[i] / 2, y + row_h / 2 + 5, h, fs=12, color="#FFFFFF", bold=True)
        cx += col_w[i]
    cy = y + row_h
    for r_i, row in enumerate(rows):
        cx = x
        for c_i, val in enumerate(row):
            bg = "#FEF3C7" if (hl_row == r_i or hl_col == c_i) else ("#F8FAFC" if r_i % 2 else "#FFFFFF")
            out += f'<rect x="{cx}" y="{cy}" width="{col_w[c_i]}" height="{row_h}" fill="{bg}" stroke="#94A3B8" stroke-width="1"/>'
            out += _text(cx + col_w[c_i] / 2, cy + row_h / 2 + 5, val, fs=12, color="#0F172A", bold=(hl_row == r_i or hl_col == c_i))
            cx += col_w[c_i]
        cy += row_h
    return out


def _array_strip(x, y, items, cw=66, ch=40, top_idx=None, bot_idx=None, hl=None, label=""):
    out = ""
    if label:
        out += _text(x - 10, y + ch / 2 + 5, label, fs=13, color="#1E293B", bold=True, anchor="end", mono=True)
    for i, val in enumerate(items):
        bx = x + i * cw
        bg = "#FEF08A" if (hl and i in hl) else "#EFF6FF"
        st = "#D97706" if (hl and i in hl) else "#2563EB"
        out += f'<rect x="{bx}" y="{y}" width="{cw}" height="{ch}" fill="{bg}" stroke="{st}" stroke-width="1.6"/>'
        out += _text(bx + cw / 2, y + ch / 2 + 5, str(val), fs=14, color="#0F172A", bold=True, mono=True)
        if top_idx:
            out += _text(bx + cw / 2, y - 8, str(top_idx[i]), fs=11, color="#0369A1", bold=True, mono=True)
        if bot_idx:
            out += _text(bx + cw / 2, y + ch + 16, str(bot_idx[i]), fs=11, color="#B91C1C", bold=True, mono=True)
    return out


def _build_all_diagrams() -> list[tuple[str, str]]:
    """Return list of (normalized_prompt_substring, svg_data_uri) for all 111 IP(065) questions."""
    items: list[tuple[str, str]] = []

    def add(key_substr: str, title: str, subtitle: str, body: str, hc: str = "#1E3A8A"):
        items.append((key_substr, _to_data_uri(_svg_wrap(title, subtitle, body, header_color=hc))))

    # ================= CH 1: COMPUTER SYSTEM (#3150 - #3161) =================
    c1 = "#1F4E78"
    add(
        "standard IPO block diagram",
        "Ch 1: Block Diagram of a Computer (IPO)",
        "Identify the highlighted line connecting all four units (?)",
        _box(40, 92, 110, 56, "INPUT", "Keyboard / Mouse", "#DCFCE7", "#15803D")
        + _box(215, 76, 190, 88, "CPU", "CU + ALU + Registers", "#DBEAFE", "#1D4ED8")
        + _box(215, 184, 190, 52, "MEMORY", "RAM / ROM / Storage", "#FEF3C7", "#B45309")
        + _box(470, 92, 110, 56, "OUTPUT", "Monitor / Printer", "#FCE7F3", "#BE185D")
        + _line(150, 120, 213, 120, "#DC2626", 3, "arrRed")
        + _line(405, 120, 468, 120, "#DC2626", 3, "arrRed")
        + _line(298, 164, 298, 182, "#DC2626", 2.5, "arrRed")
        + _line(322, 182, 322, 164, "#DC2626", 2.5, "arrRed")
        + _box(44, 194, 130, 34, "? (3-line link)", "", "#FEE2E2", "#DC2626", "#B91C1C", 12, dash="4,3")
        + _line(174, 211, 212, 211, "#DC2626", 2, "arrRed"),
        c1,
    )
    add(
        "Inside the CPU block diagram",
        "Ch 1: CPU Internal Architecture",
        "Identify the highlighted unit performing +, -, *, / and <, >, ==",
        f'<rect x="130" y="68" width="360" height="172" rx="10" fill="#EFF6FF" stroke="{c1}" stroke-width="2" stroke-dasharray="6,3"/>'
        + _text(310, 88, "CPU (Central Processing Unit)", fs=13, color=c1, bold=True)
        + _box(156, 106, 135, 62, "CU", "Control Signals", "#E0E7FF", "#4338CA")
        + _box(329, 106, 135, 62, "?", "+ - * /  < > ==", "#FEF08A", "#CA8A04", "#92400E", 20)
        + _box(210, 186, 200, 40, "Registers (Fast Storage)", "", "#DCFCE7", "#15803D", "#14532D", 12)
        + _line(291, 137, 327, 137)
        + _line(396, 168, 360, 184)
        + _line(224, 168, 260, 184)
        + _line(40, 140, 128, 140) + _text(82, 132, "Input", fs=11, bold=True)
        + _line(490, 140, 580, 140) + _text(536, 132, "Output", fs=11, bold=True),
        c1,
    )
    add(
        "memory hierarchy pyramid",
        "Ch 1: Memory Hierarchy Pyramid",
        "Fastest & smallest at top → Largest & slowest at bottom",
        '<polygon points="310,68 258,108 362,108" fill="#1D4ED8" stroke="#fff" stroke-width="1.5"/>'
        + _text(310, 99, "Registers", fs=11, color="#fff", bold=True)
        + '<polygon points="258,110 362,110 400,148 220,148" fill="#FEF08A" stroke="#CA8A04" stroke-width="2"/>'
        + _text(310, 134, "?  (Fastest Buffer)", fs=12.5, color="#92400E", bold=True)
        + '<polygon points="220,150 400,150 442,188 178,188" fill="#3B82F6" stroke="#fff" stroke-width="1.5"/>'
        + _text(310, 174, "Primary Memory (RAM)", fs=12, color="#fff", bold=True)
        + '<polygon points="178,190 442,190 490,236 130,236" fill="#64748B" stroke="#fff" stroke-width="1.5"/>'
        + _text(310, 218, "Secondary Storage (HDD / SSD)", fs=12, color="#fff", bold=True)
        + _line(96, 224, 96, 78, "#15803D", 2.5) + _text(66, 152, "Faster", fs=11, color="#15803D", bold=True)
        + _line(524, 78, 524, 224, "#DC2626", 2.5) + _text(564, 152, "Larger", fs=11, color="#DC2626", bold=True),
        c1,
    )
    add(
        "Solid State Drive (SSD) differs from a Hard Disk Drive",
        "Ch 1: Storage Devices — HDD vs SSD",
        "Compare internal structure: spinning platters vs flash memory chips",
        # HDD
        _box(42, 74, 236, 162, "", "", "#F1F5F9", "#475569")
        + _text(160, 96, "HDD (Hard Disk Drive)", fs=13, bold=True)
        + '<circle cx="148" cy="160" r="46" fill="#CBD5E1" stroke="#475569" stroke-width="2"/>'
        + '<circle cx="148" cy="160" r="14" fill="#475569"/>'
        + '<line x1="210" y1="128" x2="164" y2="156" stroke="#DC2626" stroke-width="4"/>'
        + _text(160, 224, "Spinning disk + actuator arm", fs=10.5, color="#475569")
        # SSD
        + _box(342, 74, 236, 162, "", "", "#ECFDF5", "#059669")
        + _text(460, 96, "SSD (Solid State Drive)", fs=13, color="#065F46", bold=True)
        + _box(370, 118, 56, 36, "NAND", "", "#0F172A", "#059669", "#FFFFFF", 11)
        + _box(436, 118, 56, 36, "NAND", "", "#0F172A", "#059669", "#FFFFFF", 11)
        + _box(502, 118, 56, 36, "NAND", "", "#0F172A", "#059669", "#FFFFFF", 11)
        + _box(400, 166, 120, 32, "Controller IC", "", "#334155", "#059669", "#FFFFFF", 11)
        + _text(460, 224, "Solid-state flash chips", fs=10.5, color="#065F46"),
        c1,
    )
    add(
        "handheld barcode reader",
        "Ch 1: Supermarket Barcode Reader",
        "Classify the direction of data flow for this device",
        # Barcode
        '<rect x="70" y="96" width="136" height="92" rx="6" fill="#FFFFFF" stroke="#334155" stroke-width="1.5"/>'
        + "".join(f'<rect x="{84+i*10}" y="110" width="{4 if i%2 else 2}" height="52" fill="#0F172A"/>' for i in range(11))
        + _text(138, 178, "8901234567", fs=10, mono=True)
        # Laser beam
        + _line(210, 142, 266, 142, "#DC2626", 2.5, "arrRed", "5,3")
        # Scanner gun
        + '<polygon points="270,118 338,108 338,162 270,152" fill="#334155"/>'
        + '<rect x="308" y="156" width="22" height="58" rx="6" fill="#1E293B" transform="rotate(15 318 175)"/>'
        + _line(348, 138, 434, 138, "#15803D", 3, "arr")
        + _box(438, 106, 142, 68, "COMPUTER", "Receives Data", "#DBEAFE", "#1D4ED8")
        + _text(391, 128, "Data →", fs=11, color="#15803D", bold=True),
        c1,
    )
    add(
        "plotter shown printing architectural blueprints",
        "Ch 1: Wide-Format Plotter",
        "Classify this peripheral device based on direction of data flow",
        _box(42, 108, 140, 68, "COMPUTER", "CAD Blueprint", "#DBEAFE", "#1D4ED8")
        + _line(184, 142, 260, 142, "#15803D", 3, "arr")
        + _text(222, 131, "Vector →", fs=11, color="#15803D", bold=True)
        # Plotter body
        + '<rect x="266" y="88" width="290" height="72" rx="10" fill="#334155" stroke="#0F172A" stroke-width="2"/>'
        + '<rect x="292" y="100" width="238" height="16" rx="3" fill="#94A3B8"/>'
        + '<rect x="306" y="138" width="210" height="96" fill="#FFFFFF" stroke="#475569" stroke-width="1.5"/>'
        + '<rect x="328" y="154" width="100" height="58" fill="none" stroke="#2563EB" stroke-width="1.8"/>'
        + '<line x1="328" y1="184" x2="428" y2="184" stroke="#2563EB" stroke-width="1.5"/>'
        + '<circle cx="468" cy="182" r="24" fill="none" stroke="#059669" stroke-width="1.8"/>'
        + _text(411, 246, "Large-format Blueprint Paper", fs=11, color="#475569"),
        c1,
    )
    add(
        "three-line bus diagram",
        "Ch 1: Three-Line System Bus",
        "Which bus carries memory location addresses (unidirectional)?",
        _box(38, 86, 120, 132, "CPU", "Processor", "#DBEAFE", "#1D4ED8")
        + _box(462, 86, 120, 132, "MEMORY", "RAM / I/O", "#FEF3C7", "#B45309")
        + _line(160, 112, 460, 112, "#DC2626", 3, "arrRed")
        + _text(310, 103, "? Bus  (Unidirectional →)", fs=12, color="#DC2626", bold=True)
        + _line(160, 152, 460, 152, "#2563EB", 3, "arrBlue")
        + _line(460, 152, 160, 152, "#2563EB", 3, "arrBlue")
        + _text(310, 143, "Data Bus  (Bidirectional ↔)", fs=12, color="#1D4ED8", bold=True)
        + _line(160, 192, 460, 192, "#059669", 3, "arr")
        + _text(310, 183, "Control Bus  (Read / Write / Clock)", fs=12, color="#065F46", bold=True),
        c1,
    )
    add(
        "Operating System (",
        "Ch 1: Software Classification Tree",
        "Identify the category box containing Windows / Linux / macOS",
        _box(225, 68, 170, 38, "COMPUTER SOFTWARE", "", "#1E3A8A", "#1E3A8A", "#FFFFFF", 12)
        + _line(310, 106, 155, 132) + _line(310, 106, 465, 132)
        + _box(65, 134, 180, 42, "?", "Category A", "#FEF08A", "#CA8A04", "#92400E", 16)
        + _box(375, 134, 180, 42, "Application Software", "User Tasks", "#DCFCE7", "#15803D", "#14532D", 12)
        + _line(155, 176, 155, 198) + _line(465, 176, 465, 198)
        + _box(50, 200, 210, 36, "OS • Utilities • Drivers", "", "#EFF6FF", "#2563EB", "#1E293B", 11.5)
        + _box(360, 200, 210, 36, "Office • Browser • Games", "", "#F0FDF4", "#16A34A", "#1E293B", 11.5),
        c1,
    )
    add(
        "LibreOffice Calc or MS Excel",
        "Ch 1: Software Classification Tree",
        "Where do LibreOffice Calc and MS Excel belong?",
        _box(225, 68, 170, 38, "COMPUTER SOFTWARE", "", "#1E3A8A", "#1E3A8A", "#FFFFFF", 12)
        + _line(310, 106, 155, 132) + _line(310, 106, 465, 132)
        + _box(65, 134, 180, 40, "System Software", "OS, Drivers, Utilities", "#DBEAFE", "#1D4ED8", "#1E293B", 12)
        + _box(375, 134, 180, 40, "?", "Calc / Excel / Writer", "#FEF08A", "#CA8A04", "#92400E", 16)
        + _line(465, 174, 410, 198) + _line(465, 174, 520, 198)
        + _box(330, 200, 128, 36, "Spreadsheet", "Calc / Excel", "#F0FDF4", "#16A34A", "#14532D", 11)
        + _box(470, 200, 120, 36, "Customised", "School ERP", "#F1F5F9", "#64748B", "#334155", 11),
        c1,
    )
    add(
        "Free and Open Source Software (FOSS)",
        "Ch 1: FOSS — Free & Open Source Software",
        "Users receive full rights to study, modify, and redistribute",
        _box(50, 96, 145, 76, "VIEW", "Read Source Code", "#DBEAFE", "#1D4ED8")
        + _box(238, 96, 145, 76, "MODIFY", "Fix & Improve", "#DCFCE7", "#15803D")
        + _box(426, 96, 145, 76, "SHARE", "Redistribute Freely", "#FEF3C7", "#B45309")
        + _line(195, 134, 236, 134) + _line(383, 134, 424, 134)
        + _text(310, 212, "Examples: Python  •  Linux  •  LibreOffice  •  MySQL", fs=12.5, color="#1E293B", bold=True)
        + _text(310, 234, "Open Source License", fs=11, color="#64748B"),
        c1,
    )
    add(
        "1 Kilobyte (KB) in binary memory",
        "Ch 1: Binary Memory Units Chart",
        "Find the missing multiplier between Byte and Kilobyte (KB)",
        _box(36, 118, 92, 54, "1 Byte", "8 bits", "#E0E7FF", "#4338CA", "#1E1B4B", 12)
        + _line(128, 145, 162, 145) + _text(145, 134, "× ?", fs=11, color="#DC2626", bold=True)
        + _box(164, 118, 96, 54, "1 KB", "2¹⁰ Bytes", "#FEF08A", "#CA8A04", "#92400E", 12)
        + _line(260, 145, 294, 145) + _text(277, 134, "× 2¹⁰", fs=10, color="#334155")
        + _box(296, 118, 92, 54, "1 MB", "1024 KB", "#DBEAFE", "#1D4ED8", "#0F172A", 12)
        + _line(388, 145, 420, 145)
        + _box(422, 118, 86, 54, "1 GB", "1024 MB", "#DCFCE7", "#15803D", "#0F172A", 12)
        + _line(508, 145, 534, 145)
        + _box(536, 118, 56, 54, "1 TB", "", "#FCE7F3", "#BE185D", "#0F172A", 12)
        + _text(310, 212, "Hint: Binary memory uses powers of 2 (2¹⁰ = ?)", fs=12, color="#475569", bold=True),
        c1,
    )
    add(
        "retains BIOS startup instructions",
        "Ch 1: Motherboard — RAM vs ROM",
        "Which chip keeps BIOS startup instructions when power is OFF?",
        f'<rect x="64" y="72" width="492" height="162" rx="8" fill="#065F46" stroke="#064E3B" stroke-width="2"/>'
        + _text(310, 94, "MOTHERBOARD", fs=12, color="#A7F3D0", bold=True)
        + _box(94, 112, 160, 88, "Volatile Slot", "Cleared on Power Off", "#1E293B", "#94A3B8", "#E2E8F0", 12)
        + _box(356, 112, 170, 88, "?  Chip", "Non-Volatile (BIOS)", "#FEF08A", "#CA8A04", "#92400E", 16)
        + _text(310, 222, "Power OFF → Which chip keeps startup firmware?", fs=11.5, color="#ECFDF5", bold=True),
        c1,
    )

    # ================= CH 2: GETTING STARTED WITH PYTHON (#3162 - #3173) =================
    c2 = "#0F766E"
    add("Python's interactive mode", "Ch 2: Python Interactive Shell", "Identify the primary prompt shown before each command",
        _terminal(70, 68, 480, 170, "Python 3.12 Shell (Interactive Mode)", [
            ("#94A3B8", "Type 'help', 'copyright', or 'credits'"),
            ("#FACC15", "???   print('Hello Python')"),
            ("#FFFFFF", "Hello Python"),
            ("#FACC15", "???   2 + 3"),
            ("#FFFFFF", "5"),
        ]), c2)
    add("file extension is used when saving a Python script", "Ch 2: Saving a Python Script File", "Identify the file extension for Python scripts",
        _box(160, 84, 300, 126, "", "", "#F8FAFC", "#0F766E")
        + _box(184, 102, 252, 32, "Save As...", "", "#0F766E", "#0F766E", "#FFFFFF", 12)
        + _text(200, 166, "File name:", fs=12.5, anchor="start", bold=True)
        + _box(276, 146, 156, 32, "my_program.??", "", "#FEF08A", "#CA8A04", "#92400E", 13)
        + _text(310, 232, "Used by IDLE, Spyder, VS Code & Linux Terminal", fs=11.5, color="#475569"), c2)
    add("displays the output and interactive IPython", "Ch 2: Spyder IDE Layout", "Identify the bottom-right pane showing output & interactive prompt",
        _box(48, 72, 260, 162, "Editor Pane", "script.py  (Code)", "#EFF6FF", "#2563EB")
        + _box(322, 72, 250, 74, "Variable Explorer", "x = 10  |  name = 'A'", "#ECFDF5", "#059669")
        + _box(322, 160, 250, 74, "?  Pane", "In [1]:  Out[1]:  Hello!", "#FEF08A", "#CA8A04", "#92400E", 15), c2)
    add("shows all currently defined variables, their types", "Ch 2: Spyder IDE Layout", "Identify the top-right pane listing Name, Type, Size, and Value",
        _box(48, 72, 260, 162, "Editor Pane", "x = 10  |  msg = 'Hi'", "#EFF6FF", "#2563EB")
        + _box(322, 72, 250, 76, "?  Pane", "Name | Type | Size | Value", "#FEF08A", "#CA8A04", "#92400E", 15)
        + _box(322, 162, 250, 72, "IPython Console", "In [1]: runfile('app.py')", "#0F172A", "#334155", "#4ADE80", 12), c2)
    add("runs a script named hello.py from the Linux terminal", "Ch 2: Linux Terminal — Run Script", "Which command executes hello.py?",
        _terminal(70, 82, 480, 144, "bash — student@linux:~", [
            ("#4ADE80", "$ ls"),
            ("#E2E8F0", "hello.py   notes.txt"),
            ("#FACC15", "$ ___________________"),
            ("#FFFFFF", "Hello from Python!"),
        ]), c2)
    add('output of: print("Hello World")', "Ch 2: First Python Script", "Trace the output displayed on the console",
        _terminal(70, 82, 480, 144, "hello.py → Console Output", [
            ("#93C5FD", '>>> print("Hello World")'),
            ("#FACC15", "Output:  ?"),
        ]), c2)
    add("visual logo/mascot represents the free, open-source Python", "Ch 2: Python Language Symbol", "Identify the famous two-color mascot of Python",
        '<circle cx="310" cy="152" r="68" fill="#EFF6FF" stroke="#CBD5E1" stroke-width="2"/>'
        + '<path d="M278 134 C278 106 334 106 334 134 L334 150 L292 150 L292 158 L342 158 C342 174 278 174 278 148 Z" fill="#3776AB"/>'
        + '<circle cx="294" cy="122" r="4" fill="#FFFFFF"/>'
        + '<path d="M342 170 C342 198 286 198 286 170 L286 154 L328 154 L328 146 L278 146 C278 130 342 130 342 156 Z" fill="#FFD43B"/>'
        + '<circle cx="326" cy="182" r="4" fill="#FFFFFF"/>'
        + _text(310, 240, "Blue & Yellow Emblem", fs=11.5, color="#475569", bold=True), c2)
    add("interactive mode, typing 2 + 3", "Ch 2: Interactive Mode Evaluation", "Expression typed directly at >>> prompt",
        _terminal(90, 86, 440, 134, "Python Interactive Mode", [
            ("#4ADE80", ">>> 2 + 3"),
            ("#FACC15", "?"),
        ]), c2)
    add("display the result of 2 + 3 you must use", "Ch 2: Script Mode Output", "Compare script mode with vs without explicit display function",
        _box(48, 86, 244, 132, "2 + 3", "Evaluates silently — NO output!", "#FEF2F2", "#DC2626", "#991B1B", 18)
        + _box(328, 86, 244, 132, "?(2 + 3)", "Displays 5 in output window", "#ECFDF5", "#059669", "#065F46", 18), c2)
    add("runs an open script in IDLE", "Ch 2: Python IDLE Menu Bar", "Which menu runs an open .py script?",
        _box(60, 82, 500, 38, "File   Edit   Format   [ ? ]   Options   Window   Help", "", "#E2E8F0", "#64748B", "#0F172A", 13)
        + _box(242, 122, 160, 74, "Python Shell", "_______  (F5)", "#FFFFFF", "#0F766E", "#0F172A", 12)
        + _text(310, 224, "Keyboard shortcut shown: F5", fs=12, color="#0F766E", bold=True), c2)
    add("default Python distribution downloaded from python.org", "Ch 2: Official Python Distribution", "Downloaded from python.org (implemented in C)",
        _box(100, 96, 175, 86, "python.org", "Default Installer", "#DBEAFE", "#1D4ED8")
        + _line(277, 139, 343, 139)
        + _box(345, 96, 175, 86, "?", "Written in C", "#FEF08A", "#CA8A04", "#92400E", 20), c2)
    add("prompt appears in interactive mode for continuation", "Ch 2: Multi-line Continuation Prompt", "Identify the secondary prompt shown inside an indented block",
        _terminal(90, 80, 440, 148, "Python Shell — Multi-line Block", [
            ("#4ADE80", ">>> if True:"),
            ("#FACC15", "???     print('Hi')"),
            ("#FACC15", "???"),
            ("#FFFFFF", "Hi"),
        ]), c2)

    # ================= CH 3: PYTHON FUNDAMENTALS (#3174 - #3183) =================
    c3 = "#4338CA"
    add("token diagram: x = 10 + 5, which token is '10'", "Ch 3: Python Token Breakdown", "Classify the highlighted token '10'",
        _box(92, 108, 70, 56, "x", "Identifier", "#DBEAFE", "#2563EB")
        + _box(182, 108, 70, 56, "=", "Operator", "#E0E7FF", "#4338CA")
        + _box(272, 108, 80, 56, "10", "?", "#FEF08A", "#CA8A04", "#92400E", 18)
        + _box(372, 108, 70, 56, "+", "Operator", "#E0E7FF", "#4338CA")
        + _box(462, 108, 70, 56, "5", "Literal", "#DCFCE7", "#15803D")
        + _text(310, 206, "Statement:  x = 10 + 5", fs=14, mono=True, bold=True), c3)
    add("which token is 'x'", "Ch 3: Python Token Breakdown", "Classify the highlighted token 'x'",
        _box(92, 108, 76, 56, "x", "?", "#FEF08A", "#CA8A04", "#92400E", 18)
        + _box(188, 108, 70, 56, "=", "Operator", "#E0E7FF", "#4338CA")
        + _box(278, 108, 76, 56, "10", "Literal", "#DCFCE7", "#15803D")
        + _box(374, 108, 70, 56, "+", "Operator", "#E0E7FF", "#4338CA")
        + _box(464, 108, 70, 56, "5", "Literal", "#DCFCE7", "#15803D")
        + _text(310, 206, "Statement:  x = 10 + 5", fs=14, mono=True, bold=True), c3)
    add("x pointing to int 10, then re-pointing to str", "Ch 3: Variable Re-binding in Python", "Variable 'x' switches object type at runtime",
        _box(58, 118, 92, 54, "x", "Variable", "#E0E7FF", "#4338CA", "#1E1B4B", 18)
        + _line(150, 134, 290, 102, "#94A3B8", 2, "arr", "5,4")
        + _box(294, 78, 148, 48, "10", "type: int", "#F1F5F9", "#94A3B8", "#64748B", 15)
        + _line(150, 154, 290, 186, "#059669", 3, "arr")
        + _box(294, 162, 148, 48, '"Hello"', "type: str", "#DCFCE7", "#059669", "#065F46", 15)
        + _text(510, 148, "Type=?", fs=14, color="#B45309", bold=True), c3)
    add("print('A', 'B', sep='-')", "Ch 3: print() Separator Parameter", "Trace the exact output produced",
        _terminal(90, 86, 440, 132, "Python Console", [
            ("#93C5FD", ">>> print('A', 'B', sep='-')"),
            ("#FACC15", "Output:  ?"),
        ]), c3)
    add("print('Hi', end='!') followed by print('All')", "Ch 3: print() end Parameter", "Two print() calls with custom end='!'",
        _terminal(80, 80, 460, 146, "Python Script Output", [
            ("#93C5FD", "print('Hi', end='!')"),
            ("#93C5FD", "print('All')"),
            ("#FACC15", "Output:  ?"),
        ]), c3)
    add("Lines starting with # in a Python barebones", "Ch 3: Python Program Barebones", "Identify the line starting with #",
        _box(70, 74, 480, 160, "", "", "#0F172A", "#334155")
        + _text(96, 106, "# Calculate area of circle   <--  ?", fs=13, color="#FACC15", anchor="start", mono=True)
        + _text(96, 136, "def area(r):                 # function", fs=13, color="#93C5FD", anchor="start", mono=True)
        + _text(96, 164, "    return 3.14 * r * r      # return", fs=13, color="#E2E8F0", anchor="start", mono=True)
        + _text(96, 196, "print(area(5))               # call", fs=13, color="#4ADE80", anchor="start", mono=True), c3)
    add("input('Age: ') always returns", "Ch 3: input() Data Flow", "What data type always comes out of input()?",
        _box(42, 114, 128, 60, "User Types", "e.g.  16", "#DBEAFE", "#1D4ED8")
        + _line(170, 144, 232, 144)
        + _box(236, 114, 148, 60, "input('Age: ')", "Built-in Function", "#E0E7FF", "#4338CA")
        + _line(384, 144, 444, 144)
        + _box(448, 114, 128, 60, "Type: ?", "Return Value", "#FEF08A", "#CA8A04", "#92400E", 16), c3)
    add("inserts a newline inside a string", "Ch 3: Escape Sequences in Strings", "Which escape code breaks Line 1 and Line 2?",
        _box(74, 96, 200, 74, '"Line1 ?? Line2"', "Python String", "#EFF6FF", "#4338CA", "#0F172A", 14)
        + _line(276, 133, 344, 133)
        + _terminal(346, 86, 200, 96, "Output", [("#FFFFFF", "Line1"), ("#FFFFFF", "Line2")]), c3)
    add("a, b = b, a visually swaps", "Ch 3: Tuple Unpacking Swap", "Simultaneous swap without extra temp box",
        _box(92, 92, 110, 56, "a = 10", "Before", "#DBEAFE", "#1D4ED8")
        + _box(92, 166, 110, 56, "b = 20", "Before", "#FCE7F3", "#BE185D")
        + _line(204, 120, 412, 194, "#1D4ED8", 2.5, "arrBlue")
        + _line(204, 194, 412, 120, "#BE185D", 2.5, "arrRed")
        + _text(310, 102, "a, b = b, a", fs=14, color="#0F172A", bold=True, mono=True)
        + _box(416, 92, 110, 56, "a = 20", "After", "#FCE7F3", "#BE185D")
        + _box(416, 166, 110, 56, "b = 10", "After", "#DBEAFE", "#1D4ED8"), c3)
    add("Spaces before statements inside an if/for block", "Ch 3: Python Code Block Structure", "Identify the highlighted leading spaces",
        _box(90, 80, 440, 148, "", "", "#0F172A", "#334155")
        + _text(118, 118, "if marks >= 33:", fs=14, color="#93C5FD", anchor="start", mono=True)
        + '<rect x="118" y="132" width="44" height="26" fill="#FACC15" opacity="0.45"/>'
        + _text(164, 150, 'print("Pass")', fs=14, color="#FFFFFF", anchor="start", mono=True)
        + '<rect x="118" y="164" width="44" height="26" fill="#FACC15" opacity="0.45"/>'
        + _text(164, 182, 'grade = "C"', fs=14, color="#FFFFFF", anchor="start", mono=True)
        + _text(140, 212, "4 spaces = ?", fs=11.5, color="#FACC15", bold=True), c3)

    # ================= CH 4: DATA HANDLING (#3184 - #3193) =================
    c4 = "#7C3AED"
    add("Immutable types (int, float, str, tuple)", "Ch 4: Immutable Types (Locked Box)", "Once created in memory, can the value inside be changed?",
        _box(90, 88, 190, 120, "LOCKED BOX", "int, float, str, tuple", "#FEF2F2", "#DC2626", "#991B1B", 14)
        + _text(310, 152, "VS", fs=16, bold=True, color="#475569")
        + _box(340, 88, 190, 120, "OPEN BOX", "list, dict", "#ECFDF5", "#059669", "#065F46", 14)
        + _text(185, 228, "Cannot modify in place", fs=11, color="#991B1B")
        + _text(435, 228, "Can modify in place", fs=11, color="#065F46"), c4)
    add("Which types are shown as mutable (open box)", "Ch 4: Mutable vs Immutable Types", "Identify which types belong in the highlighted open box (?)",
        _box(90, 92, 190, 114, "LOCKED", "int • float • str • tuple", "#F1F5F9", "#64748B", "#334155", 13)
        + _box(340, 92, 190, 114, "OPEN BOX  ?", "Mutable Types", "#FEF08A", "#CA8A04", "#92400E", 16), c4)
    add("id(a) == id(b) diagram", "Ch 4: Variable Identity in Memory", "Both labels point to the exact same object address",
        _box(70, 88, 90, 44, "a", "", "#DBEAFE", "#1D4ED8", "#0F172A", 16)
        + _box(70, 162, 90, 44, "b", "", "#DBEAFE", "#1D4ED8", "#0F172A", 16)
        + _line(160, 110, 316, 146, "#7C3AED", 2.5, "arr")
        + _line(160, 184, 316, 150, "#7C3AED", 2.5, "arr")
        + _box(320, 106, 220, 86, "Object: [1, 2, 3]", "addr: 140234880", "#F3E8FF", "#7C3AED", "#4C1D95", 15)
        + _text(310, 226, "a is b  →  checks ?", fs=13, color="#4C1D95", bold=True, mono=True), c4)
    add("very top of Python's operator precedence pyramid", "Ch 4: Operator Precedence Pyramid", "Highest priority sits at the very top (?)",
        '<polygon points="310,66 250,104 370,104" fill="#FEF08A" stroke="#CA8A04" stroke-width="2"/>'
        + _text(310, 96, "?", fs=16, color="#92400E", bold=True)
        + '<polygon points="250,106 370,106 410,140 210,140" fill="#7C3AED" stroke="#fff" stroke-width="1"/>'
        + _text(310, 128, "**  (Exponent)", fs=11.5, color="#fff", bold=True)
        + '<polygon points="210,142 410,142 452,176 168,176" fill="#6366F1" stroke="#fff" stroke-width="1"/>'
        + _text(310, 164, "*   /   //   %", fs=11.5, color="#fff", bold=True)
        + '<polygon points="168,178 452,178 492,212 128,212" fill="#3B82F6" stroke="#fff" stroke-width="1"/>'
        + _text(310, 200, "+   -", fs=11.5, color="#fff", bold=True)
        + '<polygon points="128,214 492,214 530,242 90,242" fill="#64748B" stroke="#fff" stroke-width="1"/>'
        + _text(310, 232, "and   or   not   (Comparisons)", fs=11, color="#fff", bold=True), c4)
    add("7 / 2 vs 7 // 2", "Ch 4: True Division vs Floor Division", "Compare both division operators in Python",
        _box(70, 94, 210, 108, "7 / 2", "True Division → ?", "#DBEAFE", "#1D4ED8", "#1E3A8A", 22)
        + _box(340, 94, 210, 108, "7 // 2", "Floor Division → ?", "#DCFCE7", "#15803D", "#14532D", 22), c4)
    add("17 % 5 evaluate to", "Ch 4: Modulus Operator (%)", "Find the remainder after dividing 17 by 5",
        _box(70, 96, 150, 88, "17 ÷ 5", "Quotient = 3", "#EFF6FF", "#7C3AED", "#0F172A", 18)
        + _line(222, 140, 292, 140)
        + _box(296, 96, 250, 88, "17 % 5  =  ?", "Remainder only", "#FEF08A", "#CA8A04", "#92400E", 22), c4)
    add("Converting int 5 to float 5.0 automatically", "Ch 4: Type Conversion in Python", "Python promotes int to float automatically in mixed arithmetic",
        _box(50, 104, 110, 68, "5", "int", "#DBEAFE", "#1D4ED8", "#0F172A", 20)
        + _text(182, 144, "+", fs=22, bold=True)
        + _box(204, 104, 110, 68, "2.5", "float", "#FCE7F3", "#BE185D", "#0F172A", 20)
        + _line(316, 138, 376, 138)
        + _box(380, 104, 190, 68, "5.0 + 2.5 = 7.5", "Auto conversion = ?", "#FEF08A", "#CA8A04", "#92400E", 15), c4)
    add("math.ceil(4.2) and math.floor(4.8)", "Ch 4: math.ceil() vs math.floor()", "Number line showing 4.2 rounding UP and 4.8 rounding DOWN",
        _line(80, 162, 540, 162, "#334155", 2.5, "arr")
        + _text(140, 186, "4", fs=14, bold=True) + '<circle cx="140" cy="162" r="5" fill="#334155"/>'
        + _text(500, 186, "5", fs=14, bold=True) + '<circle cx="500" cy="162" r="5" fill="#334155"/>'
        + '<circle cx="212" cy="162" r="7" fill="#DC2626"/>' + _text(212, 142, "4.2", fs=12, color="#DC2626", bold=True)
        + '<path d="M212,152 Q356,74 496,152" fill="none" stroke="#DC2626" stroke-width="2" marker-end="url(#arrRed)"/>'
        + _text(356, 98, "math.ceil(4.2) → ?", fs=12, color="#DC2626", bold=True)
        + '<circle cx="428" cy="162" r="7" fill="#15803D"/>' + _text(428, 142, "4.8", fs=12, color="#15803D", bold=True)
        + '<path d="M428,172 Q284,238 144,172" fill="none" stroke="#15803D" stroke-width="2" marker-end="url(#arr)"/>'
        + _text(284, 224, "math.floor(4.8) → ?", fs=12, color="#15803D", bold=True), c4)
    add("division by zero (10 / 0)", "Ch 4: Types of Program Errors", "Code compiles cleanly, crashes during execution",
        _terminal(90, 82, 440, 144, "Execution Trace", [
            ("#93C5FD", ">>> x = 10 / 0"),
            ("#F87171", "ZeroDivisionError: division by zero"),
            ("#FACC15", "Error Category:  ?"),
        ]), c4)
    add("average as a + b / 2 instead of (a + b) / 2", "Ch 4: Types of Program Errors", "Runs without crashing, produces wrong answer",
        _box(60, 92, 230, 98, "avg = a + b / 2", "a=10, b=20 → outputs 20.0", "#FEF2F2", "#DC2626", "#991B1B", 14)
        + _box(330, 92, 230, 98, "Expected: 15.0", "(a + b) / 2", "#ECFDF5", "#059669", "#065F46", 14)
        + _text(310, 224, "No crash, wrong output → Error Type = ?", fs=12.5, color="#7C3AED", bold=True), c4)

    # ================= CH 5: FLOW OF CONTROL (#3194 - #3204) =================
    c5 = "#B45309"
    add("diamond shape in a Python flowchart", "Ch 5: Flowchart Symbols", "Identify what the highlighted diamond shape represents",
        _box(48, 118, 110, 48, "Start / End", "", "#DCFCE7", "#15803D", "#14532D", 11, rx=22)
        + _box(190, 118, 120, 48, "Process", "x = x + 1", "#DBEAFE", "#1D4ED8", "#0F172A", 11, rx=4)
        + '<polygon points="415,82 486,142 415,202 344,142" fill="#FEF08A" stroke="#CA8A04" stroke-width="2.5"/>'
        + _text(415, 146, "?", fs=22, color="#92400E", bold=True)
        + _text(516, 136, "True", fs=11, color="#15803D", bold=True)
        + _text(415, 224, "False", fs=11, color="#DC2626", bold=True), c5)
    add("looping arrow returning back above the diamond", "Ch 5: Control Flow Diagram", "Repeating back above the condition represents what construct?",
        '<polygon points="310,82 372,124 310,166 248,124" fill="#FEF3C7" stroke="#B45309" stroke-width="2"/>'
        + _text(310, 128, "cond?", fs=12, bold=True)
        + _line(310, 166, 310, 188) + _box(248, 190, 124, 38, "Body", "", "#DBEAFE", "#1D4ED8", "#0F172A", 12)
        + '<path d="M248,209 H168 V74 H304" fill="none" stroke="#DC2626" stroke-width="2.8" marker-end="url(#arrRed)"/>'
        + _text(114, 146, "Repeat  ?", fs=13, color="#DC2626", bold=True), c5)
    add("if-else structure, when the condition evaluates to False", "Ch 5: if–else Branching Flow", "Follow the False branch arrow",
        '<polygon points="310,74 378,112 310,150 242,112" fill="#FEF3C7" stroke="#B45309" stroke-width="2"/>'
        + _text(310, 116, "Condition?", fs=12, bold=True)
        + _line(242, 112, 150, 112) + _line(150, 112, 150, 166) + _text(196, 102, "True", fs=11, color="#15803D", bold=True)
        + _line(378, 112, 470, 112) + _line(470, 112, 470, 166) + _text(424, 102, "False", fs=11, color="#DC2626", bold=True)
        + _box(82, 170, 136, 48, "if block", "", "#DCFCE7", "#15803D")
        + _box(402, 170, 136, 48, "? block", "False path", "#FEF08A", "#CA8A04", "#92400E", 14), c5)
    add("list(range(5))", "Ch 5: range(stop) Sequence", "Starts at 0, stops BEFORE 5",
        _array_strip(145, 118, ["0", "?", "?", "?", "?"], label="range(5):", hl=[1, 2, 3, 4])
        + _text(310, 198, "stop = 5 is excluded", fs=12, color="#B45309", bold=True), c5)
    add("list(range(2, 10, 2))", "Ch 5: range(start, stop, step)", "start = 2, stop = 10 (excluded), step = +2",
        _array_strip(155, 118, ["2", "?", "?", "?"], label="range:", hl=[1, 2, 3])
        + _text(310, 198, "Hop by +2 starting from 2, stop before 10", fs=12, color="#B45309", bold=True), c5)
    add("entry-controlled loop checks its condition", "Ch 5: while Loop (Entry-Controlled)", "Notice WHERE the diamond sits relative to the body",
        '<polygon points="310,72 380,108 310,144 240,108" fill="#FEF08A" stroke="#CA8A04" stroke-width="2"/>'
        + _text(310, 112, "Check Cond?", fs=12, bold=True)
        + _line(310, 144, 310, 176) + _text(334, 162, "True", fs=11, color="#15803D", bold=True)
        + _box(240, 178, 140, 44, "Loop Body", "", "#DBEAFE", "#1D4ED8")
        + '<path d="M240,200 H175 V108 H238" fill="none" stroke="#334155" stroke-width="2" marker-end="url(#arr)"/>'
        + _line(380, 108, 490, 108) + _text(435, 98, "False → Exit", fs=11, color="#DC2626", bold=True), c5)
    add("loop iterating over each item of a sequence [10, 20, 30]", "Ch 5: Sequence Iteration Loop", "Visits each item in [10, 20, 30] one by one",
        _array_strip(200, 96, [10, 20, 30], cw=74, ch=42, hl=[0])
        + _line(237, 140, 237, 178) + _line(311, 140, 311, 178) + _line(385, 140, 385, 178)
        + _box(170, 180, 280, 46, "___ x in [10, 20, 30]:", "Which loop keyword?", "#FEF08A", "#CA8A04", "#92400E", 14), c5)
    add("while loop whose condition never becomes False", "Ch 5: Non-Terminating while Loop", "Condition stays True forever — no exit path!",
        '<polygon points="310,80 382,118 310,156 238,118" fill="#FEE2E2" stroke="#DC2626" stroke-width="2"/>'
        + _text(310, 122, "while True:", fs=12, color="#991B1B", bold=True, mono=True)
        + _line(310, 156, 310, 184) + _box(240, 186, 140, 40, "Runs Forever", "", "#FEF2F2", "#DC2626")
        + '<path d="M240,206 H156 V118 H236" fill="none" stroke="#DC2626" stroke-width="3" marker-end="url(#arrRed)"/>'
        + _text(490, 148, "Name = ?", fs=14, color="#B91C1C", bold=True), c5)
    add("if statement placed inside another if/else", "Ch 5: Control Block Structure", "One decision block placed inside another",
        f'<rect x="96" y="74" width="428" height="160" rx="8" fill="#EFF6FF" stroke="#1D4ED8" stroke-width="2"/>'
        + _text(118, 98, "if cond_1:", fs=13, color="#1D4ED8", bold=True, anchor="start", mono=True)
        + f'<rect x="148" y="114" width="340" height="96" rx="8" fill="#FEF08A" stroke="#CA8A04" stroke-width="2"/>'
        + _text(168, 142, "if cond_2:", fs=13, color="#92400E", bold=True, anchor="start", mono=True)
        + _text(194, 172, 'print("Inner")', fs=12.5, color="#0F172A", anchor="start", mono=True)
        + _text(318, 198, "Pattern Name = ?", fs=12, color="#92400E", bold=True), c5)
    add("empty/null statement does nothing in Python", "Ch 5: Null / Placeholder Statement", "Prevents IndentationError while doing nothing",
        _box(120, 88, 380, 128, "", "", "#0F172A", "#334155")
        + _text(154, 130, "if x > 0:", fs=15, color="#93C5FD", anchor="start", mono=True)
        + _text(194, 166, "____   # does nothing", fs=15, color="#FACC15", anchor="start", mono=True)
        + _text(154, 198, "print('Next line')", fs=14, color="#4ADE80", anchor="start", mono=True), c5)
    add("list(range(5, 0, -1))", "Ch 5: Reverse range()", "start = 5, stop = 0 (excluded), step = -1",
        _array_strip(145, 118, ["5", "?", "?", "?", "?"], label="range:", hl=[1, 2, 3, 4])
        + _text(310, 198, "Counts backwards by -1, stops before 0", fs=12, color="#B45309", bold=True), c5)

    # ================= CH 6: LIST MANIPULATION (#3205 - #3215) =================
    c6 = "#0369A1"
    add("L = ['P','Y','T','H','O','N']", "Ch 6: Positive & Negative List Indexing", "Find L[0] (start) and L[-1] (end)",
        _array_strip(130, 118, ["'P'", "'Y'", "'T'", "'H'", "'O'", "'N'"], cw=62, ch=46,
                     top_idx=[0, 1, 2, 3, 4, 5], bot_idx=[-6, -5, -4, -3, -2, -1], hl=[0, 5], label="L ="), c6)
    add("L = [10, 20, 30, 40, 50], what does L[1:4]", "Ch 6: List Slicing L[1:4]", "Start index 1 (included) to stop index 4 (excluded)",
        _array_strip(155, 116, [10, 20, 30, 40, 50], cw=66, ch=44,
                     top_idx=[0, 1, 2, 3, 4], hl=[1, 2, 3], label="L =")
        + _text(310, 200, "L[1:4] → Highlighted slice", fs=13, color="#0369A1", bold=True, mono=True), c6)
    add("L[::-1] do to any list", "Ch 6: Negative Step Slicing L[::-1]", "Step = -1 traverses from end to start",
        _array_strip(175, 96, ["A", "B", "C", "D"], cw=68, ch=42, label="L =")
        + '<path d="M412,158 H208" fill="none" stroke="#DC2626" stroke-width="3" marker-end="url(#arrRed)"/>'
        + _text(310, 186, "L[::-1]  →  ?", fs=14, color="#B91C1C", bold=True, mono=True), c6)
    add("TRUE independent copy of list A", "Ch 6: Shallow Alias vs True Copy", "Alias shares same box; True Copy creates a second independent list",
        _box(42, 82, 250, 146, "", "", "#FEF2F2", "#DC2626")
        + _text(167, 106, "B = A  (Alias — Same List)", fs=12, color="#991B1B", bold=True)
        + _box(68, 128, 70, 32, "A", "", "#FFF", "#DC2626", "#000", 12)
        + _box(68, 170, 70, 32, "B", "", "#FFF", "#DC2626", "#000", 12)
        + _box(176, 148, 96, 36, "[1, 2, 3]", "", "#FEE2E2", "#DC2626", "#000", 12)
        + _line(138, 144, 174, 162) + _line(138, 186, 174, 170)
        + _box(328, 82, 250, 146, "", "", "#ECFDF5", "#059669")
        + _text(453, 106, "True Copy  (Syntax = ?)", fs=12, color="#065F46", bold=True)
        + _box(352, 128, 60, 32, "A", "", "#FFF", "#059669", "#000", 12)
        + _box(450, 128, 98, 32, "[1, 2, 3]", "", "#DCFCE7", "#059669", "#000", 12)
        + _line(412, 144, 448, 144)
        + _box(352, 174, 60, 32, "B", "", "#FFF", "#059669", "#000", 12)
        + _box(450, 174, 98, 32, "[1, 2, 3]", "", "#DCFCE7", "#059669", "#000", 12)
        + _line(412, 190, 448, 190), c6)
    add("M = [[1, 2], [3, 4]], what is M[1][0]", "Ch 6: 2D Nested List M", "Row index 1, Column index 0",
        _table_svg(215, 92, [95, 95], 50, ["Col 0", "Col 1"], [["1", "2"], ["3", "4"]], header_fill="#0369A1")
        + _text(192, 166, "Row 0", fs=12, color="#475569", anchor="end", bold=True)
        + _text(192, 214, "Row 1", fs=12, color="#D97706", anchor="end", bold=True)
        + '<rect x="215" y="192" width="95" height="50" fill="none" stroke="#DC2626" stroke-width="3"/>', c6)
    add("single item to the end uses append()", "Ch 6: append() vs ?()", "Compare adding one item vs merging multiple items",
        _box(42, 86, 250, 134, "L.append(x)", "[1,2] + x → [1,2,x]", "#DBEAFE", "#1D4ED8", "#0F172A", 15)
        + _box(328, 86, 250, 134, "L.?( [3, 4] )", "[1,2] → [1,2,3,4]", "#FEF08A", "#CA8A04", "#92400E", 15), c6)
    add("L.insert(1, 99)", "Ch 6: List Method — L.insert(1, 99)", "99 is placed at index 1 and later items shift right",
        _array_strip(155, 86, [10, 20, 30], cw=80, ch=38, top_idx=[0, 1, 2], label="Before:")
        + _line(275, 126, 275, 152, "#DC2626", 2.5, "arrRed")
        + _array_strip(155, 156, [10, "99", 20, 30], cw=80, ch=38, top_idx=[0, 1, 2, 3], hl=[1], label="After:"), c6)
    add("removes an item by its INDEX and returns it", "Ch 6: Removing Items from a List", "Removes element at given INDEX and returns the value",
        _array_strip(155, 98, ["'a'", "'b'", "'c'", "'d'"], cw=72, ch=42, top_idx=[0, 1, 2, 3], hl=[1], label="L =")
        + _line(263, 142, 263, 184, "#DC2626", 2.5, "arrRed")
        + _box(170, 186, 280, 42, "Method: L.?(1)  →  returns 'b'", "", "#FEF08A", "#CA8A04", "#92400E", 13.5), c6)
    add("[1, 2] + [3, 4] produce", "Ch 6: List Concatenation (+)", "Joins two lists end-to-end",
        _array_strip(70, 118, [1, 2], cw=56, ch=42)
        + _text(204, 145, "+", fs=22, bold=True)
        + _array_strip(226, 118, [3, 4], cw=56, ch=42)
        + _line(342, 139, 392, 139)
        + _box(396, 114, 166, 50, "Result = ?", "", "#FEF08A", "#CA8A04", "#92400E", 16), c6)
    add("[1, 2] * 3 produce", "Ch 6: List Replication (*)", "Repeats list elements 3 times",
        _array_strip(90, 118, [1, 2], cw=60, ch=42)
        + _text(234, 145, "× 3", fs=20, bold=True)
        + _line(276, 139, 336, 139)
        + _box(340, 114, 210, 50, "Result = ?", "", "#FEF08A", "#CA8A04", "#92400E", 16), c6)
    add("returns a NEW sorted list leaving the original", "Ch 6: In-place sort() vs New Copy", "Which leaves original list L unchanged?",
        _box(48, 92, 240, 118, "L.sort()", "Modifies L directly (None)", "#FEF2F2", "#DC2626", "#991B1B", 16)
        + _box(332, 92, 240, 118, "?(L)", "Returns NEW sorted list", "#FEF08A", "#CA8A04", "#92400E", 18), c6)

    # ================= CH 7: DICTIONARIES (#3216 - #3225) =================
    c7 = "#059669"
    add("d = {'a': 1, 'b': 2}, elements are accessed using", "Ch 7: Dictionary Key → Value Mapping", "Unlike lists (index 0,1...), dictionaries look up values using:",
        _box(92, 96, 130, 48, "'a'", "?", "#FEF08A", "#CA8A04", "#92400E", 16)
        + _line(222, 120, 388, 120) + _box(392, 96, 130, 48, "1", "Value", "#DCFCE7", "#059669", "#065F46", 16)
        + _box(92, 162, 130, 48, "'b'", "?", "#FEF08A", "#CA8A04", "#92400E", 16)
        + _line(222, 186, 388, 186) + _box(392, 162, 130, 48, "2", "Value", "#DCFCE7", "#059669", "#065F46", 16), c7)
    add("{'a': 1, 'b': 2, 'a': 5}", "Ch 7: Duplicate Dictionary Key", "Keys must be unique — second 'a' collides with first 'a'",
        _box(50, 96, 224, 96, "{'a':1, 'b':2, 'a':5}", "Input literal", "#EFF6FF", "#059669", "#0F172A", 14)
        + _line(276, 144, 344, 144)
        + _box(348, 96, 224, 96, "d['a']  ==  ?", "Stored value", "#FEF08A", "#CA8A04", "#92400E", 18), c7)
    add("CANNOT be used as a dictionary key", "Ch 7: Valid Dictionary Key Types", "Dictionary keys must be immutable (hashable)",
        _box(42, 98, 124, 68, "int / float", "Allowed ✓", "#DCFCE7", "#15803D")
        + _box(180, 98, 124, 68, "str", "Allowed ✓", "#DCFCE7", "#15803D")
        + _box(318, 98, 124, 68, "tuple", "Allowed ✓", "#DCFCE7", "#15803D")
        + _box(456, 98, 124, 68, "?", "Mutable ✗", "#FEE2E2", "#DC2626", "#991B1B", 18), c7)
    add("all (key, value) tuple pairs", "Ch 7: Dictionary View Methods", "Identify the method returning (key, value) tuples",
        _box(42, 94, 166, 94, "d.keys()", "['a', 'b']", "#DBEAFE", "#1D4ED8", "#0F172A", 14)
        + _box(227, 94, 166, 94, "d.values()", "[1, 2]", "#DBEAFE", "#1D4ED8", "#0F172A", 14)
        + _box(412, 94, 166, 94, "d.?()", "[('a',1),('b',2)]", "#FEF08A", "#CA8A04", "#92400E", 15), c7)
    add("d['c'] = 3 when 'c' is absent", "Ch 7: Adding / Updating Dictionary Entry", "Key 'c' does not exist yet in d = {'a':1, 'b':2}",
        _box(50, 98, 190, 88, "d = {'a':1, 'b':2}", "Before", "#EFF6FF", "#059669", "#0F172A", 14)
        + _line(242, 142, 378, 142) + _text(310, 130, "d['c'] = 3", fs=13, bold=True, mono=True)
        + _box(380, 98, 190, 88, "?", "After", "#FEF08A", "#CA8A04", "#92400E", 20), c7)
    add("d1.update(d2) merges d2 into d1", "Ch 7: Dictionary update() Merge", "d1.update(d2) modifies which dictionary in place?",
        _box(52, 98, 166, 84, "d1", "{'a': 1}", "#FEF08A", "#CA8A04", "#92400E", 16)
        + _box(402, 98, 166, 84, "d2", "{'b': 2}", "#DBEAFE", "#1D4ED8", "#0F172A", 16)
        + _line(400, 140, 220, 140, "#059669", 3, "arr")
        + _text(310, 128, "merge into →", fs=12, color="#065F46", bold=True), c7)
    add("empties the dictionary to {} while keeping", "Ch 7: del d vs Empty Dictionary", "Which leaves variable d alive as {}?",
        _box(52, 94, 232, 114, "del d", "Deletes variable entirely", "#FEF2F2", "#DC2626", "#991B1B", 16)
        + _box(336, 94, 232, 114, "d.?()", "Empties to {} (still exists)", "#FEF08A", "#CA8A04", "#92400E", 16), c7)
    add("What does 'a' in d check", "Ch 7: Dictionary Membership ('in')", "What does the 'in' operator inspect on a dictionary?",
        _box(70, 96, 480, 108, "", "", "#F0FDF4", "#059669")
        + _text(310, 134, "d = {'a': 1, 'b': 2}", fs=15, bold=True, mono=True)
        + _text(310, 168, "'a' in d   →   checks Keys or Values?", fs=14, color="#B45309", bold=True, mono=True), c7)
    add("len({'x':10, 'y':20, 'z':30})", "Ch 7: Dictionary len()", "Count the key:value pairs",
        _box(80, 104, 134, 62, "'x': 10", "Pair 1", "#DCFCE7", "#059669")
        + _box(243, 104, 134, 62, "'y': 20", "Pair 2", "#DCFCE7", "#059669")
        + _box(406, 104, 134, 62, "'z': 30", "Pair 3", "#DCFCE7", "#059669")
        + _text(310, 210, "len(d)  =  ?", fs=16, color="#065F46", bold=True, mono=True), c7)
    add("pprint.pprint() for neat dictionary", "Ch 7: Pretty-Printing Nested Dicts", "Formatted multi-line dictionary output",
        _terminal(90, 78, 440, 152, "Formatted Output Module", [
            ("#93C5FD", "import ______"),
            ("#E2E8F0", "{'a': {'m1': 90, 'm2': 85},"),
            ("#E2E8F0", " 'b': {'m1': 78, 'm2': 88}}"),
            ("#FACC15", "Module name = ?"),
        ]), c7)

    # ================= CH 8: WORKING WITH NUMPY (#3226 - #3236) =================
    c8 = "#0E7490"
    add("number of dimensions (axes)", "Ch 8: Anatomy of NumPy ndarray", "Identify attribute returning number of dimensions (2 for 2D)",
        _table_svg(170, 96, [70, 70, 70, 70], 36, ["C0", "C1", "C2", "C3"], [["1", "2", "3", "4"], ["5", "6", "7", "8"]], header_fill="#0E7490")
        + _text(310, 224, "arr.____  →  2  (number of axes)", fs=14, color="#B45309", bold=True, mono=True), c8)
    add("3 rows and 4 columns, what is arr.shape", "Ch 8: 2D ndarray — Shape", "3 rows × 4 columns grid",
        _table_svg(170, 82, [70, 70, 70, 70], 30, ["C0", "C1", "C2", "C3"], [["a", "b", "c", "d"], ["e", "f", "g", "h"], ["i", "j", "k", "l"]], header_fill="#0E7490")
        + _text(310, 228, "arr.shape  =  (?, ?)", fs=14, color="#B45309", bold=True, mono=True), c8)
    add("3×4 NumPy array, what is arr.size", "Ch 8: 2D ndarray — Total Elements", "Count total cells in a 3 × 4 matrix",
        _table_svg(170, 82, [70, 70, 70, 70], 30, ["C0", "C1", "C2", "C3"], [["1", "2", "3", "4"], ["5", "6", "7", "8"], ["9", "10", "11", "12"]], header_fill="#0E7490")
        + _text(310, 228, "arr.size  =  ?", fs=14, color="#B45309", bold=True, mono=True), c8)
    add("all elements of a standard NumPy array must have", "Ch 8: Homogeneous NumPy Array", "Compare Python list vs NumPy ndarray cell types",
        _box(48, 88, 240, 126, "Python List", '[1, "Hi", 3.5, True] (Mixed)', "#F1F5F9", "#64748B", "#0F172A", 12)
        + _box(332, 88, 240, 126, "NumPy ndarray", "[1, 2, 3, 4]  →  ?", "#FEF08A", "#CA8A04", "#92400E", 14), c8)
    add("axis=0 runs along the ___ and axis=1", "Ch 8: NumPy 2D Axes", "Blue vertical arrow = axis=0  |  Red horizontal arrow = axis=1",
        _table_svg(210, 80, [85, 85, 85], 40, ["0", "1", "2"], [["1", "2", "3"], ["4", "5", "6"]], header_fill="#0E7490")
        + _line(170, 118, 170, 200, "#1D4ED8", 3.5, "arrBlue")
        + _text(112, 164, "axis=0 (?)", fs=12, color="#1D4ED8", bold=True)
        + _line(214, 216, 462, 216, "#DC2626", 3.5, "arrRed")
        + _text(338, 236, "axis=1 (?)", fs=12, color="#DC2626", bold=True), c8)
    add("arr = np.array([[10,20],[30,40]]), what is arr[1, 0]", "Ch 8: 2D NumPy Indexing", "Find element at Row 1, Column 0",
        _table_svg(210, 92, [100, 100], 46, ["Col 0", "Col 1"], [["10", "20"], ["30", "40"]], header_fill="#0E7490")
        + '<rect x="210" y="184" width="100" height="46" fill="none" stroke="#DC2626" stroke-width="3"/>'
        + _text(192, 212, "Row 1", fs=12, color="#DC2626", anchor="end", bold=True), c8)
    add("a = np.array([1,2,3,4,5]), what does a[1:4]", "Ch 8: 1D NumPy Slicing", "Indices 1, 2, 3 (stop index 4 excluded)",
        _array_strip(150, 118, [1, 2, 3, 4, 5], cw=68, ch=44, top_idx=[0, 1, 2, 3, 4], hl=[1, 2, 3], label="a ="), c8)
    add("a = np.array([1,2,3]), what does a + 5", "Ch 8: Vectorised Addition (Broadcasting)", "Scalar +5 is applied to EVERY element",
        _array_strip(96, 118, [1, 2, 3], cw=58, ch=42, label="a =")
        + _text(302, 146, "+ 5  →", fs=16, bold=True)
        + _array_strip(346, 118, ["?", "?", "?"], cw=58, ch=42, hl=[0, 1, 2]), c8)
    add("a = np.array([1,2]) and b = np.array([3,4])", "Ch 8: Element-wise Multiplication", "a * b multiplies matching indices",
        _array_strip(90, 92, [1, 2], cw=66, ch=38, label="a =")
        + _array_strip(90, 152, [3, 4], cw=66, ch=38, label="b =")
        + _line(240, 140, 318, 140)
        + _array_strip(380, 120, ["?", "?"], cw=74, ch=44, hl=[0, 1], label="a*b ="), c8)
    add("np.arange(0, 10, 2)", "Ch 8: np.arange(0, 10, 2)", "Start=0, Stop=10 (excluded), Step=2",
        _array_strip(130, 118, ["0", "?", "?", "?", "?"], cw=72, ch=42, hl=[1, 2, 3, 4]), c8)
    add("Modifying a NumPy array slice modifies the original", "Ch 8: NumPy Slice — View vs Copy", "b = a[1:4] points to the SAME underlying memory buffer",
        _array_strip(150, 92, [10, 20, 30, 40, 50], cw=68, ch=40, hl=[1, 2, 3], label="a =")
        + _line(252, 134, 252, 168, "#DC2626", 2.5, "arrRed")
        + _box(196, 170, 236, 46, "b = a[1:4]  →  shares memory", "Called a ?", "#FEF08A", "#CA8A04", "#92400E", 12), c8)

    # ================= CH 9: DATABASE CONCEPTS (#3237 - #3248) =================
    c9 = "#9A3412"
    add("each horizontal row representing one record", "Ch 9: Relational Table Anatomy", "Identify the technical name of a horizontal row (highlighted)",
        _table_svg(100, 88, [90, 150, 90, 90], 34, ["RollNo", "Name", "Class", "Marks"],
                   [["101", "Asha", "11", "88"], ["102", "Rohan", "11", "92"], ["103", "Meera", "11", "79"]],
                   header_fill=c9, hl_row=1)
        + _text(548, 178, "Row = ?", fs=13, color="#B45309", bold=True), c9)
    add("Each vertical column representing one field", "Ch 9: Relational Table Anatomy", "Identify the technical name of a vertical column (highlighted)",
        _table_svg(100, 88, [90, 150, 90, 90], 34, ["RollNo", "Name", "Class", "Marks"],
                   [["101", "Asha", "11", "88"], ["102", "Rohan", "11", "92"], ["103", "Meera", "11", "79"]],
                   header_fill=c9, hl_col=1)
        + _text(265, 240, "Vertical Column = ?", fs=13, color="#B45309", bold=True), c9)
    add("has 4 columns and 10 rows", "Ch 9: Degree vs Cardinality", "Student table: 4 columns, 10 rows",
        _table_svg(110, 82, [100, 100, 100, 100], 30, ["Col 1", "Col 2", "Col 3", "Col 4"],
                   [["R1", "...", "...", "..."], ["R2", "...", "...", "..."], ["...", "...", "...", "..."], ["R10", "...", "...", "..."]],
                   header_fill=c9)
        + _text(310, 242, "4 Columns = ?   |   10 Rows = ?", fs=12.5, color="#B45309", bold=True), c9)
    add("uniquely identify every row in a table", "Ch 9: Relational Keys Diagram", "Column uniquely identifying each row (no duplicates, no NULL)",
        _table_svg(110, 88, [100, 150, 150], 34, ["RollNo (PK?)", "Name", "City"],
                   [["101", "Asha", "Rajkot"], ["102", "Asha", "Delhi"], ["103", "Dev", "Surat"]],
                   header_fill=c9, hl_col=0)
        + _text(310, 240, "Unique + NOT NULL key = ?", fs=12.5, color="#B45309", bold=True), c9)
    add("column in Table B that references the Primary Key", "Ch 9: Primary Key ↔ ? Relationship", "Arrow links Marks.RollNo back to Student.RollNo (PK)",
        _text(145, 78, "Student (Parent)", fs=12.5, bold=True, color=c9)
        + _table_svg(48, 86, [95, 110], 34, ["RollNo (PK)", "Name"], [["101", "Asha"], ["102", "Dev"]], header_fill=c9, hl_col=0)
        + _text(465, 78, "Marks (Child)", fs=12.5, bold=True, color="#0369A1")
        + _table_svg(362, 86, [105, 105], 34, ["RollNo (?)", "Score"], [["101", "95"], ["102", "88"]], header_fill="#0369A1", hl_col=0)
        + _line(362, 136, 255, 136, "#DC2626", 2.5, "arrRed"), c9)
    add("duplicate copies of the same data", "Ch 9: File System Problem", "Same student address saved identically in 3 separate files",
        _box(48, 88, 152, 86, "Fees.txt", "Dev — Rajkot", "#FEE2E2", "#DC2626")
        + _box(234, 88, 152, 86, "Library.txt", "Dev — Rajkot", "#FEE2E2", "#DC2626")
        + _box(420, 88, 152, 86, "Exam.txt", "Dev — Rajkot", "#FEE2E2", "#DC2626")
        + _text(310, 212, "Unwanted duplication of same data = ?", fs=13, color="#991B1B", bold=True), c9)
    add("CREATE, ALTER, and DROP commands", "Ch 9: SQL Command Categories", "Identify the category for CREATE, ALTER, DROP",
        _box(70, 96, 220, 106, "Category ?", "CREATE • ALTER • DROP", "#FEF08A", "#CA8A04", "#92400E", 15)
        + _box(330, 96, 220, 106, "DML", "SELECT • INSERT • UPDATE • DELETE", "#DBEAFE", "#1D4ED8", "#0F172A", 12), c9)
    add("SELECT, INSERT, UPDATE, and DELETE", "Ch 9: SQL Command Categories", "Identify the category for SELECT, INSERT, UPDATE, DELETE",
        _box(70, 96, 220, 106, "DDL", "CREATE • ALTER • DROP", "#DBEAFE", "#1D4ED8", "#0F172A", 13)
        + _box(330, 96, 220, 106, "Category ?", "SELECT • INSERT • UPDATE • DELETE", "#FEF08A", "#CA8A04", "#92400E", 14), c9)
    add("MySQL is a popular open-source", "Ch 9: MySQL Database System", "Open-source SQL relational database server",
        '<ellipse cx="220" cy="112" rx="70" ry="20" fill="#0E7490" stroke="#083344" stroke-width="2"/>'
        + '<path d="M150,112 V186 A70,20 0 0,0 290,186 V112" fill="#0891B2" stroke="#083344" stroke-width="2"/>'
        + '<ellipse cx="220" cy="112" rx="70" ry="20" fill="#22D3EE" stroke="#083344" stroke-width="1.5"/>'
        + _text(220, 162, "MySQL", fs=18, color="#FFFFFF", bold=True)
        + _line(292, 148, 356, 148)
        + _box(360, 114, 190, 68, "Type: ?", "Tables + Keys + SQL", "#FEF08A", "#CA8A04", "#92400E", 16), c9)
    add("All attributes/combinations eligible to become", "Ch 9: Candidate vs Primary Keys", "Multiple columns can uniquely identify every row",
        _box(50, 88, 520, 128, "", "", "#FFF7ED", c9)
        + _text(310, 112, "All Unique Eligible Columns  =  ?", fs=13, color=c9, bold=True)
        + _box(82, 132, 132, 56, "RollNo", "Unique ✓", "#FEF08A", "#CA8A04", "#92400E", 13)
        + _box(244, 132, 132, 56, "AdmNo", "Unique ✓", "#FEF08A", "#CA8A04", "#92400E", 13)
        + _box(406, 132, 132, 56, "AadhaarNo", "Unique ✓", "#FEF08A", "#CA8A04", "#92400E", 13), c9)
    add("pool of all permissible values", "Ch 9: Relational Attribute Values", "Pool of allowed values for column 'Grade'",
        _box(60, 96, 200, 110, "Allowed Pool", "{'A', 'B', 'C', 'D', 'E'}", "#FEF08A", "#CA8A04", "#92400E", 13)
        + _line(262, 151, 358, 151)
        + _table_svg(360, 96, [180], 36, ["Grade"], [["'A'"], ["'C'"], ["'B'"]], header_fill=c9), c9)
    add("RollNo and AdmNo are Candidate Keys and RollNo", "Ch 9: Choosing Primary Key", "One candidate key becomes PK — what is the remaining one called?",
        _box(82, 108, 190, 80, "RollNo", "Selected as Primary Key", "#DCFCE7", "#15803D", "#14532D", 15)
        + _box(348, 108, 190, 80, "AdmNo", "Not chosen  →  ?", "#FEF08A", "#CA8A04", "#92400E", 15), c9)

    # ================= CH 10: SQL (#3249 - #3260) =================
    c10 = "#1D4ED8"
    add("SQL command in MySQL must end with", "Ch 10: MySQL Statement Terminator", "Identify the symbol ending every SQL statement",
        _terminal(76, 86, 468, 134, "mysql> Prompt", [
            ("#93C5FD", "mysql> SELECT * FROM student  [ ? ]"),
            ("#E2E8F0", "3 rows in set (0.01 sec)"),
        ]), c10)
    add("matches ANY sequence of 0 or more characters", "Ch 10: SQL LIKE Pattern Matching", "Wildcard matching zero or more characters in 'A?'",
        _terminal(76, 84, 468, 140, "SQL LIKE — Multi-char Wildcard", [
            ("#93C5FD", "WHERE name LIKE 'A?'"),
            ("#4ADE80", "Matches:  'A', 'An', 'Asha', 'Arjun'"),
            ("#FACC15", "Which wildcard: % or _ ?"),
        ]), c10)
    add("matches EXACTLY ONE character", "Ch 10: SQL LIKE Pattern Matching", "Wildcard matching exactly ONE single character",
        _terminal(76, 84, 468, 140, "SQL LIKE — Single-char Wildcard", [
            ("#93C5FD", "WHERE code LIKE 'S?'"),
            ("#4ADE80", "Matches:  'S1', 'SA'  (NOT 'S', NOT 'S12')"),
            ("#FACC15", "Which wildcard: % or _ ?"),
        ]), c10)
    add("removes duplicate values from a SELECT", "Ch 10: Eliminating Duplicates in SQL", "Transform output table to show each city only ONCE",
        _table_svg(56, 86, [180], 34, ["city (raw)"], [["Delhi"], ["Rajkot"], ["Delhi"], ["Surat"]], header_fill="#64748B")
        + _line(240, 154, 376, 154, c10, 3, "arrBlue")
        + _text(308, 140, "SELECT ? city", fs=12, color=c10, bold=True, mono=True)
        + _table_svg(380, 96, [180], 36, ["city (unique)"], [["Delhi"], ["Rajkot"], ["Surat"]], header_fill=c10), c10)
    add("renames a column heading in the query output", "Ch 10: SQL Column Heading Rename", "Rename output column 'sal' to 'Salary'",
        _terminal(70, 82, 480, 144, "SQL Query Output Alias", [
            ("#93C5FD", "SELECT name, sal  ___  Salary FROM emp;"),
            ("#E2E8F0", "+-------+--------+"),
            ("#4ADE80", "| name  | Salary |"),
            ("#E2E8F0", "+-------+--------+"),
        ]), c10)
    add("ORDER BY sal DESC", "Ch 10: SQL Sorting (ORDER BY DESC)", "Direction of sorting when DESC is specified",
        _table_svg(180, 84, [130, 130], 34, ["name", "sal"], [["Riya", "90000"], ["Dev", "65000"], ["Asha", "42000"]], header_fill=c10, hl_col=1)
        + _line(476, 114, 476, 206, "#DC2626", 3, "arrRed")
        + _text(534, 162, "ORDER ?", fs=12, color="#DC2626", bold=True), c10)
    add("correctly checks for missing (NULL) values", "Ch 10: Filtering NULL Values", "Row 'Rohan' has missing commission (NULL)",
        _table_svg(70, 86, [140, 140], 34, ["name", "comm"], [["Asha", "500"], ["Rohan", "NULL"], ["Dev", "300"]], header_fill=c10, hl_row=1)
        + _box(384, 108, 194, 78, "WHERE comm  ?", "Do NOT use =", "#FEF08A", "#CA8A04", "#92400E", 14), c10)
    add("WHERE marks BETWEEN 70 AND 90", "Ch 10: SQL BETWEEN Range Check", "Check endpoints 70 and 90 on the number line",
        _line(70, 148, 550, 148, "#94A3B8", 3, "")
        + _line(180, 148, 440, 148, "#059669", 8, "")
        + '<circle cx="180" cy="148" r="10" fill="#059669"/><circle cx="440" cy="148" r="10" fill="#059669"/>'
        + _text(100, 180, "50", fs=12) + _text(180, 180, "70 (?)", fs=13, color="#065F46", bold=True)
        + _text(310, 126, "BETWEEN 70 AND 90", fs=13, color="#065F46", bold=True, mono=True)
        + _text(440, 180, "90 (?)", fs=13, color="#065F46", bold=True) + _text(520, 180, "100", fs=12), c10)
    add("WHERE city IN ('Delhi', 'Rajkot')", "Ch 10: SQL IN Set Membership", "Matches rows belonging to the given list",
        _box(60, 88, 220, 126, "city = 'Delhi' OR 'Rajkot'", "Set Membership Filter", "#EFF6FF", c10, "#0F172A", 12)
        + _line(282, 151, 344, 151)
        + _table_svg(348, 86, [110, 110], 32, ["name", "city"], [["Asha", "Delhi"], ["Dev", "Surat"], ["Riya", "Rajkot"]], header_fill=c10, hl_row=0), c10)
    add("removes rows from a table while keeping the table structure", "Ch 10: Removing Rows vs Removing Table", "Keep empty table columns intact — delete rows only",
        _box(48, 88, 240, 130, "", "", "#ECFDF5", "#059669")
        + _text(168, 112, "Command A:  ?", fs=13, color="#065F46", bold=True)
        + _table_svg(78, 124, [90, 90], 28, ["id", "name"], [["", ""]], header_fill="#059669")
        + _text(168, 204, "Structure kept, rows gone", fs=10.5, color="#065F46")
        + _box(332, 88, 240, 130, "Command B", "Table & Structure GONE!", "#FEF2F2", "#DC2626", "#991B1B", 13), c10)
    add("clause in UPDATE specifies the new value", "Ch 10: SQL UPDATE Syntax", "Fill in the missing clause keyword",
        _terminal(64, 86, 492, 136, "SQL UPDATE Statement", [
            ("#93C5FD", "UPDATE emp"),
            ("#FACC15", "_____  sal = 5000     <-- Missing keyword"),
            ("#93C5FD", "WHERE id = 1;"),
        ]), c10)
    add("CHAR(10) always allocates 10 characters", "Ch 10: CHAR(10) vs VARCHAR(10)", "Storing 'HI' (2 letters) in 10-character columns",
        _array_strip(160, 90, ["H", "I", "␣", "␣", "␣", "␣", "␣", "␣", "␣", "␣"], cw=40, ch=36, hl=[0, 1], label="CHAR(10):")
        + _array_strip(160, 162, ["H", "I"], cw=40, ch=36, hl=[0, 1], label="VARCHAR:")
        + _text(360, 224, "Fixed 10 slots vs variable actual length", fs=12, color="#475569", bold=True), c10)

    return items


IP_DIAGRAMS: list[tuple[str, str]] = _build_all_diagrams()


def match_ip_diagram(prompt_en: str) -> str | None:
    """Return the matching SVG data URI for an IP(065) picture-based question prompt."""
    low = re.sub(r"\s+", " ", (prompt_en or "")).lower()
    for substr, uri in IP_DIAGRAMS:
        if substr.lower() in low:
            return uri
    return None
