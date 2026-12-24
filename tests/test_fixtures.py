"""Rich multilingual (English + Hindi + Gujarati) seed dataset for svlexamsaathi.

Covers:
- Competitive Exams: Bank PRO, Bank Clerk, Patwari, Gramsevak, Teacher (TGT), Teacher (PGT),
  JEE, NEET, CTET, General GK across States (Gujarat, Rajasthan, MP, National).
- School Exams: CBSE, GBSE, RBSE, MPBSE for Classes 5 to 12 (including Class 11 & 12 Streams:
  Science, Commerce, Humanities).
- Question Formats: Objective (Text + Photo Recognition), True/False, One Word, Matching, Fill in the Blank.
"""

import sqlite3
from pathlib import Path
from urllib.parse import quote


def _svg_data_uri(svg_markup: str) -> str:
    return "data:image/svg+xml;utf8," + quote(svg_markup.strip())


# Crisp vector illustrations for Photo Recognition objective questions
IMG_RIGHT_TRIANGLE = _svg_data_uri(
    """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200">
    <rect width="320" height="200" rx="14" fill="#f8fafc"/>
    <polygon points="60,160 240,160 60,45" fill="#e0e7ff" stroke="#4f46e5" stroke-width="4"/>
    <rect x="60" y="142" width="18" height="18" fill="none" stroke="#4f46e5" stroke-width="3"/>
    <text x="42" y="108" font-family="sans-serif" font-size="16" font-weight="bold" fill="#1e293b">3 cm</text>
    <text x="135" y="182" font-family="sans-serif" font-size="16" font-weight="bold" fill="#1e293b">4 cm</text>
    <text x="155" y="92" font-family="sans-serif" font-size="16" font-weight="bold" fill="#dc2626">?</text>
    </svg>"""
)

IMG_SERIES_CIRCUIT = _svg_data_uri(
    """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200">
    <rect width="320" height="200" rx="14" fill="#f8fafc"/>
    <rect x="50" y="45" width="220" height="110" rx="8" fill="none" stroke="#334155" stroke-width="3"/>
    <rect x="115" y="33" width="90" height="24" rx="4" fill="#fef3c7" stroke="#d97706" stroke-width="2.5"/>
    <text x="142" y="50" font-family="sans-serif" font-size="14" font-weight="bold" fill="#92400e">R = 4Ω</text>
    <circle cx="160" cy="155" r="18" fill="#dbeafe" stroke="#2563eb" stroke-width="2.5"/>
    <text x="144" y="160" font-family="sans-serif" font-size="13" font-weight="bold" fill="#1d4ed8">12V</text>
    <circle cx="270" cy="100" r="14" fill="#ecfdf5" stroke="#059669" stroke-width="2.5"/>
    <text x="265" y="105" font-family="sans-serif" font-size="14" font-weight="bold" fill="#047857">A</text>
    <text x="88" y="104" font-family="sans-serif" font-size="13" fill="#475569">Find Ammeter Reading (I)</text>
    </svg>"""
)

IMG_PLANT_CELL_CHLOROPLAST = _svg_data_uri(
    """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200">
    <rect width="320" height="200" rx="14" fill="#f0fdf4"/>
    <rect x="45" y="25" width="230" height="150" rx="22" fill="#dcfce7" stroke="#15803d" stroke-width="5"/>
    <rect x="57" y="37" width="206" height="126" rx="14" fill="#f7fee7" stroke="#4ade80" stroke-width="2"/>
    <ellipse cx="135" cy="100" rx="42" ry="26" fill="#bae6fd" stroke="#0284c7" stroke-width="2.5"/>
    <circle cx="210" cy="76" r="20" fill="#fde68a" stroke="#d97706" stroke-width="2.5"/>
    <ellipse cx="195" cy="132" rx="22" ry="11" fill="#16a34a" stroke="#14532d" stroke-width="2"/>
    <line x1="195" y1="132" x2="275" y2="148" stroke="#dc2626" stroke-width="2.5"/>
    <text x="278" y="152" font-family="sans-serif" font-size="15" font-weight="bold" fill="#dc2626">X</text>
    <text x="72" y="190" font-family="sans-serif" font-size="12" fill="#166534">Identify green organelle marked X</text>
    </svg>"""
)

IMG_TRAFFIC_NO_ENTRY = _svg_data_uri(
    """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200">
    <rect width="320" height="200" rx="14" fill="#f8fafc"/>
    <circle cx="160" cy="95" r="62" fill="#dc2626"/>
    <rect x="112" y="83" width="96" height="24" rx="4" fill="#ffffff"/>
    <text x="86" y="182" font-family="sans-serif" font-size="13" font-weight="bold" fill="#334155">Identify this road/traffic sign</text>
    </svg>"""
)

IMG_INDIA_GUJARAT_MAP = _svg_data_uri(
    """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200">
    <rect width="320" height="200" rx="14" fill="#eff6ff"/>
    <path d="M80,65 L145,55 L175,85 L155,118 L175,145 L140,160 L110,130 L72,115 L92,92 Z" fill="#fde68a" stroke="#b45309" stroke-width="3"/>
    <circle cx="132" cy="98" r="6" fill="#dc2626"/>
    <text x="144" y="102" font-family="sans-serif" font-size="13" font-weight="bold" fill="#991b1b">?</text>
    <text x="65" y="184" font-family="sans-serif" font-size="12" font-weight="bold" fill="#1e3a8a">Westernmost State of India (Longest Coastline)</text>
    </svg>"""
)

IMG_PH_SCALE = _svg_data_uri(
    """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200">
    <rect width="320" height="200" rx="14" fill="#f8fafc"/>
    <rect x="25" y="75" width="75" height="36" fill="#ef4444"/><rect x="100" y="75" width="45" height="36" fill="#f59e0b"/>
    <rect x="145" y="75" width="30" height="36" fill="#22c55e"/>
    <rect x="175" y="75" width="55" height="36" fill="#3b82f6"/><rect x="230" y="75" width="65" height="36" fill="#7c3aed"/>
    <text x="32" y="99" font-family="sans-serif" font-size="14" font-weight="bold" fill="#fff">0 - 4</text>
    <text x="155" y="99" font-family="sans-serif" font-size="14" font-weight="bold" fill="#fff">7</text>
    <text x="242" y="99" font-family="sans-serif" font-size="14" font-weight="bold" fill="#fff">11-14</text>
    <line x1="160" y1="45" x2="160" y2="72" stroke="#0f172a" stroke-width="3"/>
    <text x="115" y="38" font-family="sans-serif" font-size="14" font-weight="bold" fill="#0f172a">Pure Water (pH = ?)</text>
    </svg>"""
)

IMG_BAR_CHART = _svg_data_uri(
    """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200">
    <rect width="320" height="200" rx="14" fill="#f8fafc"/>
    <line x1="50" y1="160" x2="285" y2="160" stroke="#334155" stroke-width="2.5"/>
    <line x1="50" y1="30" x2="50" y2="160" stroke="#334155" stroke-width="2.5"/>
    <rect x="75" y="100" width="35" height="60" fill="#6366f1"/><text x="80" y="94" font-family="sans-serif" font-size="12" font-weight="bold">30</text><text x="83" y="176" font-family="sans-serif" font-size="11">Q1</text>
    <rect x="130" y="70" width="35" height="90" fill="#0ea5e9"/><text x="135" y="64" font-family="sans-serif" font-size="12" font-weight="bold">45</text><text x="138" y="176" font-family="sans-serif" font-size="11">Q2</text>
    <rect x="185" y="50" width="35" height="110" fill="#10b981"/><text x="190" y="44" font-family="sans-serif" font-size="12" font-weight="bold">55</text><text x="193" y="176" font-family="sans-serif" font-size="11">Q3</text>
    <rect x="240" y="80" width="35" height="80" fill="#f59e0b"/><text x="245" y="74" font-family="sans-serif" font-size="12" font-weight="bold">40</text><text x="248" y="176" font-family="sans-serif" font-size="11">Q4</text>
    </svg>"""
)


def get_seed_users() -> list[tuple[str, str, str, str, str, str]]:
    """Return (username, display_name, mobile_number, role, preferred_medium, password)."""
    return [
        ("admin", "Exam Admin", "9000000001", "admin", "en", "admin123"),
        ("student1", "Aarav Sharma", "9000000002", "student", "en", "student123"),
        ("student2", "प्रिया वर्मा", "9000000003", "student", "hi", "student123"),
    ]


def _q(
    author_id: int,
    qtype: str,
    exam_category: str,
    exam_name: str,
    subject: str,
    topic: str,
    en: dict | None,
    hi: dict | None = None,
    gu: dict | None = None,
    *,
    state_name: str = "All",
    grade: str = "All",
    stream: str = "All",
    difficulty: str = "medium",
    status: str = "verified",
    verified_by: int | None = None,
    image_data: str | None = None,
) -> dict:
    langs = [lang for lang, content in (("en", en), ("hi", hi), ("gu", gu)) if content is not None]
    return {
        "author_id": author_id,
        "qtype": qtype,
        "exam_category": exam_category,
        "exam_name": exam_name,
        "state_name": state_name,
        "grade": grade,
        "stream": stream,
        "subject": subject,
        "topic": topic,
        "difficulty": difficulty,
        "available_mediums": ",".join(langs) or "en",
        "image_data": image_data,
        "status": status,
        "verified_by": verified_by if status == "verified" else None,
        "content_en": en,
        "content_hi": hi,
        "content_gu": gu,
    }


def load_cbse_it_pyq_rows() -> list[tuple[str, str, str, str, str, str, str, str]]:
    """Return synthetic IT (402) test fixture rows (no external SQL file needed)."""
    rows = []
    for idx in range(1, 10):
        rows.append((
            "Database Management System",
            f"Sample DBMS test question {idx} for IT 402?",
            "Primary Key",
            "Foreign Key",
            "Candidate Key",
            "Alternate Key",
            "A",
            "Sample test explanation.",
        ))
    rows.append((
        "Digital Documentation (Advanced)",
        "Sample Styles test question for IT 402?",
        "Paragraph Style",
        "Character Style",
        "Page Style",
        "Frame Style",
        "A",
        "Sample test explanation.",
    ))
    return rows


def _spoken_tutorial_impress_questions(admin_id: int) -> list[dict]:
    """Return 95 verified LibreOffice Impress 6.3 questions (28 T/F + 67 MCQ) for Spoken Tutorial."""
    def _tf(topic: str, prompt: str, correct_bool: bool, explanation: str, difficulty: str = "easy") -> dict:
        return _q(
            admin_id,
            "true_false",
            "competitive",
            "Spoken Tutorial",
            "libreoffice_impress_6_3",
            topic,
            {"prompt": prompt, "correctBool": correct_bool, "explanation": explanation},
            state_name="National",
            grade="All",
            stream="All",
            difficulty=difficulty,
            status="verified",
            verified_by=admin_id,
        )

    def _mcq(topic: str, prompt: str, options: list[str], correct_idx: int, explanation: str, difficulty: str = "medium") -> dict:
        return _q(
            admin_id,
            "objective",
            "competitive",
            "Spoken Tutorial",
            "libreoffice_impress_6_3",
            topic,
            {"prompt": prompt, "options": options, "correctIndex": correct_idx, "explanation": explanation},
            state_name="National",
            grade="All",
            stream="All",
            difficulty=difficulty,
            status="verified",
            verified_by=admin_id,
        )

    t_basics = "LibreOffice Impress Basics & Interface"
    t_views = "Views & Slide Management"
    t_master = "Slides, Layouts & Master Slide"
    t_media = "Shapes, Media, Tables & Formatting"
    t_links = "Hyperlinks, Printing & Export"
    t_show = "Slide Show, Transitions & Animations"

    return [
        # SECTION A: TRUE OR FALSE (Q1 - Q28)
        _tf(t_links, "In order to access a hyperlink, one should press the Ctrl key and then click the left mouse button.", True, "True. Holding Ctrl and left-clicking opens a hyperlink inside LibreOffice Impress."),
        _tf(t_views, "One can rearrange slides by the drag-and-drop method in Slide Sorter View.", True, "True. Slide Sorter View displays slide thumbnails that can be reordered by dragging and dropping."),
        _tf(t_basics, "By default, the latest Ubuntu Linux OS has LibreOffice Impress pre-installed in it.", True, "True. Ubuntu Desktop ships with the LibreOffice suite, including Impress, pre-installed."),
        _tf(t_master, "The Master Slide icon is present on the Formatting toolbar.", False, "False. Master Slide view is accessed from View > Master Slide or the Standard toolbar / Sidebar Master Slides deck, not the Formatting toolbar."),
        _tf(t_show, "By pressing the Esc key on the keyboard, one can exit the Slide Show.", True, "True. Pressing Esc immediately ends a running Slide Show and returns to Edit mode."),
        _tf(t_links, "Notes cannot be printed along with the main slide.", False, "False. In the Print dialog (LibreOffice Impress tab > Document Type), you can choose Notes to print speaker notes with slides."),
        _tf(t_links, "It is not possible to publish slides as an HTML document.", False, "False. File > Export allows exporting a LibreOffice Impress presentation as an HTML document."),
        _tf(t_views, "Notes cannot be written in bulleted format.", False, "False. Speaker notes in Notes View support standard text formatting, including bulleted lists."),
        _tf(t_media, "Audio and video clips can be inserted into a slide.", True, "True. Insert > Audio or Video lets you embed audio and video clips into slides."),
        _tf(t_media, "The Table Design option is available under the Properties section in the Sidebar.", True, "True. When a table is selected, Table Design appears inside the Properties deck in the Sidebar."),
        _tf(t_show, "LibreOffice Impress allows us to set timing and sound effects for a presentation during a Slide Show.", True, "True. Slide transitions and animations support timing intervals as well as sound effects."),
        _tf(t_show, "You can create a custom slide show containing only a selected subset of slides from an existing presentation without deleting the remaining slides.", True, "True. Slide Show > Custom Slide Show creates subsets of slides without removing any original slides."),
        _tf(t_media, "Once a table is inserted into a LibreOffice Impress slide, new rows or columns cannot be added to it.", False, "False. You can insert or delete rows and columns anytime using the Table toolbar or right-click menu."),
        _tf(t_basics, "In LibreOffice Impress, the Slides Pane is displayed on the left side of the workspace by default in Normal View.", True, "True. By default, Normal View displays the Slides Pane on the left, the workspace in the center, and the Sidebar on the right."),
        _tf(t_show, "Slide transitions can only be triggered by a mouse click and cannot be set to advance automatically after a fixed number of seconds.", False, "False. In the Slide Transition deck, slides can advance On mouse click or Automatically after a chosen number of seconds."),
        _tf(t_media, "The Photo Album feature (Insert > Media > Photo Album) allows you to create a presentation from multiple images at once, placing one or more pictures per slide.", True, "True. Insert > Media > Photo Album batch-imports multiple photos onto slides automatically."),
        _tf(t_show, "Pressing the Home key during a running Slide Show jumps directly to the first slide of the presentation.", True, "True. During a Slide Show, Home jumps to the first slide and End jumps to the last slide."),
        _tf(t_basics, "LibreOffice Impress cannot open or save presentations in Microsoft PowerPoint (.pptx) format.", False, "False. LibreOffice Impress can open, edit, and save files in Microsoft PowerPoint (.pptx / .ppt) formats."),
        _tf(t_media, "Connectors in LibreOffice Impress remain attached to shapes even when the connected shapes are moved to different positions on the slide.", True, "True. Connectors snap to glue points on shapes and dynamically move with them."),
        _tf(t_basics, "The Navigator tool (opened using Ctrl + Shift + F5) helps you quickly jump to specific slides or objects within a large presentation.", True, "True. Pressing Ctrl + Shift + F5 toggles the Navigator for quick slide and object navigation."),
        _tf(t_views, "In Outline View, images, shapes, and background graphics are displayed in full detail alongside the slide text.", False, "False. Outline View displays only slide titles and bulleted text structure."),
        _tf(t_links, "It is possible to export a LibreOffice Impress presentation directly into a PDF file.", True, "True. Use File > Export As > Export as PDF (or the Export Directly as PDF toolbar icon)."),
        _tf(t_show, "Custom animation effects cannot be applied to text boxes in LibreOffice Impress.", False, "False. Custom animation effects can be applied to text boxes as well as images and shapes via the Animation sidebar."),
        _tf(t_show, "Slide transition effects determine how one slide moves to the next during a slide show.", True, "True. Slide transitions animate the visual switch from one slide to the next."),
        _tf(t_basics, "The Status Bar in LibreOffice Impress displays the current slide number and the total number of slides.", True, "True. The bottom Status Bar displays slide position (e.g., Slide 1 of 5), layout name, and zoom slider."),
        _tf(t_master, "Header and Footer cannot be added to slides in LibreOffice Impress.", False, "False. Headers, footers, date/time, and slide numbers can be added via Insert > Header and Footer."),
        _tf(t_basics, "A presentation saved in .odp format can also be opened and edited in LibreOffice Impress later.", True, "True. .odp is LibreOffice Impress's native OpenDocument Presentation format for saving and reopening editable decks."),
        _tf(t_media, "Fontwork Gallery is used to insert stylized decorative text into a slide.", True, "True. Insert > Fontwork opens the Fontwork Gallery to add stylized decorative 3D text banners."),

        # SECTION B: MULTIPLE CHOICE QUESTIONS (Q29 - Q95)
        _mcq(t_basics, "The default file format in which LibreOffice Impress saves a presentation is:", [".odt", ".ods", ".odg", ".odp"], 3, "LibreOffice Impress saves presentations by default with the .odp (OpenDocument Presentation) extension.", difficulty="easy"),
        _mcq(t_basics, "LibreOffice Impress is the ______________ component of the LibreOffice suite.", ["Word processor", "Presentation manager", "Spreadsheet component", "None of them"], 1, "Impress is the Presentation manager in LibreOffice (Writer is word processor, Calc is spreadsheet).", difficulty="easy"),
        _mcq(t_basics, "Which of the following is the default page setup orientation of a slide in LibreOffice Impress?", ["Portrait", "Landscape", "Vertical", "Horizontal"], 1, "Slides in LibreOffice Impress default to Landscape orientation.", difficulty="easy"),
        _mcq(t_views, "How many view tabs does the LibreOffice Impress workspace window have?", ["4", "1", "3", "2"], 0, "Impress provides 4 main workspace view modes/tabs (Normal, Outline, Notes, Slide Sorter)."),
        _mcq(t_basics, "ODF stands for:", ["Open Direct Formatting", "One Drop Filling", "Optical Distribution Frame", "Open Document Format"], 3, "ODF stands for Open Document Format, the open XML-based file standard used by LibreOffice.", difficulty="easy"),
        _mcq(t_media, "Using the Insert Basic Shapes option, one can draw:", ["Rectangle", "Square", "Diamond", "All of them"], 3, "The Basic Shapes toolbar/menu includes Rectangle, Square, Diamond, and many other geometric shapes.", difficulty="easy"),
        _mcq(t_links, "The shortcut key for the Insert Hyperlink option is:", ["Ctrl + K", "Ctrl + I", "Ctrl + H", "Ctrl + F"], 0, "Ctrl + K opens the Hyperlink dialog box in LibreOffice Impress.", difficulty="easy"),
        _mcq(t_links, "______________ is the shortcut key to print a presentation.", ["Ctrl + P", "Ctrl + K", "Ctrl + H", "Ctrl + F"], 0, "Ctrl + P opens the Print dialog box.", difficulty="easy"),
        _mcq(t_basics, "Which of the following menus is used to close an already open presentation?", ["File", "Edit", "View", "Insert"], 0, "File > Close closes the active presentation window.", difficulty="easy"),
        _mcq(t_basics, "The shortcut key used to open a new presentation is:", ["Ctrl + D", "Ctrl + N", "Ctrl + P", "Ctrl + F"], 1, "Ctrl + N creates a new presentation.", difficulty="easy"),
        _mcq(t_show, "To start the presentation from the first slide, which key is used?", ["F2", "F5", "F6", "F7"], 1, "Pressing F5 starts the Slide Show from the first slide.", difficulty="easy"),
        _mcq(t_views, "Thumbnails of the slides can be seen in the ______________ tab/view.", ["Slide Sorter", "Normal", "Outline", "Notes"], 0, "Slide Sorter view shows thumbnails of all slides for easy reordering and overview.", difficulty="easy"),
        _mcq(t_master, "To add a new slide, go to:", ["Slide Menu > New Slide", "View Menu > New Slide", "File Menu > New Slide", "Insert Menu > New Slide"], 0, "In LibreOffice Impress 6.3, New Slide is located under Slide > New Slide."),
        _mcq(t_master, "The slide designs used in the current presentation are seen under:", ["Used in This Slide", "More Frequently Used", "Recently Used", "Used in This Presentation"], 3, "In the Master Slides Sidebar deck, 'Used in This Presentation' lists the slide designs active in the file."),
        _mcq(t_basics, "The New Slide icon is present on the ______________ toolbar.", ["Standard toolbar", "Menu bar", "Formatting toolbar", "Status bar"], 0, "The Standard toolbar at the top includes the New Slide button."),
        _mcq(t_master, "A ______________ slide acts like a main design template for all slides.", ["Master slide", "Title slide", "Layout slide", "None of them"], 0, "A Master slide controls common background, fonts, logos, and formatting across slides.", difficulty="easy"),
        _mcq(t_views, "All the slides can be seen in the form of a table of contents under ______________ view.", ["Slide Sorter", "Outline", "Normal", "Notes"], 1, "Outline view displays slide titles and bulleted content like a table of contents."),
        _mcq(t_views, "Slides can be rearranged in:", ["Outline view", "Normal view", "Slide Sorter view", "All of them"], 3, "You can reorder slides in Slide Sorter view, the Slides Pane in Normal view, or by moving headings in Outline view."),
        _mcq(t_media, "There are ______________ handles (control points) around a selected image which help us resize it.", ["8", "10", "6", "4"], 0, "A selected image displays 8 resizing handles (4 corners and 4 midpoints on sides)."),
        _mcq(t_master, "To access Master Slide view, go to:", ["Slide > Master Slide", "File > Master Slide", "Insert > Master Slide", "View > Master Slide"], 3, "View > Master Slide switches the workspace into Master Slide editing view."),
        _mcq(t_show, "Using ______________ keys, a Slide Show can be started from the current slide.", ["F5", "Ctrl + F5", "Alt + F5", "Shift + F5"], 3, "Shift + F5 starts the Slide Show from the currently selected slide (while F5 starts from slide 1)."),
        _mcq(t_media, "To move a selected object behind another object, we have to choose:", ["Format > Arrange > Bring to Front", "Format > Arrange > Send to Back", "View > Arrange > Send to Back", "View > Arrange > Bring to Front"], 1, "Format > Arrange > Send to Back places the selected object behind overlapping objects."),
        _mcq(t_media, "The list of images that can be used as a slide background is present under the ______________ option.", ["Gradient", "Bitmap", "Hatch", "Pattern"], 1, "Bitmap contains image fills/textures that can be set as slide backgrounds."),
        _mcq(t_basics, "One can hide or unhide the Sidebar using the ______________ keys.", ["Ctrl + F5", "Ctrl + F4", "Ctrl + F6", "Ctrl + F7"], 0, "Ctrl + F5 toggles the Sidebar open or closed."),
        _mcq(t_links, "To insert a hyperlink to another slide within the same presentation, the ______________ option should be selected in the Hyperlink dialog box.", ["Mail", "Internet", "Document", "Target in Document"], 3, "Inside the Document category of the Hyperlink dialog, Target in Document lets you link to a specific slide."),
        _mcq(t_links, "By default, hyperlinked text appears in ______________ colour.", ["Black", "Green", "Blue", "Red"], 2, "Default hyperlink styling renders linked text in blue (usually underlined).", difficulty="easy"),
        _mcq(t_links, "A presentation can be printed as:", ["Outlines", "Handouts", "Notes", "All of them"], 3, "LibreOffice Impress allows printing Slides, Handouts, Notes, or Outlines.", difficulty="easy"),
        _mcq(t_links, "In the Print dialog box, the Print Preview area is present on the ______________.", ["Top", "Left", "Bottom", "Right"], 1, "The Print dialog displays the live Print Preview pane on the left side."),
        _mcq(t_show, "Under the ______________ section in Slide Show Settings, one can enable the mouse pointer as a pen.", ["Range", "Presentation Mode", "Multiple Displays", "Options"], 3, "In Slide Show > Slide Show Settings, 'Mouse pointer as pen' is under Options."),
        _mcq(t_links, "The date and time on a slide can be selected for printing under the ______________ section in the LibreOffice Impress tab of the Print dialog box.", ["Size", "Document", "Color", "Contents"], 3, "The Contents section toggles Slide name, Date and time, and Hidden pages for printing."),
        _mcq(t_links, "Hyperlinks allow us to:", ["Easily move from one slide to another slide", "Open a document from the presentation", "Open a web page from the presentation", "All of them"], 3, "Hyperlinks can jump to another slide, open a local file, or launch a web URL.", difficulty="easy"),
        _mcq(t_views, "To make an exact copy of a slide, click on ______________ Slide in the Slide menu or Standard toolbar.", ["Duplicate", "Clone", "Copy", "Replicate"], 0, "Slide > Duplicate Slide creates an identical copy of the selected slide."),
        _mcq(t_media, "Which shortcut key is used to insert a text box on a slide in LibreOffice Impress?", ["F2", "F4", "F7", "F9"], 0, "Pressing F2 activates text box insertion/editing mode in LibreOffice Impress."),
        _mcq(t_views, "Which of the following is NOT a valid Workspace view in LibreOffice Impress?", ["Normal View", "Outline View", "Notes View", "Web Layout View"], 3, "Web Layout View exists in Writer; Impress uses Normal, Outline, Notes, and Slide Sorter views."),
        _mcq(t_show, "In LibreOffice Impress, which feature applies special visual effects when moving from one slide to the next during a presentation?", ["Custom Animation", "Slide Transition", "Master Slide", "Slide Layout"], 1, "Slide Transition adds movement effects between consecutive slides."),
        _mcq(t_media, "What is the shortcut key to group two or more selected drawing objects in LibreOffice Impress?", ["Ctrl + G", "Ctrl + Shift + G", "Alt + G", "Ctrl + Alt + G"], 1, "In LibreOffice Impress, Ctrl + Shift + G groups selected drawing objects."),
        _mcq(t_media, "Which shortcut key is used to ungroup grouped objects in LibreOffice Impress?", ["Ctrl + U", "Ctrl + Shift + U", "Ctrl + Alt + Shift + G", "Alt + Shift + G"], 2, "Ctrl + Alt + Shift + G ungroups previously grouped drawing objects in LibreOffice Impress."),
        _mcq(t_links, "Which file format can LibreOffice Impress export a presentation directly into for non-editable universal sharing?", [".ods", ".pdf", ".odb", ".csv"], 1, "Exporting as PDF (.pdf) creates a portable, non-editable file readable across devices.", difficulty="easy"),
        _mcq(t_basics, "Where is the Zoom slider located in the LibreOffice Impress window?", ["Standard Toolbar", "Properties Sidebar", "Status Bar", "Menu Bar"], 2, "The Zoom & View Layout slider sits at the bottom right of the Status Bar.", difficulty="easy"),
        _mcq(t_basics, "Which shortcut key opens the Spellcheck dialog box in LibreOffice Impress?", ["F5", "F7", "F8", "F11"], 1, "F7 runs the Spelling check dialog across LibreOffice applications.", difficulty="easy"),
        _mcq(t_show, "To hide a slide so that it does not appear during a Slide Show without deleting it, which menu path is used?", ["Edit > Hide Slide", "View > Hide Slide", "Slide > Hide Slide", "Tools > Hide Slide"], 2, "Slide > Hide Slide keeps the slide in the file while excluding it from Slide Shows."),
        _mcq(t_show, "Which key advances to the next slide or next animation effect during a Slide Show?", ["Esc", "Spacebar", "Tab", "Home"], 1, "Spacebar (or Right Arrow / Enter / Page Down) advances to the next animation step or slide.", difficulty="easy"),
        _mcq(t_show, "Which option in the Slide Transition deck makes the selected transition apply to every slide in the presentation?", ["Apply to All Slides", "Loop until Next Sound", "Advance Slide Automatically", "Play Transition"], 0, "Clicking 'Apply to All Slides' assigns the chosen transition effect to the entire deck."),
        _mcq(t_master, "How many predefined Slide Layouts are typically available in the Layouts panel of the Properties sidebar in LibreOffice Impress?", ["6", "9", "12", "16"], 2, "LibreOffice Impress includes 12 built-in slide layouts in the Properties Sidebar."),
        _mcq(t_show, "Which tab in the Sidebar lets you apply entrance, emphasis, exit, and motion path effects to individual text or objects on a slide?", ["Slide Transition", "Animation", "Master Pages", "Gallery"], 1, "The Animation Sidebar deck (star icon) controls entrance, emphasis, exit, and motion path animations."),
        _mcq(t_basics, "Which shortcut key is used to save a presentation with a new file name or in a different format (Save As)?", ["Ctrl + S", "Ctrl + Shift + S", "Ctrl + Alt + S", "Alt + S"], 1, "Ctrl + Shift + S opens the Save As dialog in LibreOffice.", difficulty="easy"),
        _mcq(t_media, "In LibreOffice Impress, what does the Ctrl + M shortcut key do?", ["Opens Master Slide view", "Clears direct formatting of selected text", "Minimizes the Impress window", "Inserts a new media clip"], 1, "Ctrl + M runs Clear Direct Formatting, resetting manual text formatting back to style defaults."),
        _mcq(t_master, "Which menu contains the Header and Footer option to add slide numbers and footer text across slides?", ["Format", "Tools", "Insert", "Edit"], 2, "Insert > Header and Footer opens the dialog to manage slide footers, dates, and slide numbers."),
        _mcq(t_views, "Which view is specifically designed to add speaker reference text beneath each slide that is not visible to the audience during a full-screen Slide Show?", ["Outline View", "Slide Sorter View", "Notes View", "Normal View"], 2, "Notes View gives presenters a dedicated notes area below each slide preview.", difficulty="easy"),
        _mcq(t_basics, "In LibreOffice Impress, what is the default name of a newly created unsaved presentation?", ["Document 1", "Presentation 1", "Untitled 1", "Slide 1"], 2, "New unsaved files in LibreOffice are named 'Untitled 1' in the Title Bar.", difficulty="easy"),
        _mcq(t_show, "Which feature allows you to display a slideshow continuously in a loop until the user presses the Esc key?", ["Rehearse Timings", "Custom Slide Show", "Loop and repeat after", "Navigator"], 2, "In Slide Show Settings, choosing 'Loop and repeat after' restarts the presentation continuously until Esc is pressed."),
        _mcq(t_media, "Which menu is used to insert a Table into a LibreOffice Impress slide?", ["Slide > Table", "Insert > Table", "Format > Table", "View > Table"], 1, "Insert > Table opens the table dimensions dialog to place a table on a slide."),
        _mcq(t_show, "What is the function of the Rehearse Timings option under the Slide Show menu?", ["Changes the slide background color automatically", "Records the display duration for each slide during practice", "Adjusts the audio volume of embedded videos", "Checks spelling errors before presenting"], 1, "Rehearse Timings times your practice run and stores automatic advance durations per slide."),
        _mcq(t_basics, "Which component of the LibreOffice Impress window displays the current slide number, total number of slides, and active Slide Layout name?", ["Title Bar", "Standard Toolbar", "Status Bar", "Slides Pane"], 2, "The Status Bar at the bottom shows the slide counter, active layout, object info, and zoom controls."),
        _mcq(t_media, "Which keyboard key combination is used to duplicate a selected object (such as a shape or image) on a slide?", ["Shift + F3", "Ctrl + F3", "Alt + F3", "F3"], 0, "In LibreOffice Impress, Shift + F3 opens the Duplicate dialog for selected drawing objects."),
        _mcq(t_media, "Which option in the Insert > Media submenu allows you to add clip-art images, sounds, and icons from LibreOffice's built-in library?", ["Scan", "Gallery", "Photo Album", "Fontwork"], 1, "Insert > Media > Gallery provides built-in graphics, icons, diagrams, and sound clips."),
        _mcq(t_media, "Which feature in LibreOffice Impress lets you create stylized, decorative 3D text banners on a slide?", ["Text Box", "Fontwork", "Hyperlink", "Watermark"], 1, "Fontwork provides customizable 3D and curved decorative text styles.", difficulty="easy"),
        _mcq(t_show, "Which menu contains the 'Slide Transition' option in LibreOffice Impress?", ["File", "Edit", "Slide", "Tools"], 2, "Slide > Slide Transition opens the Slide Transition deck in the Sidebar."),
        _mcq(t_basics, "Which shortcut key is used to save a presentation in LibreOffice Impress?", ["Ctrl + S", "Ctrl + N", "Ctrl + P", "Ctrl + O"], 0, "Ctrl + S saves changes to the current presentation.", difficulty="easy"),
        _mcq(t_media, "To insert an image from your computer into a slide, go to:", ["Slide > Image", "Insert > Image", "View > Image", "Tools > Image"], 1, "Insert > Image lets you browse and insert image files onto a slide.", difficulty="easy"),
        _mcq(t_master, "To change the background color or fill of a slide, go to:", ["Slide > Properties", "File > Properties", "Edit > Properties", "Tools > Properties"], 0, "Slide > Properties opens the Page Setup / Background dialog for slide fills and margins."),
        _mcq(t_media, "To insert a chart into a presentation slide, go to:", ["Slide > Chart", "Insert > Chart", "Format > Chart", "View > Chart"], 1, "Insert > Chart inserts an editable chart object onto the slide.", difficulty="easy"),
        _mcq(t_views, "To delete an existing slide in Normal View, right-click on the slide in the Slides Pane and select:", ["Remove Slide", "Delete Slide", "Clear Slide", "Hide Slide"], 1, "Right-clicking a thumbnail in the Slides Pane and clicking 'Delete Slide' removes it.", difficulty="easy"),
        _mcq(t_media, "Which toolbar contains tools for drawing shapes like rectangles, ellipses, and lines?", ["Standard Toolbar", "Formatting Toolbar", "Drawing Toolbar", "Table Toolbar"], 2, "The Drawing Toolbar holds tools for rectangles, circles, lines, arrows, and connectors.", difficulty="easy"),
        _mcq(t_links, "To convert a presentation directly into a PDF file, go to:", ["File > Export As > Export as PDF", "Edit > Export as PDF", "Insert > Export as PDF", "Slide > Export as PDF"], 0, "File > Export As > Export as PDF exports slides into PDF format.", difficulty="easy"),
        _mcq(t_basics, "Which option in the 'Save As' dialog box allows saving a presentation compatible with Microsoft PowerPoint?", [".odt", ".ods", ".pptx", ".odg"], 2, "Choosing PowerPoint 2007-365 (.pptx) ensures compatibility with Microsoft PowerPoint.", difficulty="easy"),
        _mcq(t_basics, "What is the shortcut key to undo the last action in LibreOffice Impress?", ["Ctrl + Y", "Ctrl + Z", "Ctrl + X", "Ctrl + U"], 1, "Ctrl + Z undoes the most recent edit, while Ctrl + Y redoes it.", difficulty="easy"),
    ]


def _load_cbse_it_class10_pyqs(author_id: int) -> list[dict]:
    """Convert CBSE Class 10 IT (402) PYQ rows into pending ExamSetu question dicts."""
    letter_to_idx = {"A": 0, "B": 1, "C": 2, "D": 3}
    items = []
    for chapter, question, opt_a, opt_b, opt_c, opt_d, ans_letter, explanation in load_cbse_it_pyq_rows():
        idx = letter_to_idx.get(str(ans_letter).strip().upper(), 0)
        items.append(
            _q(
                author_id,
                "objective",
                "school_exam",
                "CBSE",
                "it_402",
                chapter,
                {
                    "prompt": question,
                    "options": [opt_a, opt_b, opt_c, opt_d],
                    "correctIndex": idx,
                    "explanation": explanation,
                },
                grade="Class 10",
                stream="All",
                difficulty="medium",
                status="pending",
            )
        )
    return items


def _cbse_class10_maths_standard_pyqs(author_id: int) -> list[dict]:
    """Return 40 CBSE Class 10 Mathematics Standard (041) PYQ/SQP questions (pending confirmation)."""
    def _mcq(topic: str, prompt: str, options: list[str], correct_idx: int, explanation: str) -> dict:
        return _q(
            author_id, "objective", "school_exam", "CBSE", "math", topic,
            {"prompt": prompt, "options": options, "correctIndex": correct_idx, "explanation": explanation},
            grade="Class 10", stream="All", difficulty="medium", status="pending",
        )

    def _tf(topic: str, prompt: str, correct_bool: bool, explanation: str) -> dict:
        return _q(
            author_id, "true_false", "school_exam", "CBSE", "math", topic,
            {"prompt": prompt, "correctBool": correct_bool, "explanation": explanation},
            grade="Class 10", stream="All", difficulty="medium", status="pending",
        )

    def _match(topic: str, prompt: str, pairs: list[tuple[str, str]], explanation: str) -> dict:
        return _q(
            author_id, "matching", "school_exam", "CBSE", "math", topic,
            {
                "prompt": prompt,
                "pairs": [{"left": left, "right": right} for left, right in pairs],
                "explanation": explanation,
            },
            grade="Class 10", stream="All", difficulty="medium", status="pending",
        )

    return [
        # Set 1 (Q1-Q20)
        _mcq(
            "Real Numbers: Fundamental Theorem of Arithmetic",
            "If the HCF of 65 and 117 is expressible in the form 65m − 117, then the value of m is: [CBSE SQP 2024–25]",
            ["4", "2", "1", "3"], 1,
            "Prime factorisation gives 65 = 5 × 13 and 117 = 3² × 13, so HCF(65, 117) = 13. Setting 65m − 117 = 13 gives 65m = 130 ⇒ m = 2.",
        ),
        _mcq(
            "Polynomials: Zeroes & Coefficients",
            "If α and β are the zeroes of the quadratic polynomial p(x) = x² − ax − b, then the value of α² + β² is: [CBSE Board 2024]",
            ["a² − 2b", "a² + 2b", "b² − 2a", "b² + 2a"], 1,
            "Here α + β = a and αβ = −b. Using the algebraic identity α² + β² = (α + β)² − 2αβ = a² − 2(−b) = a² + 2b.",
        ),
        _mcq(
            "Pair of Linear Equations: Parallel Lines",
            "If the lines given by 3x + 2ky = 2 and 2x + 5y + 1 = 0 are parallel, then the value of k is: [CBSE SQP 2023–24]",
            ["−5/4", "2/5", "15/4", "3/2"], 2,
            "For parallel lines, a₁/a₂ = b₁/b₂ ≠ c₁/c₂. Substituting coefficients: 3/2 = (2k)/5 ⇒ 4k = 15 ⇒ k = 15/4.",
        ),
        _mcq(
            "Quadratic Equations: Roots of Equation",
            "If one root of the quadratic equation 2x² + kx − 6 = 0 is 2, then the value of k is: [CBSE Board 2024]",
            ["1", "−1", "2", "−2"], 1,
            "Since x = 2 is a root, substituting x = 2 satisfies the equation: 2(2)² + k(2) − 6 = 0 ⇒ 8 + 2k − 6 = 0 ⇒ 2k = −2 ⇒ k = −1.",
        ),
        _mcq(
            "Arithmetic Progressions: Sum of First n Terms",
            "The sum of first 20 odd natural numbers is: [CBSE Board 2024]",
            ["100", "210", "400", "420"], 2,
            "The first 20 odd natural numbers form the A.P. 1, 3, 5, ..., 39 with a = 1, d = 2, n = 20. Sum S₂₀ = (20/2)[2(1) + (20 − 1)2] = 10(2 + 38) = 400 (or directly n² = 20² = 400).",
        ),
        _mcq(
            "Triangles: Criteria for Similarity",
            "In ΔABC and ΔPQR, ∠B = ∠Q, ∠R = ∠C and AB = 2PQ. Then, the two triangles are: [CBSE SQP 2024–25]",
            ["congruent but not similar", "similar but not congruent", "neither congruent nor similar", "congruent as well as similar"], 1,
            "Since two pairs of corresponding angles are equal (∠B = ∠Q and ∠C = ∠R), ΔABC ~ ΔPQR by AA similarity. However, since AB = 2PQ (corresponding sides are unequal), they are not congruent.",
        ),
        _mcq(
            "Coordinate Geometry: Section Formula",
            "The ratio in which the x-axis divides the line segment joining the points (2, −3) and (5, 6) is: [CBSE Board 2024]",
            ["1 : 2", "2 : 1", "3 : 5", "2 : 3"], 0,
            "Any point on the x-axis has y-coordinate = 0. Let the ratio be k : 1. By section formula, y = (6k − 3)/(k + 1) = 0 ⇒ 6k = 3 ⇒ k = 1/2, so the ratio is 1 : 2.",
        ),
        _mcq(
            "Introduction to Trigonometry: Specific Angles",
            "If 2 sin 2θ = √3, then the value of θ is: [CBSE Board 2024]",
            ["30°", "45°", "60°", "90°"], 0,
            "2 sin 2θ = √3 ⇒ sin 2θ = √3/2 = sin 60° ⇒ 2θ = 60° ⇒ θ = 30°.",
        ),
        _mcq(
            "Some Applications of Trigonometry: Heights & Distances",
            "From the top of a 7 m high building, the angle of elevation of the top of a cable tower is 60° and the angle of depression of its foot is 45°. The height of the tower is: [CBSE SQP 2023–24]",
            ["7(√3 − 1) m", "7(√3 + 1) m", "7√3 m", "14 m"], 1,
            "Horizontal distance d = 7 / tan 45° = 7 m. Height of tower above building = d tan 60° = 7√3 m. Total height of tower = 7 + 7√3 = 7(√3 + 1) m.",
        ),
        _mcq(
            "Circles: Tangents from External Point",
            "A quadrilateral ABCD is drawn to circumscribe a circle. If AB = 12 cm, BC = 15 cm, and CD = 14 cm, then AD is equal to: [CBSE Board 2024]",
            ["10 cm", "11 cm", "12 cm", "13 cm"], 1,
            "For a quadrilateral circumscribing a circle, sums of opposite sides are equal: AB + CD = BC + AD ⇒ 12 + 14 = 15 + AD ⇒ 26 = 15 + AD ⇒ AD = 11 cm.",
        ),
        _mcq(
            "Areas Related to Circles: Perimeter & Area",
            "If the perimeter and the area of a circle are numerically equal, then the radius of the circle is: [CBSE SQP 2024–25]",
            ["2 units", "π units", "4 units", "7 units"], 0,
            "Given 2πr = πr² (with r > 0). Dividing both sides by πr gives r = 2 units.",
        ),
        _mcq(
            "Surface Areas and Volumes: Combination of Solids",
            "A solid is in the shape of a cone standing on a hemisphere with both their radii being equal to 1 cm and the height of the cone being equal to its radius. The volume of the solid is: [CBSE Board 2024]",
            ["π cm³", "2π cm³", "3π cm³", "4π cm³"], 0,
            "Volume of solid = Volume of cone + Volume of hemisphere = (1/3)πr²h + (2/3)πr³. With r = 1 cm and h = 1 cm, Volume = (1/3)π(1)²(1) + (2/3)π(1)³ = (1/3 + 2/3)π = π cm³.",
        ),
        _mcq(
            "Statistics: Mean of Grouped Data",
            "If the mean of the following distribution is 2.6, then the value of y is: [Variable x: 1, 2, 3, 4, 5 | Frequency f: 4, 5, y, 1, 2] [CBSE SQP 2023–24]",
            ["3", "8", "13", "24"], 1,
            "Mean = Σ(fᵢxᵢ) / Σfᵢ ⇒ 2.6 = [1(4) + 2(5) + 3(y) + 4(1) + 5(2)] / (4 + 5 + y + 1 + 2) ⇒ 2.6 = (28 + 3y) / (12 + y) ⇒ 31.2 + 2.6y = 28 + 3y ⇒ 0.4y = 3.2 ⇒ y = 8.",
        ),
        _mcq(
            "Probability: Theoretical Probability (Cards)",
            "A card is selected at random from a well-shuffled deck of 52 playing cards. The probability of its being a red face card is: [CBSE Board 2024]",
            ["3/26", "3/13", "2/13", "1/2"], 0,
            "In a standard 52-card deck, there are 6 red face cards (Jack, Queen, and King of Hearts and Diamonds). Probability = 6/52 = 3/26.",
        ),
        _mcq(
            "Coordinate Geometry: Section Formula (Assertion-Reason)",
            "Assertion (A): The point (−1, 6) divides the line segment joining the points (−3, 10) and (6, −8) in the ratio 2 : 7 internally. Reason (R): Given three points, i.e. A, B, C form an equilateral triangle, then AB = BC = AC. [CBSE SQP 2024–25]",
            [
                "Both A and R are true and R is the correct explanation of A",
                "Both A and R are true but R is not the correct explanation of A",
                "A is true but R is false",
                "A is false but R is true",
            ], 1,
            "Using section formula in ratio 2 : 7: x = (2×6 + 7×(−3))/(2+7) = −9/9 = −1, y = (2×(−8) + 7×10)/9 = 54/9 = 6, so A is true. R is also a true geometric definition, but it does not explain A.",
        ),
        _mcq(
            "Probability: Leap & Non-Leap Year (Assertion-Reason)",
            "Assertion (A): The probability that a leap year has 53 Sundays is 2/7. Reason (R): The probability that a non-leap year has 53 Sundays is 5/7. [CBSE Board 2024]",
            [
                "Both A and R are true and R is the correct explanation of A",
                "Both A and R are true but R is not the correct explanation of A",
                "A is true but R is false",
                "A is false but R is true",
            ], 2,
            "A leap year has 366 days = 52 weeks + 2 extra days (7 possible pairs, 2 include Sunday), so P = 2/7 (A is true). A non-leap year has 365 days = 52 weeks + 1 extra day, so P = 1/7, not 5/7 (R is false).",
        ),
        _tf(
            "Quadratic Equations: Nature of Roots",
            "The quadratic equation 2x² − √5x + 1 = 0 has two distinct real roots. [CBSE Board / Exemplar Pattern]",
            False,
            "Discriminant D = b² − 4ac = (−√5)² − 4(2)(1) = 5 − 8 = −3 < 0. Since D < 0, the equation has no real roots.",
        ),
        _tf(
            "Triangles: Similarity vs Congruence",
            "All congruent triangles are similar, but all similar triangles need not be congruent. [CBSE Board / Exemplar Pattern]",
            True,
            "Congruent triangles have equal corresponding angles and equal corresponding sides (scale factor 1 : 1), so they are always similar; however, similar triangles can have different sizes.",
        ),
        _match(
            "Pair of Linear Equations: Graphical Representation",
            "Match each pair of linear equations in Column I with its graphical representation in Column II: [CBSE Board / Competency Pattern]",
            [
                ("x + 2y − 4 = 0 and 2x + 4y − 12 = 0", "Parallel lines"),
                ("x − 2y = 0 and 3x + 4y − 20 = 0", "Intersecting lines"),
                ("2x + 3y − 9 = 0 and 4x + 6y − 18 = 0", "Coincident lines"),
                ("x = 3 and y = 5", "Perpendicular lines at (3, 5)"),
            ],
            "(P) 1/2 = 2/4 ≠ 4/12 ⇒ Parallel lines. (Q) 1/3 ≠ −2/4 ⇒ Intersecting lines. (R) 2/4 = 3/6 = 9/18 ⇒ Coincident lines. (S) x = 3 (vertical) and y = 5 (horizontal) intersect perpendicularly at (3, 5).",
        ),
        _match(
            "Surface Areas and Volumes: Volume Formulas",
            "Match each 3D solid in Column I with its Volume formula in Column II (r = radius, h = height): [CBSE Board / Competency Pattern]",
            [
                ("Right Circular Cylinder", "πr²h"),
                ("Right Circular Cone", "(1/3)πr²h"),
                ("Sphere", "(4/3)πr³"),
                ("Hemisphere", "(2/3)πr³"),
            ],
            "Volume of cylinder = πr²h; cone = (1/3)πr²h; sphere = (4/3)πr³; hemisphere = (2/3)πr³.",
        ),

        # Set 2 (Q1-Q20)
        _mcq(
            "Real Numbers: HCF & Remainder Application",
            "What is the largest positive integer that divides 245 and 1029 leaving a remainder of 5 in each case?",
            ["15", "16", "24", "32"], 1,
            "Subtracting the remainder 5 from both numbers gives 245 − 5 = 240 and 1029 − 5 = 1024. Prime factorisation: 240 = 2⁴ × 3 × 5 and 1024 = 2¹⁰. The required largest divisor is HCF(240, 1024) = 2⁴ = 16.",
        ),
        _mcq(
            "Polynomials: Formation from Modified Zeroes",
            "If α and β are the zeroes of the quadratic polynomial p(x) = x² − 5x + 6, then which quadratic polynomial has zeroes (2α + 1) and (2β + 1)?",
            ["x² − 12x + 35", "x² + 12x + 35", "x² − 10x + 24", "x² − 12x + 29"], 0,
            "For x² − 5x + 6, α + β = 5 and αβ = 6. Sum of new zeroes = 2(α + β) + 2 = 2(5) + 2 = 12. Product = 4αβ + 2(α + β) + 1 = 4(6) + 2(5) + 1 = 35. Hence the polynomial is x² − 12x + 35.",
        ),
        _mcq(
            "Pair of Linear Equations: Digit Word Problem",
            "The sum of the digits of a two-digit number is 11. When the digits are reversed, the new number exceeds the original number by 27. What is the original number?",
            ["38", "47", "74", "83"], 1,
            "Let tens digit be x and units digit be y. Given x + y = 11 and (10y + x) − (10x + y) = 27 ⇒ y − x = 3. Adding gives 2y = 14 ⇒ y = 7, x = 4. Original number = 47.",
        ),
        _mcq(
            "Quadratic Equations: Reciprocal Roots",
            "If one root of the quadratic equation 3x² − 10x + k = 0 is the reciprocal of the other root, then the value of k is:",
            ["−3", "1/3", "3", "10"], 2,
            "Let the roots be α and 1/α. Product of roots = α × (1/α) = c/a ⇒ 1 = k/3 ⇒ k = 3.",
        ),
        _mcq(
            "Arithmetic Progressions: Sum from Given Terms",
            "If the 3rd term of an A.P. is 12 and the 9th term is 30, then what is the sum of the first 15 terms of this A.P.?",
            ["390", "405", "420", "450"], 1,
            "a₉ − a₃ = 6d = 30 − 12 = 18 ⇒ d = 3, and a = 12 − 2(3) = 6. S₁₅ = (15/2)[2(6) + 14(3)] = (15/2) × 54 = 405.",
        ),
        _mcq(
            "Triangles: Side Proportionality",
            "In ΔABC, XY || BC where X lies on AB and Y lies on AC. If AX = 4 cm, XB = 6 cm, and XY = 5 cm, then the length of BC is:",
            ["7.5 cm", "10.0 cm", "12.5 cm", "15.0 cm"], 2,
            "Since XY || BC, ΔAXY ~ ΔABC (AA similarity). Thus AX / AB = XY / BC ⇒ 4 / (4 + 6) = 5 / BC ⇒ 4 / 10 = 5 / BC ⇒ BC = 50 / 4 = 12.5 cm.",
        ),
        _mcq(
            "Coordinate Geometry: Equidistant Point on Y-Axis",
            "Find the coordinates of the point on the y-axis which is equidistant from the points A(6, 5) and B(−4, 3):",
            ["(0, 6)", "(0, 9)", "(0, −9)", "(0, 4)"], 1,
            "Let P(0, y) be on the y-axis. PA² = PB² ⇒ (0 − 6)² + (y − 5)² = (0 + 4)² + (y − 3)² ⇒ 61 − 10y = 25 − 6y ⇒ 4y = 36 ⇒ y = 9. Point is (0, 9).",
        ),
        _mcq(
            "Introduction to Trigonometry: Identities",
            "If sin θ + cos θ = √2 cos θ (where θ is an acute angle), then the value of tan θ is:",
            ["√2 − 1", "√2 + 1", "1/√2", "√2"], 0,
            "Dividing both sides of sin θ + cos θ = √2 cos θ by cos θ gives tan θ + 1 = √2 ⇒ tan θ = √2 − 1.",
        ),
        _mcq(
            "Some Applications of Trigonometry: Broken Flagpole",
            "A vertical flagpole breaks due to a storm and its top bends to touch the ground at a distance of 8 m from its base, making an angle of 30° with the ground. What was the original total height of the flagpole?",
            ["8√3 m", "12√3 m", "16√3 m", "24/√3 m"], 0,
            "Standing part h = 8 tan 30° = 8/√3 m, bent part l = 8 / cos 30° = 16/√3 m. Original height = h + l = 24/√3 = 8√3 m.",
        ),
        _mcq(
            "Circles: Tangents & Perimeter of Triangle",
            "A circle touches all four sides of a quadrilateral PQRS, and also touches the side BC of ΔABC externally at D while AB and AC produced touch it at E and F respectively. If the perimeter of ΔABC is 28 cm, then the length of tangent AE is:",
            ["7 cm", "14 cm", "21 cm", "28 cm"], 1,
            "Tangents from an external point are equal: AE = AF, BE = BD, CF = CD. Perimeter of ΔABC = AB + BD + CD + AC = (AB + BE) + (AC + CF) = AE + AF = 2AE ⇒ 2AE = 28 ⇒ AE = 14 cm.",
        ),
        _mcq(
            "Areas Related to Circles: Concentric Track",
            "The inner circumference of a circular running track is 220 m and the track is 7 m wide everywhere. Using π = 22/7, what is the outer radius of the track?",
            ["35 m", "38.5 m", "42 m", "49 m"], 2,
            "Inner circumference 2πr = 220 ⇒ 2 × (22/7) × r = 220 ⇒ r = 35 m. With width 7 m, outer radius R = 35 + 7 = 42 m.",
        ),
        _mcq(
            "Surface Areas and Volumes: Recasting Solids",
            "A metallic sphere of radius 6 cm is melted and recast into small spherical bullets each of radius 1 cm. How many such bullets can be made?",
            ["36", "72", "108", "216"], 3,
            "Number of bullets = [(4/3)π(6)³] / [(4/3)π(1)³] = 6³ / 1³ = 216.",
        ),
        _mcq(
            "Statistics: Cumulative Frequency Distribution",
            "For the following cumulative frequency table, what is the frequency of the class interval 20–30? [Below 10: 5 | Below 20: 13 | Below 30: 28 | Below 40: 43 | Below 50: 50]",
            ["13", "15", "28", "43"], 1,
            "Cumulative frequency below 20 is 13 and below 30 is 28. Frequency of class interval 20–30 = 28 − 13 = 15.",
        ),
        _mcq(
            "Probability: Multiples of 5 or 7",
            "A ticket is drawn at random from a bag containing tickets numbered from 1 to 40. What is the probability that the selected ticket bears a number which is a multiple of 5 or 7?",
            ["3/10", "13/40", "7/20", "11/40"], 0,
            "Multiples of 5: 8 numbers; multiples of 7: 5 numbers; common multiple (35): 1 number. Distinct outcomes = 8 + 5 − 1 = 12. Probability = 12/40 = 3/10.",
        ),
        _mcq(
            "Pair of Linear Equations: Coincident Lines (Assertion-Reason)",
            "Assertion (A): The pair of linear equations 4x + 6y − 14 = 0 and 6x + 9y − 21 = 0 represents coincident lines. Reason (R): Two linear equations a₁x + b₁y + c₁ = 0 and a₂x + b₂y + c₂ = 0 represent coincident lines if a₁/a₂ = b₁/b₂ = c₁/c₂.",
            [
                "Both A and R are true and R is the correct explanation of A",
                "Both A and R are true but R is not the correct explanation of A",
                "A is true but R is false",
                "A is false but R is true",
            ], 0,
            "Here a₁/a₂ = 4/6 = 2/3, b₁/b₂ = 6/9 = 2/3, and c₁/c₂ = −14/−21 = 2/3. All three ratios are equal, so the lines are coincident (A is true) and R explains A.",
        ),
        _mcq(
            "Surface Areas and Volumes: Combined Toy TSA (Assertion-Reason)",
            "Assertion (A): When a solid hemisphere of radius r is surmounted by a solid cone of the same base radius r and slant height l, the total surface area of the toy is πr(2r + l). Reason (R): The curved surface area of a hemisphere of radius r is 3πr².",
            [
                "Both A and R are true and R is the correct explanation of A",
                "Both A and R are true but R is not the correct explanation of A",
                "A is true but R is false",
                "A is false but R is true",
            ], 2,
            "Total surface area of toy = 2πr² + πrl = πr(2r + l) (A is true). Curved surface area of hemisphere is 2πr², not 3πr² (R is false).",
        ),
        _tf(
            "Arithmetic Progressions: Nonlinear nth Term",
            "The sequence defined by aₙ = 3n² + 2 forms an Arithmetic Progression.",
            False,
            "Consecutive terms are a₁ = 5, a₂ = 14, a₃ = 29; differences 9 and 15 are not constant. The nth term of an A.P. must be linear in n.",
        ),
        _tf(
            "Some Applications of Trigonometry: Angle of Elevation",
            "When an observer moves horizontally towards the base of a vertical tower, the angle of elevation of the top of the tower increases.",
            True,
            "As horizontal distance x decreases for fixed height h, tan θ = h/x increases; hence θ increases for θ ∈ (0°, 90°).",
        ),
        _match(
            "Quadratic Equations: Nature of Roots via Discriminant",
            "Match the quadratic equations in Column I with the nature of their roots in Column II:",
            [
                ("x² − 6x + 9 = 0", "Real and equal roots (D = 0)"),
                ("x² − 5x + 6 = 0", "Two distinct real roots (D > 0)"),
                ("x² + 2x + 5 = 0", "No real roots (D < 0)"),
                ("x² − 7x + 12 = 0", "Distinct rational roots x = 3, 4"),
            ],
            "(P) D = 0 ⇒ Real and equal roots. (Q) D = 1 > 0 ⇒ Two distinct real roots. (R) D = −16 < 0 ⇒ No real roots. (S) D = 1 > 0 with rational roots x = 3, 4.",
        ),
        _match(
            "Circles: Secants, Tangents & Chord Properties",
            "Match the geometric terms/configurations in Column I with their exact descriptions in Column II:",
            [
                ("A line intersecting a circle in two distinct points", "Secant"),
                ("Maximum number of parallel tangents to a circle", "2 parallel tangents"),
                ("Number of tangents from an external point", "Exactly 2 tangents"),
                ("Angle between tangent and radius at point of contact", "90°"),
            ],
            "A secant cuts a circle at two distinct points; at most 2 parallel tangents exist (at ends of a diameter); 2 tangents can be drawn from an external point; tangent is perpendicular (90°) to radius at contact.",
        ),
    ]


def get_seed_questions(admin_id: int, s1_id: int, s2_id: int, include_demo: bool = False) -> list[dict]:
    """Return stored seed questions; include starter demo exams only when include_demo=True."""
    stored = [
        *_load_cbse_it_class10_pyqs(s1_id),
        *_cbse_class10_maths_standard_pyqs(s1_id),
        *_spoken_tutorial_impress_questions(admin_id),
    ]
    if not include_demo:
        return stored
    return [
        # =====================================================================
        # GENERAL GK (National / Multi-state Competitive) - 10+ questions
        # =====================================================================
        _q(
            admin_id, "objective", "competitive", "General GK", "gk", "Indian Constitution",
            {
                "prompt": "Which Article of the Indian Constitution abolishes 'Untouchability'?",
                "options": ["Article 14", "Article 17", "Article 19", "Article 21"],
                "correctIndex": 1,
                "explanation": "Article 17 abolishes untouchability and forbids its practice in any form.",
            },
            {
                "prompt": "भारतीय संविधान का कौन सा अनुच्छेद 'अस्पृश्यता' का अंत करता है?",
                "options": ["अनुच्छेद 14", "अनुच्छेद 17", "अनुच्छेद 19", "अनुच्छेद 21"],
                "correctIndex": 1,
                "explanation": "अनुच्छेद 17 अस्पृश्यता को समाप्त करता है और इसके आचरण को दंडनीय बनाता है।",
            },
            {
                "prompt": "ભારતીય બંધારણનો કયો અનુચ્છેદ 'અસ્પૃશ્યતા' નાબૂદ કરે છે?",
                "options": ["અનુચ્છેદ 14", "અનુચ્છેદ 17", "અનુચ્છેદ 19", "અનુચ્છેદ 21"],
                "correctIndex": 1,
                "explanation": "અનુચ્છેદ 17 અસ્પૃશ્યતા નાબૂદ કરે છે અને તેના પાલન પર પ્રતિબંધ મૂકે છે.",
            },
            state_name="National", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "competitive", "General GK", "gk", "Indian Geography",
            {
                "prompt": "Look at the highlighted map image. Which Indian state has the longest coastline?",
                "options": ["Maharashtra", "Gujarat", "Tamil Nadu", "Andhra Pradesh"],
                "correctIndex": 1,
                "explanation": "Gujarat has the longest coastline in India (approx. 1,600 km).",
            },
            {
                "prompt": "दिए गए मानचित्र को देखकर बताएं कि भारत के किस राज्य की तटरेखा सबसे लंबी है?",
                "options": ["महाराष्ट्र", "गुजरात", "तमिलनाडु", "आंध्र प्रदेश"],
                "correctIndex": 1,
                "explanation": "गुजरात की तटरेखा भारत में सबसे लंबी (लगभग 1,600 किमी) है।",
            },
            {
                "prompt": "આપેલા નકશાનું અવલોકન કરી જણાવો કે ભારતના કયા રાજ્યનો દરિયાકિનારો સૌથી લાંબો છે?",
                "options": ["મહારાષ્ટ્ર", "ગુજરાત", "તમિલનાડુ", "આંધ્રપ્રદેશ"],
                "correctIndex": 1,
                "explanation": "ગુજરાત ભારતનો સૌથી લાંબો દરિયાકિનારો (લગભગ 1,600 કિમી) ધરાવે છે.",
            },
            state_name="National", difficulty="easy", verified_by=admin_id, image_data=IMG_INDIA_GUJARAT_MAP,
        ),
        _q(
            s1_id, "objective", "competitive", "General GK", "gk", "Indian Geography",
            {
                "prompt": "Through how many Indian states does the Tropic of Cancer pass?",
                "options": ["6 states", "7 states", "8 states", "9 states"],
                "correctIndex": 2,
                "explanation": "It passes through 8 states: Gujarat, Rajasthan, MP, Chhattisgarh, Jharkhand, West Bengal, Tripura, and Mizoram.",
            },
            {
                "prompt": "कर्क रेखा भारत के कितने राज्यों से होकर गुजरती है?",
                "options": ["6 राज्य", "7 राज्य", "8 राज्य", "9 राज्य"],
                "correctIndex": 2,
                "explanation": "कर्क रेखा भारत के 8 राज्यों (गुजरात, राजस्थान, म.प्र., छत्तीसगढ़, झारखंड, प. बंगाल, त्रिपुरा, मिजोरम) से गुजरती है।",
            },
            {
                "prompt": "કર્કવૃત્ત ભારતના કેટલા રાજ્યોમાંથી પસાર થાય છે?",
                "options": ["6 રાજ્યો", "7 રાજ્યો", "8 રાજ્યો", "9 રાજ્યો"],
                "correctIndex": 2,
                "explanation": "કર્કવૃત્ત ગુજરાત, રાજસ્થાન, મધ્યપ્રદેશ સહિત ભારતના 8 રાજ્યોમાંથી પસાર થાય છે.",
            },
            state_name="National", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "competitive", "General GK", "gk", "Road Safety & Symbols",
            {
                "prompt": "Photo Recognition: What does the shown traffic sign indicate?",
                "options": ["Speed Limit", "No Entry", "Hospital Ahead", "One Way"],
                "correctIndex": 1,
                "explanation": "A red circle with a horizontal white bar indicates 'No Entry'.",
            },
            {
                "prompt": "चित्र पहचान: दिखाया गया ट्रैफिक संकेत क्या दर्शाता है?",
                "options": ["गति सीमा", "प्रवेश निषेध (No Entry)", "आगे अस्पताल", "एकतरफा मार्ग"],
                "correctIndex": 1,
                "explanation": "लाल वृत्त के बीच सफेद क्षैतिज पट्टी 'प्रवेश निषेध' (No Entry) दर्शाती है।",
            },
            {
                "prompt": "ફોટો ઓળખ: દર્શાવેલ ટ્રાફિક ચિહ્ન શું દર્શાવે છે?",
                "options": ["ઝડપ મર્યાદા", "પ્રવેશ બંધ (No Entry)", "આગળ હોસ્પિટલ", "એકમાર્ગી રસ્તો"],
                "correctIndex": 1,
                "explanation": "લાલ વર્તુળમાં સફેદ આડી પટ્ટી 'પ્રવેશ બંધ' (No Entry) સૂચવે છે.",
            },
            state_name="National", difficulty="easy", verified_by=admin_id, image_data=IMG_TRAFFIC_NO_ENTRY,
        ),
        _q(
            admin_id, "true_false", "competitive", "General GK", "polity", "Indian Parliament",
            {
                "prompt": "The Rajya Sabha is a permanent house and cannot be dissolved.",
                "correctBool": True,
                "explanation": "Under Article 83(1), Rajya Sabha is not subject to dissolution; one-third of its members retire every two years.",
            },
            {
                "prompt": "राज्यसभा एक स्थायी सदन है और इसे भंग नहीं किया जा सकता।",
                "correctBool": True,
                "explanation": "अनुच्छेद 83(1) के अनुसार राज्यसभा कभी भंग नहीं होती, इसके एक-तिहाई सदस्य हर दो वर्ष में सेवानिवृत्त होते हैं।",
            },
            {
                "prompt": "રાજ્યસભા એક કાયમી ગૃહ છે અને તેનું વિસર્જન થઈ શકતું નથી.",
                "correctBool": True,
                "explanation": "અનુચ્છેદ 83(1) મુજબ રાજ્યસભા કાયમી ગૃહ છે; દર બે વર્ષે તેના એક તૃતીયાંશ સભ્યો નિવૃત્ત થાય છે.",
            },
            state_name="National", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "one_word", "competitive", "General GK", "gk", "Space & Science",
            {
                "prompt": "Which Indian space agency launched Chandrayaan-3? (Abbreviation)",
                "answer": "ISRO",
                "acceptableAnswers": ["isro"],
                "hint": "Indian Space Research Organisation",
                "explanation": "ISRO successfully landed Chandrayaan-3 near the lunar south pole in August 2023.",
            },
            {
                "prompt": "चंद्रयान-3 किस भारतीय अंतरिक्ष एजेंसी द्वारा लॉन्च किया गया था? (संक्षिप्त नाम)",
                "answer": "ISRO",
                "acceptableAnswers": ["isro", "इसरो"],
                "hint": "भारतीय अंतरिक्ष अनुसंधान संगठन",
                "explanation": "ISRO ने अगस्त 2023 में चंद्रयान-3 को चंद्रमा के दक्षिणी ध्रुव के पास उतारा।",
            },
            {
                "prompt": "ચંદ્રયાન-3 કઈ ભારતીય અવકાશ સંસ્થા દ્વારા લોન્ચ કરવામાં આવ્યું હતું? (ટૂંકું નામ)",
                "answer": "ISRO",
                "acceptableAnswers": ["isro", "ઇસરો"],
                "hint": "ઇન્ડિયન સ્પેસ રિસર્ચ ઓર્ગેનાઇઝેશન",
                "explanation": "ISRO એ ઓગસ્ટ 2023 માં ચંદ્રયાન-3 સફળતાપૂર્વક ચંદ્ર પર ઉતાર્યું હતું.",
            },
            state_name="National", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "matching", "competitive", "General GK", "gk", "National Symbols & Days",
            {
                "prompt": "Match the National Days with their dates:",
                "pairs": [
                    {"left": "Republic Day", "right": "26 January"},
                    {"left": "National Science Day", "right": "28 February"},
                    {"left": "Teachers' Day (India)", "right": "5 September"},
                ],
                "explanation": "26 Jan is Republic Day, 28 Feb commemorates Raman Effect, and 5 Sep honors Dr. S. Radhakrishnan.",
            },
            {
                "prompt": "राष्ट्रीय दिवसों का उनकी तिथियों से मिलान करें:",
                "pairs": [
                    {"left": "गणतंत्र दिवस", "right": "26 जनवरी"},
                    {"left": "राष्ट्रीय विज्ञान दिवस", "right": "28 फरवरी"},
                    {"left": "शिक्षक दिवस", "right": "5 सितंबर"},
                ],
                "explanation": "26 जनवरी गणतंत्र दिवस, 28 फरवरी रमन प्रभाव दिवस और 5 सितंबर शिक्षक दिवस है।",
            },
            {
                "prompt": "રાષ્ટ્રીય દિવસોને તેમની તારીખ સાથે જોડો:",
                "pairs": [
                    {"left": "પ્રજાસત્તાક દિન", "right": "26 જાન્યુઆરી"},
                    {"left": "રાષ્ટ્રીય વિજ્ઞાન દિવસ", "right": "28 ફેબ્રુઆરી"},
                    {"left": "શિક્ષક દિન", "right": "5 સપ્ટેમ્બર"},
                ],
                "explanation": "26 જાન્યુઆરી પ્રજાસત્તાક દિન, 28 ફેબ્રુઆરી રાષ્ટ્રીય વિજ્ઞાન દિવસ અને 5 સપ્ટેમ્બર શિક્ષક દિન છે.",
            },
            state_name="National", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "fill_blank", "competitive", "General GK", "polity", "Fundamental Rights",
            {
                "prompt": "The Right to Education (Article 21A) provides free education to children aged 6 to ____ years.",
                "answer": "14",
                "acceptableAnswers": ["14", "fourteen"],
                "hint": "Two digits after 13",
                "explanation": "86th Constitutional Amendment (2002) inserted Article 21A for ages 6 to 14 years.",
            },
            {
                "prompt": "शिक्षा का अधिकार (अनुच्छेद 21A) 6 से ____ वर्ष के बच्चों को निःशुल्क शिक्षा प्रदान करता है।",
                "answer": "14",
                "acceptableAnswers": ["14", "चौदह"],
                "hint": "13 के बाद की संख्या",
                "explanation": "86वें संविधान संशोधन द्वारा 6 से 14 वर्ष के बच्चों के लिए शिक्षा का मौलिक अधिकार जोड़ा गया।",
            },
            {
                "prompt": "શિક્ષણનો અધિકાર (અનુચ્છેદ 21A) 6 થી ____ વર્ષના બાળકોને મફત શિક્ષણ આપે છે.",
                "answer": "14",
                "acceptableAnswers": ["14", "ચૌદ"],
                "hint": "13 પછીની સંખ્યા",
                "explanation": "86મા બંધારણીય સુધારાથી 6 થી 14 વર્ષના બાળકોને મફત અને ફરજિયાત શિક્ષણનો અધિકાર મળ્યો.",
            },
            state_name="National", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            s2_id, "objective", "competitive", "General GK", "history", "Freedom Movement",
            {
                "prompt": "Who founded the 'Brahmo Samaj' in 1828?",
                "options": ["Swami Vivekananda", "Raja Ram Mohan Roy", "Dayananda Saraswati", "Ishwar Chandra Vidyasagar"],
                "correctIndex": 1,
                "explanation": "Raja Ram Mohan Roy founded Brahmo Samaj in Calcutta in 1828.",
            },
            {
                "prompt": "1828 में 'ब्रह्म समाज' की स्थापना किसने की थी?",
                "options": ["स्वामी विवेकानंद", "राजा राममोहन राय", "दयानंद सरस्वती", "ईश्वर चंद्र विद्यासागर"],
                "correctIndex": 1,
                "explanation": "राजा राममोहन राय ने 1828 में कलकत्ता में ब्रह्म समाज की स्थापना की थी।",
            },
            {
                "prompt": "1828 માં 'બ્રહ્મો સમાજ'ની સ્થાપના કોણે કરી હતી?",
                "options": ["સ્વામી વિવેકાનંદ", "રાજા રામમોહન રોય", "દયાનંદ સરસ્વતી", "ઈશ્વરચંદ્ર વિદ્યાસાગર"],
                "correctIndex": 1,
                "explanation": "રાજા રામમોહન રોયે 1828માં કોલકાતામાં બ્રહ્મો સમાજની સ્થાપના કરી હતી.",
            },
            state_name="National", difficulty="medium", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "competitive", "General GK", "gk", "Freshwater Lakes",
            {
                "prompt": "Which is the largest freshwater lake in India?",
                "options": ["Chilika Lake", "Wular Lake", "Sambhar Lake", "Pulicat Lake"],
                "correctIndex": 1,
                "explanation": "Wular Lake in Jammu & Kashmir is the largest freshwater lake in India.",
            },
            {
                "prompt": "भारत की सबसे बड़ी मीठे पानी की झील कौन सी है?",
                "options": ["चिल्का झील", "वुलर झील", "सांभर झील", "पुलिकट झील"],
                "correctIndex": 1,
                "explanation": "जम्मू-कश्मीर में स्थित वुलर झील भारत की सबसे बड़ी मीठे पानी की झील है।",
            },
            {
                "prompt": "ભારતનું સૌથી મોટું મીઠા પાણીનું સરોવર કયું છે?",
                "options": ["ચિલ્કા સરોવર", "વુલર સરોવર", "સાંભર સરોવર", "પુલિકટ સરોવર"],
                "correctIndex": 1,
                "explanation": "જમ્મુ-કાશ્મીરમાં આવેલું વુલર સરોવર ભારતનું સૌથી મોટું મીઠા પાણીનું સરોવર છે.",
            },
            state_name="National", difficulty="easy", verified_by=admin_id,
        ),

        # =====================================================================
        # BANK PRO & BANK CLERK (Reasoning, Math, Banking Awareness, English, Computer)
        # =====================================================================
        _q(
            admin_id, "objective", "competitive", "Bank PRO", "math", "Data Interpretation",
            {
                "prompt": "Photo Recognition: Based on the quarterly sales bar chart, what is the average sales across Q1 to Q4?",
                "options": ["40.0", "42.5", "45.0", "47.5"],
                "correctIndex": 1,
                "explanation": "Total = 30 + 45 + 55 + 40 = 170. Average = 170 / 4 = 42.5.",
            },
            {
                "prompt": "चित्र पहचान: दिए गए बार चार्ट के अनुसार Q1 से Q4 तक औसत बिक्री क्या है?",
                "options": ["40.0", "42.5", "45.0", "47.5"],
                "correctIndex": 1,
                "explanation": "कुल = 30 + 45 + 55 + 40 = 170; औसत = 170 / 4 = 42.5।",
            },
            {
                "prompt": "ફોટો ઓળખ: આપેલા બાર ચાર્ટ મુજબ Q1 થી Q4 નું સરેરાશ વેચાણ કેટલું છે?",
                "options": ["40.0", "42.5", "45.0", "47.5"],
                "correctIndex": 1,
                "explanation": "કુલ = 30 + 45 + 55 + 40 = 170; સરેરાશ = 170 / 4 = 42.5.",
            },
            state_name="National", difficulty="medium", verified_by=admin_id, image_data=IMG_BAR_CHART,
        ),
        _q(
            admin_id, "objective", "competitive", "Bank PRO", "banking_awareness", "RBI & Monetary Policy",
            {
                "prompt": "Which rate is the interest rate at which the Reserve Bank of India lends short-term funds to commercial banks?",
                "options": ["Reverse Repo Rate", "Repo Rate", "CRR", "SLR"],
                "correctIndex": 1,
                "explanation": "Repo Rate is the rate at which RBI lends money to commercial banks against government securities.",
            },
            {
                "prompt": "वह ब्याज दर क्या कहलाती है जिस पर RBI वाणिज्यिक बैंकों को अल्पकालिक ऋण देता है?",
                "options": ["रिवर्स रेपो दर", "रेपो दर (Repo Rate)", "CRR", "SLR"],
                "correctIndex": 1,
                "explanation": "रेपो दर वह दर है जिस पर भारतीय रिज़र्व बैंक बैंकों को अल्पकालिक ऋण प्रदान करता है।",
            },
            {
                "prompt": "RBI વાણિજ્યિક બેંકોને ટૂંકા ગાળાનું ધિરાણ કયા વ્યાજ દરે આપે છે?",
                "options": ["રિવર્સ રેપો રેટ", "રેપો રેટ", "CRR", "SLR"],
                "correctIndex": 1,
                "explanation": "રેપો રેટ એ દર છે જેના પર RBI વાણિજ્યિક બેંકોને ટૂંકા ગાળાનું ધિરાણ આપે છે.",
            },
            state_name="National", difficulty="medium", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "competitive", "Bank PRO", "reasoning", "Number Series",
            {
                "prompt": "Find the next number in the series: 7, 14, 28, 56, ?",
                "options": ["98", "112", "104", "120"],
                "correctIndex": 1,
                "explanation": "Each term is multiplied by 2: 56 × 2 = 112.",
            },
            {
                "prompt": "श्रृंखला में अगला पद ज्ञात कीजिए: 7, 14, 28, 56, ?",
                "options": ["98", "112", "104", "120"],
                "correctIndex": 1,
                "explanation": "प्रत्येक संख्या पिछली संख्या की दोगुनी है: 56 × 2 = 112।",
            },
            {
                "prompt": "શ્રેણીમાં આગળની સંખ્યા શોધો: 7, 14, 28, 56, ?",
                "options": ["98", "112", "104", "120"],
                "correctIndex": 1,
                "explanation": "દરેક પદ અગાઉના પદના બમણું છે: 56 × 2 = 112.",
            },
            state_name="National", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "competitive", "Bank Clerk", "computer", "Networking & Protocols",
            {
                "prompt": "Which protocol is used for secure encrypted communication on the Web?",
                "options": ["FTP", "HTTP", "HTTPS", "SMTP"],
                "correctIndex": 2,
                "explanation": "HTTPS uses TLS/SSL encryption over HTTP.",
            },
            {
                "prompt": "वेब पर सुरक्षित एन्क्रिप्टेड संचार के लिए किस प्रोटोकॉल का उपयोग किया जाता है?",
                "options": ["FTP", "HTTP", "HTTPS", "SMTP"],
                "correctIndex": 2,
                "explanation": "HTTPS, HTTP के ऊपर TLS/SSL एन्क्रिप्शन का उपयोग करता है।",
            },
            {
                "prompt": "વેબ પર સુરક્ષિત એન્ક્રિપ્ટેડ સંચાર માટે કયો પ્રોટોકોલ વપરાય છે?",
                "options": ["FTP", "HTTP", "HTTPS", "SMTP"],
                "correctIndex": 2,
                "explanation": "HTTPS સુરક્ષિત સંચાર માટે TLS/SSL એન્ક્રિપ્શનનો ઉપયોગ કરે છે.",
            },
            state_name="National", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "one_word", "competitive", "Bank Clerk", "banking_awareness", "Banking Codes",
            {
                "prompt": "How many characters are there in an IFSC code used in Indian banking?",
                "answer": "11",
                "acceptableAnswers": ["11", "eleven"],
                "hint": "First 4 letters + 0 + 6 branch characters",
                "explanation": "IFSC is an 11-character alphanumeric code.",
            },
            {
                "prompt": "भारतीय बैंकिंग में उपयोग होने वाले IFSC कोड में कुल कितने अक्षर/अंक होते हैं?",
                "answer": "11",
                "acceptableAnswers": ["11", "ग्यारह"],
                "hint": "प्रथम 4 अक्षर + 0 + 6 शाखा कोड",
                "explanation": "IFSC कोड 11 अल्फ़ान्यूमेरिक वर्णों का होता है।",
            },
            {
                "prompt": "ભારતીય બેંકિંગમાં વપરાતા IFSC કોડમાં કુલ કેટલા અક્ષરો/અંકો હોય છે?",
                "answer": "11",
                "acceptableAnswers": ["11", "અગિયાર"],
                "hint": "પ્રથમ 4 અક્ષર + 0 + 6 શાખા કોડ",
                "explanation": "IFSC કોડ 11 અક્ષરોનો આલ્ફાન્યૂમેરિક કોડ હોય છે.",
            },
            state_name="National", difficulty="easy", verified_by=admin_id,
        ),

        # =====================================================================
        # PATWARI & GRAMSEVAK (Gujarat, Rajasthan, MP State GK + Rural Economy + Math)
        # =====================================================================
        _q(
            admin_id, "objective", "competitive", "Patwari", "rural_economy", "Panchayati Raj",
            {
                "prompt": "Which Constitutional Amendment gave constitutional status to Panchayati Raj Institutions?",
                "options": ["42nd Amendment", "73rd Amendment", "74th Amendment", "86th Amendment"],
                "correctIndex": 1,
                "explanation": "The 73rd Constitutional Amendment Act, 1992 added Part IX and the 11th Schedule.",
            },
            {
                "prompt": "किस संविधान संशोधन ने पंचायती राज संस्थाओं को संवैधानिक दर्जा दिया?",
                "options": ["42वां संशोधन", "73वां संशोधन", "74वां संशोधन", "86वां संशोधन"],
                "correctIndex": 1,
                "explanation": "73वें संविधान संशोधन अधिनियम, 1992 ने भाग IX और 11वीं अनुसूची जोड़ी।",
            },
            {
                "prompt": "કયા બંધારણીય સુધારા દ્વારા પંચાયતી રાજ સંસ્થાઓને બંધારણીય દરજ્જો મળ્યો?",
                "options": ["42મો સુધારો", "73મો સુધારો", "74મો સુધારો", "86મો સુધારો"],
                "correctIndex": 1,
                "explanation": "73મા બંધારણીય સુધારા અધિનિયમ, 1992 દ્વારા ભાગ IX અને 11મી અનુસૂચિ ઉમેરાઈ.",
            },
            state_name="Rajasthan", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "competitive", "Patwari", "state_gk", "Rajasthan State GK",
            {
                "prompt": "From which district of Rajasthan was the three-tier Panchayati Raj system inaugurated in 1959?",
                "options": ["Jaipur", "Nagaur", "Udaipur", "Jodhpur"],
                "correctIndex": 1,
                "explanation": "PM Jawaharlal Nehru inaugurated Panchayati Raj in Nagaur on 2 October 1959.",
            },
            {
                "prompt": "1959 में राजस्थान के किस जिले से त्रि-स्तरीय पंचायती राज व्यवस्था का शुभारंभ हुआ था?",
                "options": ["जयपुर", "नागौर", "उदयपुर", "जोधपुर"],
                "correctIndex": 1,
                "explanation": "2 अक्टूबर 1959 को पं. नेहरू ने नागौर से पंचायती राज का शुभारंभ किया।",
            },
            {
                "prompt": "1959માં રાજસ્થાનના કયા જિલ્લામાંથી ત્રિ-સ્તરીય પંચાયતી રાજ વ્યવસ્થાનો પ્રારંભ થયો હતો?",
                "options": ["જયપુર", "નાગૌર", "ઉદયપુર", "જોધપુર"],
                "correctIndex": 1,
                "explanation": "2 ઓક્ટોબર 1959ના રોજ નાગૌરથી પંચાયતી રાજનો પ્રારંભ થયો હતો.",
            },
            state_name="Rajasthan", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "competitive", "Patwari", "state_gk", "Gujarat State GK",
            {
                "prompt": "Which river is known as the 'Lifeline of Gujarat'?",
                "options": ["Sabarmati", "Narmada", "Tapi", "Mahi"],
                "correctIndex": 1,
                "explanation": "Narmada (Sardar Sarovar Project) is called the Lifeline of Gujarat.",
            },
            {
                "prompt": "किस नदी को 'गुजरात की जीवनरेखा' कहा जाता है?",
                "options": ["साबरमती", "नर्मदा", "तापी", "माही"],
                "correctIndex": 1,
                "explanation": "नर्मदा नदी (सरदार सरोवर परियोजना) को गुजरात की जीवनरेखा कहा जाता है।",
            },
            {
                "prompt": "કઈ નદીને 'ગુજરાતની જીવાદોરી' કહેવામાં આવે છે?",
                "options": ["સાબરમતી", "નર્મદા", "તાપી", "મહી"],
                "correctIndex": 1,
                "explanation": "નર્મદા નદી (સરદાર સરોવર યોજના) ને ગુજરાતની જીવાદોરી કહેવામાં આવે છે.",
            },
            state_name="Gujarat", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "competitive", "Patwari", "state_gk", "MP State GK",
            {
                "prompt": "Which city in Madhya Pradesh is famous for the Bhimbetka Rock Shelters (UNESCO site)?",
                "options": ["Raisen", "Indore", "Gwalior", "Jabalpur"],
                "correctIndex": 0,
                "explanation": "Bhimbetka Rock Shelters are located in Raisen district of Madhya Pradesh.",
            },
            {
                "prompt": "मध्यप्रदेश के किस जिले में भीमबेटका की गुफाएं (UNESCO विश्व धरोहर) स्थित हैं?",
                "options": ["रायसेन", "इंदौर", "ग्वालियर", "जबलपुर"],
                "correctIndex": 0,
                "explanation": "भीमबेटका शैल आश्रय मध्यप्रदेश के रायसेन जिले में स्थित हैं।",
            },
            {
                "prompt": "મધ્યપ્રદેશના કયા જિલ્લામાં ભીમબેટકાની ગુફાઓ (UNESCO સ્થળ) આવેલી છે?",
                "options": ["રાયસેન", "ઈન્દોર", "ગ્વાલિયર", "જબલપુર"],
                "correctIndex": 0,
                "explanation": "ભીમબેટકાની પ્રાગૈતિહાસિક ગુફાઓ મધ્યપ્રદેશના રાયસેન જિલ્લામાં આવેલી છે.",
            },
            state_name="MP", difficulty="medium", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "competitive", "Gramsevak", "rural_economy", "Village Governance",
            {
                "prompt": "Who acts as the Secretary of the Gram Panchayat in India?",
                "options": ["Sarpanch", "Gram Sevak / Panchayat Secretary", "Tehsildar", "Block Pramukh"],
                "correctIndex": 1,
                "explanation": "The Gram Sevak / Panchayat Secretary maintains records and acts as secretary of the Gram Panchayat.",
            },
            {
                "prompt": "भारत में ग्राम पंचायत के सचिव के रूप में कौन कार्य करता है?",
                "options": ["सरपंच", "ग्राम सेवक / पंचायत सचिव", "तहसीलदार", "ब्लॉक प्रमुख"],
                "correctIndex": 1,
                "explanation": "ग्राम सेवक / पंचायत सचिव ग्राम पंचायत के अभिलेखों का रखरखाव व सचिवीय कार्य करता है।",
            },
            {
                "prompt": "ભારતમાં ગ્રામ પંચાયતના સચિવ તરીકે કોણ કાર્ય કરે છે?",
                "options": ["સરપંચ", "ગ્રામ સેવક / તલાટી કમ મંત્રી", "મામલતદાર", "તાલુકા પ્રમુખ"],
                "correctIndex": 1,
                "explanation": "ગ્રામ સેવક / તલાટી કમ મંત્રી ગ્રામ પંચાયતના દફતર અને સચિવ તરીકેની કામગીરી સંભાળે છે.",
            },
            state_name="Gujarat", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "one_word", "competitive", "Patwari", "math", "Land Measurement",
            {
                "prompt": "How many square meters are equal to 1 Hectare?",
                "answer": "10000",
                "acceptableAnswers": ["10000", "10,000"],
                "hint": "100 m × 100 m",
                "explanation": "1 Hectare = 10,000 square meters.",
            },
            {
                "prompt": "1 हेक्टेयर में कितने वर्ग मीटर होते हैं?",
                "answer": "10000",
                "acceptableAnswers": ["10000", "10,000"],
                "hint": "100 मीटर × 100 मीटर",
                "explanation": "1 हेक्टेयर = 10,000 वर्ग मीटर।",
            },
            {
                "prompt": "1 હેક્ટરમાં કેટલા ચોરસ મીટર હોય છે?",
                "answer": "10000",
                "acceptableAnswers": ["10000", "10,000"],
                "hint": "100 મીટર × 100 મીટર",
                "explanation": "1 હેક્ટર = 10,000 ચોરસ મીટર થાય છે.",
            },
            state_name="MP", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "competitive", "Patwari", "computer", "MS Excel & Office",
            {
                "prompt": "In MS Excel, every formula must begin with which symbol?",
                "options": ["#", "=", "@", "$"],
                "correctIndex": 1,
                "explanation": "In MS Excel, formulas always begin with an equals (=) sign.",
            },
            {
                "prompt": "MS Excel में प्रत्येक फॉर्मूला किस चिह्न से शुरू होना चाहिए?",
                "options": ["#", "=", "@", "$"],
                "correctIndex": 1,
                "explanation": "MS Excel में हर फॉर्मूला '=' (बराबर) चिह्न से शुरू होता है।",
            },
            {
                "prompt": "MS Excel માં દરેક ફોર્મ્યુલા કયા ચિહ્નથી શરૂ થવી જોઈએ?",
                "options": ["#", "=", "@", "$"],
                "correctIndex": 1,
                "explanation": "MS Excel માં દરેક ફોર્મ્યુલા '=' ચિહ્નથી શરૂ થાય છે.",
            },
            state_name="Rajasthan", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "true_false", "competitive", "Patwari", "rural_economy", "Revenue Records",
            {
                "prompt": "Khasra / Jamabandi is an official land and crop cultivation register maintained at village level.",
                "correctBool": True,
                "explanation": "Khasra/Jamabandi records land parcels, ownership, and crop details maintained by the Patwari.",
            },
            {
                "prompt": "खसरा / जमाबंदी ग्राम स्तर पर रखा जाने वाला आधिकारिक भूमि एवं फसल अभिलेख है।",
                "correctBool": True,
                "explanation": "पटवारी द्वारा खसरा/जमाबंदी में भूमि स्वामित्व एवं फसल का विवरण दर्ज किया जाता है।",
            },
            {
                "prompt": "ખસરા / 7-12 ઉતારો ગ્રામ્ય સ્તરે રાખવામાં આવતો સત્તાવાર જમીન અને પાકનો દસ્તાવેજ છે.",
                "correctBool": True,
                "explanation": "તલાટી / પટવારી દ્વારા જમીન અને પાકની વિગતો આ દસ્તાવેજમાં નોંધવામાં આવે છે.",
            },
            state_name="MP", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "matching", "competitive", "Patwari", "computer", "Keyboard Shortcuts",
            {
                "prompt": "Match each keyboard shortcut with its function:",
                "pairs": [
                    {"left": "Ctrl + C", "right": "Copy"},
                    {"left": "Ctrl + V", "right": "Paste"},
                    {"left": "Ctrl + Z", "right": "Undo"},
                ],
                "explanation": "Ctrl+C copies, Ctrl+V pastes, and Ctrl+Z undoes the last action.",
            },
            {
                "prompt": "प्रत्येक कीबोर्ड शॉर्टकट को उसके कार्य से मिलाएं:",
                "pairs": [
                    {"left": "Ctrl + C", "right": "कॉपी (Copy)"},
                    {"left": "Ctrl + V", "right": "पेस्ट (Paste)"},
                    {"left": "Ctrl + Z", "right": "अन्डू (Undo)"},
                ],
                "explanation": "Ctrl+C से कॉपी, Ctrl+V से पेस्ट और Ctrl+Z से Undo होता है।",
            },
            {
                "prompt": "દરેક કીબોર્ડ શોર્ટકટને તેના કાર્ય સાથે જોડો:",
                "pairs": [
                    {"left": "Ctrl + C", "right": "કોપી (Copy)"},
                    {"left": "Ctrl + V", "right": "પેસ્ટ (Paste)"},
                    {"left": "Ctrl + Z", "right": "અન્ડૂ (Undo)"},
                ],
                "explanation": "Ctrl+C કોપી, Ctrl+V પેસ્ટ અને Ctrl+Z અન્ડૂ માટે વપરાય છે.",
            },
            state_name="Gujarat", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "fill_blank", "competitive", "Patwari", "hindi", "हिंदी समास",
            {
                "prompt": "'राजपुत्र' शब्द में ____ तत्पुरुष समास है।",
                "answer": "संबंध",
                "acceptableAnswers": ["संबंध", "sambandh"],
                "hint": "राजा का पुत्र",
                "explanation": "'राजा का पुत्र' में 'का' विभक्ति के कारण संबंध तत्पुरुष समास है।",
            },
            {
                "prompt": "'राजपुत्र' शब्द में ____ तत्पुरुष समास है।",
                "answer": "संबंध",
                "acceptableAnswers": ["संबंध", "sambandh"],
                "hint": "राजा का पुत्र",
                "explanation": "'राजा का पुत्र' में 'का' विभक्ति के कारण संबंध तत्पुरुष समास है।",
            },
            {
                "prompt": "'રાજપુત્ર' શબ્દમાં ____ તત્પુરુષ સમાસ છે.",
                "answer": "સંબંધ",
                "acceptableAnswers": ["સંબંધ", "संबंध", "sambandh"],
                "hint": "રાજાનો પુત્ર",
                "explanation": "'રાજાનો પુત્ર' માં 'નો' વિભક્તિ હોવાથી સંબંધ તત્પુરુષ સમાસ છે.",
            },
            state_name="MP", difficulty="medium", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "competitive", "Patwari", "gk", "State Capitals & Borders",
            {
                "prompt": "Which state shares its border with both Gujarat and Madhya Pradesh?",
                "options": ["Bihar", "Rajasthan", "Odisha", "Assam"],
                "correctIndex": 1,
                "explanation": "Rajasthan borders Gujarat to the southwest and Madhya Pradesh to the southeast.",
            },
            {
                "prompt": "कौन सा राज्य गुजरात और मध्यप्रदेश दोनों के साथ अपनी सीमा साझा करता है?",
                "options": ["बिहार", "राजस्थान", "ओडिशा", "असम"],
                "correctIndex": 1,
                "explanation": "राजस्थान गुजरात और मध्यप्रदेश दोनों राज्यों से सीमा साझा करता है।",
            },
            {
                "prompt": "કયું રાજ્ય ગુજરાત અને મધ્યપ્રદેશ બંને સાથે સરહદ ધરાવે છે?",
                "options": ["બિહાર", "રાજસ્થાન", "ઓડિશા", "આસામ"],
                "correctIndex": 1,
                "explanation": "રાજસ્થાન ગુજરાત અને મધ્યપ્રદેશ બંને રાજ્યોની સરહદે આવેલું છે.",
            },
            state_name="Rajasthan", difficulty="easy", verified_by=admin_id,
        ),

        # =====================================================================
        # TEACHER (TGT / PGT) & CTET
        # =====================================================================
        _q(
            admin_id, "objective", "competitive", "CTET", "pedagogy", "Child Development",
            {
                "prompt": "Who proposed the theory of 'Zone of Proximal Development' (ZPD)?",
                "options": ["Jean Piaget", "Lev Vygotsky", "B.F. Skinner", "Howard Gardner"],
                "correctIndex": 1,
                "explanation": "Lev Vygotsky introduced the socio-cultural theory and ZPD.",
            },
            {
                "prompt": "'समीपस्थ विकास का क्षेत्र' (ZPD) का सिद्धांत किसने प्रतिपादित किया?",
                "options": ["जीन पियाजे", "लेव वायगोत्स्की", "बी.एफ. स्किनर", "हॉवर्ड गार्डनर"],
                "correctIndex": 1,
                "explanation": "लेव वायगोत्स्की ने सामाजिक-सांस्कृतिक सिद्धांत और ZPD की अवधारणा दी।",
            },
            {
                "prompt": "'ઝોન ઓફ પ્રોક્સિમલ ડેવલપમેન્ટ' (ZPD) નો સિદ્ધાંત કોણે આપ્યો?",
                "options": ["જીન પિયાજે", "લેવ વાયગોત્સ્કી", "બી.એફ. સ્કિનર", "હોવર્ડ ગાર્ડનર"],
                "correctIndex": 1,
                "explanation": "લેવ વાયગોત્સ્કીએ સામાજિક-સાંસ્કૃતિક સિદ્ધાંત અને ZPD ની વિભાવના આપી.",
            },
            state_name="National", difficulty="medium", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "competitive", "Teacher (TGT)", "pedagogy", "NEP 2020",
            {
                "prompt": "What is the new curricular structure introduced under India's National Education Policy (NEP) 2020?",
                "options": ["10+2", "5+3+3+4", "6+3+3", "8+2+2"],
                "correctIndex": 1,
                "explanation": "NEP 2020 replaces 10+2 with the 5+3+3+4 pedagogical structure.",
            },
            {
                "prompt": "राष्ट्रीय शिक्षा नीति (NEP) 2020 के अंतर्गत नई शैक्षणिक संरचना क्या है?",
                "options": ["10+2", "5+3+3+4", "6+3+3", "8+2+2"],
                "correctIndex": 1,
                "explanation": "NEP 2020 में 10+2 के स्थान पर 5+3+3+4 संरचना लागू की गई है।",
            },
            {
                "prompt": "રાષ્ટ્રીય શિક્ષણ નીતિ (NEP) 2020 હેઠળ નવું અભ્યાસક્રમ માળખું શું છે?",
                "options": ["10+2", "5+3+3+4", "6+3+3", "8+2+2"],
                "correctIndex": 1,
                "explanation": "NEP 2020 માં 10+2 ને બદલે 5+3+3+4 માળખું અમલમાં આવ્યું છે.",
            },
            state_name="National", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "true_false", "competitive", "Teacher (PGT)", "pedagogy", "Assessment Methods",
            {
                "prompt": "Formative assessment is conducted during the learning process to provide ongoing feedback.",
                "correctBool": True,
                "explanation": "Formative assessment monitors student learning continuously to improve teaching and learning.",
            },
            {
                "prompt": "रचनात्मक मूल्यांकन (Formative Assessment) शिक्षण प्रक्रिया के दौरान निरंतर सुधार हेतु किया जाता है।",
                "correctBool": True,
                "explanation": "रचनात्मक मूल्यांकन सीखने की प्रक्रिया के बीच फीडबैक देने के लिए किया जाता है।",
            },
            {
                "prompt": "રચનાત્મક મૂલ્યાંકન (Formative Assessment) શીખવાની પ્રક્રિયા દરમિયાન સતત પ્રતિસાદ માટે કરવામાં આવે છે.",
                "correctBool": True,
                "explanation": "રચનાત્મક મૂલ્યાંકન અભ્યાસ દરમિયાન સુધારણા માટે કરવામાં આવે છે.",
            },
            state_name="National", difficulty="easy", verified_by=admin_id,
        ),

        # =====================================================================
        # JEE & NEET (Physics, Chemistry, Mathematics, Biology)
        # =====================================================================
        _q(
            admin_id, "objective", "competitive", "JEE", "physics", "Current Electricity",
            {
                "prompt": "Photo Recognition: In the given circuit (12V cell, R = 4Ω), what current does the ideal ammeter A read?",
                "options": ["2 A", "3 A", "4 A", "48 A"],
                "correctIndex": 1,
                "explanation": "By Ohm's Law, I = V / R = 12V / 4Ω = 3 A.",
            },
            {
                "prompt": "चित्र पहचान: दिए गए परिपथ (12V सेल, R = 4Ω) में आदर्श एमीटर A का पाठ्यांक क्या होगा?",
                "options": ["2 A", "3 A", "4 A", "48 A"],
                "correctIndex": 1,
                "explanation": "ओम के नियम से I = V / R = 12 / 4 = 3 A।",
            },
            {
                "prompt": "ફોટો ઓળખ: આપેલા પરિપથમાં (12V બેટરી, R = 4Ω) આદર્શ એમીટર A નું વાંચન કેટલું હશે?",
                "options": ["2 A", "3 A", "4 A", "48 A"],
                "correctIndex": 1,
                "explanation": "ઓહમના નિયમ મુજબ I = V / R = 12 / 4 = 3 A.",
            },
            state_name="National", difficulty="easy", verified_by=admin_id, image_data=IMG_SERIES_CIRCUIT,
        ),
        _q(
            admin_id, "objective", "competitive", "JEE", "math", "Calculus",
            {
                "prompt": "What is the derivative of sin(2x) with respect to x?",
                "options": ["cos(2x)", "2 cos(2x)", "-2 cos(2x)", "2 sin(2x)"],
                "correctIndex": 1,
                "explanation": "Using the chain rule, d/dx[sin(2x)] = 2 cos(2x).",
            },
            {
                "prompt": "x के सापेक्ष sin(2x) का अवकलज (derivative) क्या है?",
                "options": ["cos(2x)", "2 cos(2x)", "-2 cos(2x)", "2 sin(2x)"],
                "correctIndex": 1,
                "explanation": "शृंखला नियम से d/dx[sin(2x)] = 2 cos(2x)।",
            },
            {
                "prompt": "x ની સાપેક્ષે sin(2x) નું વિકલન શું થાય?",
                "options": ["cos(2x)", "2 cos(2x)", "-2 cos(2x)", "2 sin(2x)"],
                "correctIndex": 1,
                "explanation": "ચેઈન રૂલ મુજબ d/dx[sin(2x)] = 2 cos(2x).",
            },
            state_name="National", difficulty="medium", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "competitive", "JEE", "chemistry", "Atomic Structure",
            {
                "prompt": "Which quantum number determines the shape of an atomic orbital?",
                "options": ["Principal (n)", "Azimuthal (l)", "Magnetic (m)", "Spin (s)"],
                "correctIndex": 1,
                "explanation": "The azimuthal (subsidiary) quantum number l determines the orbital shape (s, p, d, f).",
            },
            {
                "prompt": "कौन सी क्वांटम संख्या परमाणु कक्षक (orbital) का आकार निर्धारित करती है?",
                "options": ["मुख्य (n)", "द्विगंशी / एज़िमुथल (l)", "चुंबकीय (m)", "चक्रण (s)"],
                "correctIndex": 1,
                "explanation": "द्विगंशी क्वांटम संख्या (l) कक्षक की आकृति (s, p, d, f) निर्धारित करती है।",
            },
            {
                "prompt": "કયો ક્વોન્ટમ આંક પરમાણ્વીય કક્ષક (orbital) નો આકાર નક્કી કરે છે?",
                "options": ["મુખ્ય (n)", "ગૌણ / એઝિમુથલ (l)", "ચુંબકીય (m)", "સ્પિન (s)"],
                "correctIndex": 1,
                "explanation": "ગૌણ ક્વોન્ટમ આંક (l) કક્ષકનો આકાર (s, p, d, f) દર્શાવે છે.",
            },
            state_name="National", difficulty="medium", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "competitive", "NEET", "biology", "Cell Biology",
            {
                "prompt": "Photo Recognition: Identify the green double-membrane organelle marked 'X' in the plant cell diagram.",
                "options": ["Mitochondria", "Chloroplast", "Golgi Body", "Lysosome"],
                "correctIndex": 1,
                "explanation": "Chloroplast contains chlorophyll and performs photosynthesis in plant cells.",
            },
            {
                "prompt": "चित्र पहचान: पादप कोशिका आरेख में 'X' द्वारा चिह्नित हरे अंगक की पहचान कीजिए।",
                "options": ["माइटोकॉन्ड्रिया", "हरितलवक (Chloroplast)", "गॉल्जीकाय", "लाइसोसोम"],
                "correctIndex": 1,
                "explanation": "हरितलवक (Chloroplast) में क्लोरोफिल होता है जो प्रकाश संश्लेषण करता है।",
            },
            {
                "prompt": "ફોટો ઓળખ: વનસ્પતિ કોષની આકૃતિમાં 'X' થી દર્શાવેલ લીલી અંગિકા ઓળખો.",
                "options": ["કણાભસૂત્ર", "હરિતકણ (Chloroplast)", "ગોલ્ગીકાય", "લાયસોસોમ"],
                "correctIndex": 1,
                "explanation": "હરિતકણ (Chloroplast) માં હરિતદ્રવ્ય હોય છે જે પ્રકાશસંશ્લેષણ કરે છે.",
            },
            state_name="National", difficulty="easy", verified_by=admin_id, image_data=IMG_PLANT_CELL_CHLOROPLAST,
        ),
        _q(
            admin_id, "objective", "competitive", "NEET", "biology", "Human Physiology",
            {
                "prompt": "Which chamber of the human heart pumps oxygenated blood into the aorta?",
                "options": ["Right Atrium", "Right Ventricle", "Left Atrium", "Left Ventricle"],
                "correctIndex": 3,
                "explanation": "The Left Ventricle has the thickest muscular wall and pumps oxygenated blood to the body via the aorta.",
            },
            {
                "prompt": "मानव हृदय का कौन सा कक्ष ऑक्सीजनयुक्त रक्त को महाधमनी (Aorta) में पंप करता है?",
                "options": ["दायां आलिंद", "दायां निलय", "बायां आलिंद", "बायां निलय"],
                "correctIndex": 3,
                "explanation": "बायां निलय (Left Ventricle) ऑक्सीजनयुक्त रक्त को महाधमनी के माध्यम से पूरे शरीर में भेजता है।",
            },
            {
                "prompt": "માનવ હૃદયનો કયો ખંડ ઓક્સિજનયુક્ત રુધિરને મહાધમનીમાં પંપ કરે છે?",
                "options": ["જમણું કર્ણક", "જમણું ક્ષેપક", "ડાબું કર્ણક", "ડાબું ક્ષેપક"],
                "correctIndex": 3,
                "explanation": "ડાબું ક્ષેપક (Left Ventricle) ઓક્સિજનયુક્ત રુધિરને મહાધમની દ્વારા શરીરમાં મોકલે છે.",
            },
            state_name="National", difficulty="medium", verified_by=admin_id,
        ),

        # =====================================================================
        # SCHOOL EXAMS — CLASSES 5 TO 10 (CBSE, GBSE, RBSE, MPBSE)
        # =====================================================================
        _q(
            admin_id, "objective", "school_exam", "CBSE", "science", "Acids, Bases & Salts",
            {
                "prompt": "Photo Recognition: On the pH scale shown, what is the pH value of pure neutral water at 25°C?",
                "options": ["2", "5", "7", "12"],
                "correctIndex": 2,
                "explanation": "Pure water is neutral and has a pH of exactly 7 at 25°C.",
            },
            {
                "prompt": "चित्र पहचान: दिखाए गए pH स्केल के अनुसार 25°C पर शुद्ध उदासीन जल का pH मान क्या होता है?",
                "options": ["2", "5", "7", "12"],
                "correctIndex": 2,
                "explanation": "शुद्ध जल उदासीन होता है और 25°C पर इसका pH मान 7 होता है।",
            },
            {
                "prompt": "ફોટો ઓળખ: દર્શાવેલ pH માપક્રમ મુજબ 25°C તાપમાને શુદ્ધ તટસ્થ પાણીનું pH મૂલ્ય કેટલું હોય છે?",
                "options": ["2", "5", "7", "12"],
                "correctIndex": 2,
                "explanation": "શુદ્ધ પાણી તટસ્થ છે અને 25°C પર તેનું pH મૂલ્ય 7 હોય છે.",
            },
            grade="Class 10", difficulty="easy", verified_by=admin_id, image_data=IMG_PH_SCALE,
        ),
        _q(
            admin_id, "objective", "school_exam", "CBSE", "math", "Triangles & Pythagoras",
            {
                "prompt": "Photo Recognition: In the right-angled triangle shown (legs 3 cm and 4 cm), find the hypotenuse.",
                "options": ["5 cm", "6 cm", "7 cm", "12 cm"],
                "correctIndex": 0,
                "explanation": "By Pythagoras theorem: √(3² + 4²) = √(9 + 16) = √25 = 5 cm.",
            },
            {
                "prompt": "चित्र पहचान: दिखाए गए समकोण त्रिभुज (भुजाएं 3 सेमी और 4 सेमी) का कर्ण ज्ञात कीजिए।",
                "options": ["5 सेमी", "6 सेमी", "7 सेमी", "12 सेमी"],
                "correctIndex": 0,
                "explanation": "पाइथागोरस प्रमेय से √(3² + 4²) = √25 = 5 सेमी।",
            },
            {
                "prompt": "ફોટો ઓળખ: આપેલા કાટકોણ ત્રિકોણમાં (બાજુઓ 3 સેમી અને 4 સેમી) કર્ણની લંબાઈ શોધો.",
                "options": ["5 સેમી", "6 સેમી", "7 સેમી", "12 સેમી"],
                "correctIndex": 0,
                "explanation": "પાયથાગોરસ પ્રમેય મુજબ √(3² + 4²) = √25 = 5 સેમી.",
            },
            grade="Class 10", difficulty="easy", verified_by=admin_id, image_data=IMG_RIGHT_TRIANGLE,
        ),
        _q(
            admin_id, "objective", "school_exam", "CBSE", "science", "Light - Reflection & Refraction",
            {
                "prompt": "Which mirror is commonly used as a rear-view mirror in vehicles?",
                "options": ["Plane mirror", "Concave mirror", "Convex mirror", "Parabolic mirror"],
                "correctIndex": 2,
                "explanation": "A convex mirror gives an erect, diminished image with a wider field of view.",
            },
            {
                "prompt": "वाहनों में पश्च-दृश्य (Rear-view) दर्पण के रूप में किस दर्पण का उपयोग होता है?",
                "options": ["समतल दर्पण", "अवतल दर्पण", "उत्तल दर्पण", "परवलयिक दर्पण"],
                "correctIndex": 2,
                "explanation": "उत्तल दर्पण सीधा, छोटा प्रतिबिंब और विस्तृत दृष्टि क्षेत्र देता है।",
            },
            {
                "prompt": "વાહનોમાં પાછળનું દ્રશ્ય જોવા (Rear-view mirror) માટે કયો અરીસો વપરાય છે?",
                "options": ["સમતલ અરીસો", "અંતર્ગોળ અરીસો", "બહિર્ગોળ અરીસો", "પરવલયાકાર અરીસો"],
                "correctIndex": 2,
                "explanation": "બહિર્ગોળ અરીસો સીધું, નાનું પ્રતિબિંબ અને વિશાળ દ્રષ્ટિક્ષેત્ર આપે છે.",
            },
            grade="Class 10", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "one_word", "school_exam", "CBSE", "science", "Carbon & its Compounds",
            {
                "prompt": "What is the functional group present in Ethanol (CH₃CH₂OH)?",
                "answer": "Alcohol",
                "acceptableAnswers": ["alcohol", "-oh", "hydroxyl"],
                "hint": "-OH group",
                "explanation": "Ethanol contains the hydroxyl (-OH) functional group, known as Alcohol.",
            },
            {
                "prompt": "एथेनॉल (CH₃CH₂OH) में कौन सा क्रियात्मक समूह उपस्थित होता है?",
                "answer": "ऐल्कोहॉल",
                "acceptableAnswers": ["ऐल्कोहॉल", "alcohol", "-oh", "हाइड्रॉक्सिल"],
                "hint": "-OH समूह",
                "explanation": "एथेनॉल में -OH (ऐल्कोहॉल / हाइड्रॉक्सिल) क्रियात्मक समूह होता है।",
            },
            {
                "prompt": "ઇથેનોલ (CH₃CH₂OH) માં કયો ક્રિયાશીલ સમૂહ હાજર હોય છે?",
                "answer": "આલ્કોહોલ",
                "acceptableAnswers": ["આલ્કોહોલ", "alcohol", "-oh"],
                "hint": "-OH સમૂહ",
                "explanation": "ઇથેનોલમાં -OH (આલ્કોહોલ) ક્રિયાશીલ સમૂહ હોય છે.",
            },
            grade="Class 10", difficulty="medium", verified_by=admin_id,
        ),
        _q(
            admin_id, "matching", "school_exam", "CBSE", "science", "Electricity",
            {
                "prompt": "Match the electrical quantity with its SI unit:",
                "pairs": [
                    {"left": "Electric Current", "right": "Ampere"},
                    {"left": "Potential Difference", "right": "Volt"},
                    {"left": "Resistance", "right": "Ohm"},
                ],
                "explanation": "Current is measured in Ampere (A), Voltage in Volt (V), Resistance in Ohm (Ω).",
            },
            {
                "prompt": "विद्युत राशि का उसके SI मात्रक से मिलान करें:",
                "pairs": [
                    {"left": "विद्युत धारा", "right": "एम्पीयर"},
                    {"left": "विभवांतर", "right": "वोल्ट"},
                    {"left": "प्रतिरोध", "right": "ओम"},
                ],
                "explanation": "धारा का मात्रक एम्पीयर, विभवांतर का वोल्ट और प्रतिरोध का ओम है।",
            },
            {
                "prompt": "વિદ્યુત રાશિને તેના SI એકમ સાથે જોડો:",
                "pairs": [
                    {"left": "વિદ્યુત પ્રવાહ", "right": "એમ્પિયર"},
                    {"left": "વિદ્યુત સ્થિતિમાનનો તફાવત", "right": "વોલ્ટ"},
                    {"left": "અવરોધ", "right": "ઓહમ"},
                ],
                "explanation": "પ્રવાહનો એકમ એમ્પિયર, વોલ્ટેજનો વોલ્ટ અને અવરોધનો એકમ ઓહમ છે.",
            },
            grade="Class 10", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "true_false", "school_exam", "CBSE", "science", "Chemical Reactions",
            {
                "prompt": "Respiration is an exothermic process because energy is released during the breakdown of glucose.",
                "correctBool": True,
                "explanation": "During respiration, glucose combines with oxygen to release energy, making it exothermic.",
            },
            {
                "prompt": "श्वसन एक ऊष्माक्षेपी (Exothermic) अभिक्रिया है क्योंकि ग्लूकोज़ के विघटन से ऊर्जा मुक्त होती है।",
                "correctBool": True,
                "explanation": "श्वसन के दौरान ग्लूकोज़ के ऑक्सीकरण से ऊर्जा निकलती है, अतः यह ऊष्माक्षेपी प्रक्रिया है।",
            },
            {
                "prompt": "શ્વસન એ ઉષ્માક્ષેપક (Exothermic) પ્રક્રિયા છે કારણ કે ગ્લુકોઝના વિઘટનથી ઊર્જા મુક્ત થાય છે.",
                "correctBool": True,
                "explanation": "શ્વસન દરમિયાન ગ્લુકોઝનું ઓક્સિડેશન થઈ ઊર્જા મુક્ત થાય છે.",
            },
            grade="Class 10", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "fill_blank", "school_exam", "CBSE", "science", "Control & Coordination",
            {
                "prompt": "The gap between two adjacent neurons across which nerve impulses pass is called a ____.",
                "answer": "Synapse",
                "acceptableAnswers": ["synapse"],
                "hint": "Starts with S",
                "explanation": "A synapse is the microscopic junction between the axon terminal of one neuron and the dendrite of the next.",
            },
            {
                "prompt": "दो तंत्रिका कोशिकाओं (Neurons) के मध्य के सूक्ष्म रिक्त स्थान को ____ कहते हैं।",
                "answer": "सिनेप्स",
                "acceptableAnswers": ["सिनेप्स", "synapse"],
                "hint": "अंतर्ग्रथन / Synapse",
                "explanation": "दो न्यूरॉन के बीच की संधि को सिनेप्स (Synapse) कहते हैं।",
            },
            {
                "prompt": "બે ચેતાકોષો વચ્ચેના સૂક્ષ્મ અવકાશને ____ કહેવામાં આવે છે.",
                "answer": "ચેતોપાગમ",
                "acceptableAnswers": ["ચેતોપાગમ", "synapse", "સિનેપ્સ"],
                "hint": "Synapse",
                "explanation": "બે ચેતાકોષો વચ્ચેના જોડાણને ચેતોપાગમ (Synapse) કહેવાય છે.",
            },
            grade="Class 10", difficulty="medium", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "school_exam", "CBSE", "computer", "Networking & Web",
            {
                "prompt": "What does 'HTML' stand for in web development?",
                "options": [
                    "Hyper Text Markup Language",
                    "High Transfer Machine Language",
                    "Hyper Tool Multi Language",
                    "Home Text Marking Language",
                ],
                "correctIndex": 0,
                "explanation": "HTML stands for Hyper Text Markup Language.",
            },
            {
                "prompt": "वेब विकास में 'HTML' का पूर्ण रूप क्या है?",
                "options": [
                    "Hyper Text Markup Language",
                    "High Transfer Machine Language",
                    "Hyper Tool Multi Language",
                    "Home Text Marking Language",
                ],
                "correctIndex": 0,
                "explanation": "HTML का पूरा नाम Hyper Text Markup Language है।",
            },
            {
                "prompt": "વેબ ડેવલપમેન્ટમાં 'HTML' નું પૂરું નામ શું છે?",
                "options": [
                    "Hyper Text Markup Language",
                    "High Transfer Machine Language",
                    "Hyper Tool Multi Language",
                    "Home Text Marking Language",
                ],
                "correctIndex": 0,
                "explanation": "HTML એટલે Hyper Text Markup Language.",
            },
            grade="Class 10", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "school_exam", "GBSE", "science", "Life Processes",
            {
                "prompt": "Which gas is released by green plants during photosynthesis?",
                "options": ["Carbon dioxide", "Nitrogen", "Oxygen", "Hydrogen"],
                "correctIndex": 2,
                "explanation": "Green plants release oxygen as a byproduct during photosynthesis.",
            },
            {
                "prompt": "प्रकाश संश्लेषण के दौरान हरे पौधे कौन सी गैस मुक्त करते हैं?",
                "options": ["कार्बन डाइऑक्साइड", "नाइट्रोजन", "ऑक्सीजन", "हाइड्रोजन"],
                "correctIndex": 2,
                "explanation": "प्रकाश संश्लेषण में हरे पौधे ऑक्सीजन गैस मुक्त करते हैं।",
            },
            {
                "prompt": "પ્રકાશસંશ્લેષણ દરમિયાન લીલી વનસ્પતિ કયો વાયુ મુક્ત કરે છે?",
                "options": ["કાર્બન ડાયોક્સાઇડ", "નાઇટ્રોજન", "ઓક્સિજન", "હાઇડ્રોજન"],
                "correctIndex": 2,
                "explanation": "પ્રકાશસંશ્લેષણ પ્રક્રિયામાં લીલી વનસ્પતિ ઓક્સિજન વાયુ મુક્ત કરે છે.",
            },
            grade="Class 10", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "school_exam", "GBSE", "social_science", "Heritage of India",
            {
                "prompt": "In which district of Gujarat is the ancient Harappan dockyard site 'Lothal' located?",
                "options": ["Kutch", "Ahmedabad", "Surat", "Rajkot"],
                "correctIndex": 1,
                "explanation": "Lothal is situated in Dholka taluka of Ahmedabad district, Gujarat.",
            },
            {
                "prompt": "प्राचीन हड़प्पा बंदरगाह स्थल 'लोथल' गुजरात के किस जिले में स्थित है?",
                "options": ["कच्छ", "अहमदाबाद", "सूरत", "राजकोट"],
                "correctIndex": 1,
                "explanation": "लोथल गुजरात के अहमदाबाद जिले की धोलका तहसील में स्थित है।",
            },
            {
                "prompt": "પ્રાચીન હડપ્પીય બંદર 'લોથલ' ગુજરાતના કયા જિલ્લામાં આવેલું છે?",
                "options": ["કચ્છ", "અમદાવાદ", "સુરત", "રાજકોટ"],
                "correctIndex": 1,
                "explanation": "લોથલ ગુજરાતના અમદાવાદ જિલ્લાના ધોળકા તાલુકામાં આવેલું છે.",
            },
            grade="Class 10", difficulty="medium", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "school_exam", "RBSE", "math", "Number Systems",
            {
                "prompt": "What is the LCM of 12 and 18?",
                "options": ["6", "24", "36", "72"],
                "correctIndex": 2,
                "explanation": "Prime factors: 12 = 2² × 3, 18 = 2 × 3². LCM = 2² × 3² = 36.",
            },
            {
                "prompt": "12 और 18 का लघुत्तम समापवर्त्य (LCM) क्या होगा?",
                "options": ["6", "24", "36", "72"],
                "correctIndex": 2,
                "explanation": "12 = 2² × 3 और 18 = 2 × 3², अतः LCM = 36।",
            },
            {
                "prompt": "12 અને 18 નો લઘુતમ સાધારણ અવયવી (LCM) કેટલો થાય?",
                "options": ["6", "24", "36", "72"],
                "correctIndex": 2,
                "explanation": "12 = 2² × 3 અને 18 = 2 × 3², તેથી LCM = 36.",
            },
            grade="Class 8", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "school_exam", "MPBSE", "english", "Grammar - Tenses",
            {
                "prompt": "Choose the correct verb form: 'She ____ to school every morning.'",
                "options": ["go", "goes", "going", "gone"],
                "correctIndex": 1,
                "explanation": "With third-person singular subject ('She') in simple present tense, use 'goes'.",
            },
            {
                "prompt": "सही क्रिया रूप चुनें: 'She ____ to school every morning.'",
                "options": ["go", "goes", "going", "gone"],
                "correctIndex": 1,
                "explanation": "एकवचन कर्ता 'She' के साथ सामान्य वर्तमान काल में 'goes' का प्रयोग होता है।",
            },
            {
                "prompt": "યોગ્ય ક્રિયાપદ પસંદ કરો: 'She ____ to school every morning.'",
                "options": ["go", "goes", "going", "gone"],
                "correctIndex": 1,
                "explanation": "સાદા વર્તમાનકાળમાં ત્રીજા પુરુષ એકવચન 'She' સાથે 'goes' વપરાય છે.",
            },
            grade="Class 6", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "true_false", "school_exam", "CBSE", "math", "Fractions & Decimals",
            {
                "prompt": "The sum of all interior angles of a triangle is 180 degrees.",
                "correctBool": True,
                "explanation": "By the angle sum property of a triangle, all three interior angles add up to 180°.",
            },
            {
                "prompt": "किसी त्रिभुज के सभी अंतः कोणों का योग 180 डिग्री होता है।",
                "correctBool": True,
                "explanation": "त्रिभुज के कोण योग गुणधर्म के अनुसार तीनों कोणों का योग 180° होता है।",
            },
            {
                "prompt": "ત્રિકોણના ત્રણેય અંતઃકોણોનો સરવાળો 180 અંશ થાય છે.",
                "correctBool": True,
                "explanation": "ત્રિકોણના ખૂણાઓના સરવાળાના ગુણધર્મ મુજબ સરવાળો 180° થાય છે.",
            },
            grade="Class 7", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "school_exam", "CBSE", "computer", "Computer Basics",
            {
                "prompt": "Which device is known as the 'Brain of the Computer'?",
                "options": ["Monitor", "Keyboard", "CPU", "Printer"],
                "correctIndex": 2,
                "explanation": "The CPU (Central Processing Unit) executes instructions and processes data.",
            },
            {
                "prompt": "किस उपकरण को 'कंप्यूटर का मस्तिष्क' कहा जाता है?",
                "options": ["मॉनिटर", "कीबोर्ड", "CPU", "प्रिंटर"],
                "correctIndex": 2,
                "explanation": "CPU (सेंट्रल प्रोसेसिंग यूनिट) कंप्यूटर का मस्तिष्क कहलाता है।",
            },
            {
                "prompt": "કયા ઉપકરણને 'કોમ્પ્યુટરનું મગજ' કહેવામાં આવે છે?",
                "options": ["મોનિટર", "કીબોર્ડ", "CPU", "પ્રિન્ટર"],
                "correctIndex": 2,
                "explanation": "CPU (સેન્ટ્રલ પ્રોસેસિંગ યુનિટ) ને કોમ્પ્યુટરનું મગજ કહેવાય છે.",
            },
            grade="Class 5", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "school_exam", "RBSE", "hindi", "हिंदी व्याकरण",
            {
                "prompt": "'विद्या + आलय' की संधि से कौन सा शब्द बनता है?",
                "options": ["विद्यालय", "विध्यालय", "विद्याल्य", "विदयालय"],
                "correctIndex": 0,
                "explanation": "आ + आ = आ (दीर्घ स्वर संधि), अतः 'विद्यालय' सही शब्द है।",
            },
            {
                "prompt": "'विद्या + आलय' की संधि से कौन सा शब्द बनता है?",
                "options": ["विद्यालय", "विध्यालय", "विद्याल्य", "विदयालय"],
                "correctIndex": 0,
                "explanation": "दीर्घ स्वर संधि (आ + आ = आ) से 'विद्यालय' बनता है।",
            },
            {
                "prompt": "'વિદ્યા + આલય' ની સંધિથી કયો શબ્દ બને છે?",
                "options": ["વિદ્યાલય", "વિધ્યાલય", "વિદ્યાલ્ય", "વિદયાલય"],
                "correctIndex": 0,
                "explanation": "દીર્ઘ સ્વર સંધિથી 'વિદ્યાલય' શબ્દ બને છે.",
            },
            grade="Class 9", difficulty="easy", verified_by=admin_id,
        ),

        # =====================================================================
        # SCHOOL EXAMS — CLASSES 11 & 12 (Science, Commerce, Humanities)
        # =====================================================================
        _q(
            admin_id, "objective", "school_exam", "CBSE", "physics", "Laws of Motion",
            {
                "prompt": "What is the SI unit of Force?",
                "options": ["Joule", "Watt", "Newton", "Pascal"],
                "correctIndex": 2,
                "explanation": "Force = mass × acceleration; its SI unit is kg·m/s², called Newton (N).",
            },
            {
                "prompt": "बल (Force) का SI मात्रक क्या है?",
                "options": ["जूल", "वाट", "न्यूटन", "पास्कल"],
                "correctIndex": 2,
                "explanation": "बल का SI मात्रक न्यूटन (N) है।",
            },
            {
                "prompt": "બળ (Force) નો SI એકમ કયો છે?",
                "options": ["જૂલ", "વોટ", "ન્યુટન", "પાસ્કલ"],
                "correctIndex": 2,
                "explanation": "બળનો SI એકમ ન્યુટન (N) છે.",
            },
            grade="Class 11", stream="Science", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "school_exam", "GBSE", "chemistry", "Chemical Bonding",
            {
                "prompt": "What is the hybridization of the carbon atom in Methane (CH₄)?",
                "options": ["sp", "sp²", "sp³", "dsp²"],
                "correctIndex": 2,
                "explanation": "Carbon in CH₄ forms 4 sigma bonds with tetrahedral geometry, hence sp³ hybridized.",
            },
            {
                "prompt": "मीथेन (CH₄) में कार्बन परमाणु का संकरण (Hybridization) क्या है?",
                "options": ["sp", "sp²", "sp³", "dsp²"],
                "correctIndex": 2,
                "explanation": "CH₄ में कार्बन 4 सिग्मा बंध बनाता है, अतः संकरण sp³ है।",
            },
            {
                "prompt": "મિથેન (CH₄) માં કાર્બન પરમાણુનું સંકરણ (Hybridization) શું છે?",
                "options": ["sp", "sp²", "sp³", "dsp²"],
                "correctIndex": 2,
                "explanation": "CH₄ માં કાર્બન 4 સિગ્મા બંધ બનાવે છે, તેથી સંકરણ sp³ છે.",
            },
            grade="Class 11", stream="Science", difficulty="medium", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "school_exam", "CBSE", "math", "Matrices & Determinants",
            {
                "prompt": "If A is a 2×2 identity matrix, what is the determinant |A|?",
                "options": ["0", "1", "2", "4"],
                "correctIndex": 1,
                "explanation": "The determinant of any identity matrix is always 1.",
            },
            {
                "prompt": "यदि A एक 2×2 तत्समक आव्यूह (Identity Matrix) है, तो सारणिक |A| का मान क्या होगा?",
                "options": ["0", "1", "2", "4"],
                "correctIndex": 1,
                "explanation": "किसी भी तत्समक आव्यूह का सारणिक सदैव 1 होता है।",
            },
            {
                "prompt": "જો A એ 2×2 એકમ શ્રેણિક (Identity Matrix) હોય, તો નિશ્ચાયક |A| ની કિંમત કેટલી થાય?",
                "options": ["0", "1", "2", "4"],
                "correctIndex": 1,
                "explanation": "કોઈપણ એકમ શ્રેણિકનો નિશ્ચાયક હંમેશા 1 હોય છે.",
            },
            grade="Class 12", stream="Science", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "school_exam", "CBSE", "biology", "Molecular Basis of Inheritance",
            {
                "prompt": "In DNA, Adenine (A) always pairs with which nitrogenous base?",
                "options": ["Cytosine (C)", "Guanine (G)", "Thymine (T)", "Uracil (U)"],
                "correctIndex": 2,
                "explanation": "By Chargaff's base-pairing rule in DNA, Adenine pairs with Thymine via 2 hydrogen bonds.",
            },
            {
                "prompt": "DNA में एडेनिन (A) सदैव किस नाइट्रोजनी क्षार के साथ युग्म बनाता है?",
                "options": ["साइटोसिन (C)", "ग्वानिन (G)", "थाइमिन (T)", "यूरेसिल (U)"],
                "correctIndex": 2,
                "explanation": "DNA में एडेनिन (A) थाइमिन (T) के साथ दो हाइड्रोजन बंधों से जुड़ता है।",
            },
            {
                "prompt": "DNA માં એડેનાઇન (A) હંમેશા કયા નાઇટ્રોજન બેઇઝ સાથે જોડાય છે?",
                "options": ["સાયટોસિન (C)", "ગ્વાનીન (G)", "થાઇમિન (T)", "યુરેસિલ (U)"],
                "correctIndex": 2,
                "explanation": "DNA માં એડેનાઇન (A) થાઇમિન (T) સાથે બે હાઇડ્રોજન બંધથી જોડાય છે.",
            },
            grade="Class 12", stream="Science", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "school_exam", "CBSE", "accountancy", "Accounting Principles",
            {
                "prompt": "Which fundamental accounting equation is always true?",
                "options": [
                    "Assets = Liabilities - Capital",
                    "Assets = Liabilities + Capital",
                    "Capital = Assets + Liabilities",
                    "Liabilities = Assets + Capital",
                ],
                "correctIndex": 1,
                "explanation": "Total Assets of a business always equal Liabilities plus Owner's Capital.",
            },
            {
                "prompt": "निम्नलिखित में से कौन सा मूल लेखांकन समीकरण सदैव सत्य है?",
                "options": [
                    "संपत्ति = दायित्व - पूंजी",
                    "संपत्ति = दायित्व + पूंजी",
                    "पूंजी = संपत्ति + दायित्व",
                    "दायित्व = संपत्ति + पूंजी",
                ],
                "correctIndex": 1,
                "explanation": "संपत्ति (Assets) = दायित्व (Liabilities) + पूंजी (Capital)।",
            },
            {
                "prompt": "નીચેનામાંથી કયું મૂળભૂત હિસાબી સમીકરણ હંમેશા સાચું છે?",
                "options": [
                    "મિલકતો = દેવાં - મૂડી",
                    "મિલકતો = દેવાં + મૂડી",
                    "મૂડી = મિલકતો + દેવાં",
                    "દેવાં = મિલકતો + મૂડી",
                ],
                "correctIndex": 1,
                "explanation": "મિલકતો (Assets) = દેવાં (Liabilities) + મૂડી (Capital).",
            },
            grade="Class 11", stream="Commerce", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "school_exam", "MPBSE", "economics", "Macroeconomics",
            {
                "prompt": "Which institution is the sole authority to issue currency notes (except ₹1 note) in India?",
                "options": ["State Bank of India", "Ministry of Finance", "Reserve Bank of India", "NITI Aayog"],
                "correctIndex": 2,
                "explanation": "RBI has the monopoly of note issue in India (except ₹1 notes and coins).",
            },
            {
                "prompt": "भारत में ₹1 के नोट को छोड़कर अन्य सभी करेंसी नोट जारी करने का एकमात्र अधिकार किसके पास है?",
                "options": ["भारतीय स्टेट बैंक", "वित्त मंत्रालय", "भारतीय रिज़र्व बैंक (RBI)", "नीति आयोग"],
                "correctIndex": 2,
                "explanation": "भारत में ₹1 के नोट और सिक्कों को छोड़कर सभी नोट RBI जारी करता है।",
            },
            {
                "prompt": "ભારતમાં ₹1 ની નોટ સિવાયની તમામ ચલણી નોટો બહાર પાડવાનો એકાધિકાર કોની પાસે છે?",
                "options": ["સ્ટેટ બેંક ઓફ ઈન્ડિયા", "નાણા મંત્રાલય", "ભારતીય રિઝર્વ બેંક (RBI)", "નીતિ આયોગ"],
                "correctIndex": 2,
                "explanation": "₹1 ની નોટ અને સિક્કા સિવાયની તમામ નોટો RBI દ્વારા બહાર પાડવામાં આવે છે.",
            },
            grade="Class 12", stream="Commerce", difficulty="easy", verified_by=admin_id,
        ),
        _q(
            admin_id, "objective", "school_exam", "RBSE", "history", "Indus Valley Civilization",
            {
                "prompt": "Kalibangan, a major Indus Valley site famous for ploughed fields, is located in which state?",
                "options": ["Gujarat", "Rajasthan", "Haryana", "Punjab"],
                "correctIndex": 1,
                "explanation": "Kalibangan is located in Hanumangarh district of Rajasthan.",
            },
            {
                "prompt": "जुते हुए खेत के साक्ष्य के लिए प्रसिद्ध सिंधु घाटी स्थल 'कालीबंगा' किस राज्य में स्थित है?",
                "options": ["गुजरात", "राजस्थान", "हरियाणा", "पंजाब"],
                "correctIndex": 1,
                "explanation": "कालीबंगा राजस्थान के हनुमानगढ़ जिले में स्थित है।",
            },
            {
                "prompt": "ખેડાયેલા ખેતરના પુરાવા માટે પ્રસિદ્ધ સિંધુ ખીણનું સ્થળ 'કાલીબંગા' કયા રાજ્યમાં આવેલું છે?",
                "options": ["ગુજરાત", "રાજસ્થાન", "હરિયાણા", "પંજાબ"],
                "correctIndex": 1,
                "explanation": "કાલીબંગા રાજસ્થાનના હનુમાનગઢ જિલ્લામાં આવેલું છે.",
            },
            grade="Class 12", stream="Humanities", difficulty="medium", verified_by=admin_id,
        ),

        # =====================================================================
        # PENDING STUDENT SUBMISSIONS (For Admin Verification Testing)
        # =====================================================================
        _q(
            s1_id, "objective", "competitive", "Bank Clerk", "reasoning", "Coding-Decoding",
            {
                "prompt": "If CAT = 24 and DOG = 26, then what is the value of BAT?",
                "options": ["21", "23", "25", "27"],
                "correctIndex": 1,
                "explanation": "Sum of alphabet positions: B(2) + A(1) + T(20) = 23.",
            },
            {
                "prompt": "यदि CAT = 24 और DOG = 26 है, तो BAT का मान क्या होगा?",
                "options": ["21", "23", "25", "27"],
                "correctIndex": 1,
                "explanation": "वर्णमाला के क्रम का योग: B(2) + A(1) + T(20) = 23।",
            },
            {
                "prompt": "જો CAT = 24 અને DOG = 26 હોય, તો BAT ની કિંમત કેટલી થશે?",
                "options": ["21", "23", "25", "27"],
                "correctIndex": 1,
                "explanation": "મૂળાક્ષરોના ક્રમનો સરવાળો: B(2) + A(1) + T(20) = 23.",
            },
            state_name="National", difficulty="easy", status="pending",
        ),
        _q(
            s2_id, "true_false", "school_exam", "GBSE", "science", "Metals and Non-Metals",
            {
                "prompt": "Mercury is a metal that remains liquid at room temperature.",
                "correctBool": True,
                "explanation": "Mercury (Hg) is the only metal that is liquid at standard room temperature.",
            },
            {
                "prompt": "पारा (Mercury) एक ऐसी धातु है जो कमरे के तापमान पर द्रव अवस्था में रहती है।",
                "correctBool": True,
                "explanation": "पारा (Hg) सामान्य तापमान पर द्रव अवस्था में पाई जाने वाली एकमात्र धातु है।",
            },
            {
                "prompt": "પારો (Mercury) એક એવી ધાતુ છે જે ઓરડાના તાપમાને પ્રવાહી અવસ્થામાં રહે છે.",
                "correctBool": True,
                "explanation": "પારો (Hg) સામાન્ય તાપમાને પ્રવાહી અવસ્થામાં રહેતી એકમાત્ર ધાતુ છે.",
            },
            grade="Class 10", difficulty="easy", status="pending",
        ),

        # =====================================================================
        # ADDITIONAL PENDING QUESTIONS FOR ADMIN CONFIRMATION (incl. Class 11 & 12 IP)
        # =====================================================================
        _q(
            s1_id, "objective", "school_exam", "CBSE", "ip", "Python Lists & Data Structures",
            {
                "prompt": "Which built-in Python list method adds a single element to the end of a list?",
                "options": ["append()", "insert()", "extend()", "pop()"],
                "correctIndex": 0,
                "explanation": "list.append(x) adds a single item x to the end of the list, whereas extend() adds elements from an iterable.",
            },
            {
                "prompt": "Python में सूची (List) के अंत में एक नया तत्व जोड़ने के लिए किस विधि (method) का उपयोग किया जाता है?",
                "options": ["append()", "insert()", "extend()", "pop()"],
                "correctIndex": 0,
                "explanation": "list.append(x) सूची के अंत में एक तत्व जोड़ता है, जबकि extend() किसी iterable के सभी तत्व जोड़ता है।",
            },
            {
                "prompt": "Python માં લિસ્ટ (List) ના અંતે એક નવું ઘટક ઉમેરવા માટે કઈ મેથડ (method) નો ઉપયોગ થાય છે?",
                "options": ["append()", "insert()", "extend()", "pop()"],
                "correctIndex": 0,
                "explanation": "list.append(x) લિસ્ટના અંતે એક ઘટક ઉમેરે છે.",
            },
            grade="Class 11", stream="All", difficulty="easy", status="pending",
        ),
        _q(
            s1_id, "objective", "school_exam", "CBSE", "ip", "Database Concepts (RDBMS)",
            {
                "prompt": "In a relational database table, which key uniquely identifies every row (tuple) and cannot contain NULL values?",
                "options": ["Foreign Key", "Primary Key", "Composite Attribute", "Alternate Attribute"],
                "correctIndex": 1,
                "explanation": "A Primary Key uniquely identifies each record in a table and enforces both uniqueness and NOT NULL.",
            },
            {
                "prompt": "रिलेशनल डेटाबेस तालिका में कौन सी कुंजी (Key) प्रत्येक पंक्ति की विशिष्ट पहचान करती है और NULL मान नहीं रख सकती?",
                "options": ["Foreign Key", "Primary Key", "Composite Attribute", "Alternate Attribute"],
                "correctIndex": 1,
                "explanation": "Primary Key तालिका के प्रत्येक रिकॉर्ड की अद्वितीय पहचान करती है और इसमें NULL मान नहीं हो सकता।",
            },
            {
                "prompt": "રિલેશનલ ડેટાબેઝ ટેબલમાં કઈ કી (Key) દરેક પંક્તિની અનન્ય ઓળખ કરે છે અને NULL મૂલ્ય ધરાવી શકતી નથી?",
                "options": ["Foreign Key", "Primary Key", "Composite Attribute", "Alternate Attribute"],
                "correctIndex": 1,
                "explanation": "Primary Key ટેબલની દરેક રેકોર્ડને અનન્ય રીતે ઓળખે છે અને તેમાં NULL મૂલ્ય હોઈ શકતું નથી.",
            },
            grade="Class 11", stream="All", difficulty="easy", status="pending",
        ),
        _q(
            s2_id, "true_false", "school_exam", "GBSE", "ip", "SQL & MySQL Basics",
            {
                "prompt": "In SQL, the DISTINCT keyword is used with SELECT to remove duplicate rows from the query output.",
                "correctBool": True,
                "explanation": "True. SELECT DISTINCT column_name FROM table_name returns only unique values without duplicates.",
            },
            {
                "prompt": "SQL में SELECT के साथ DISTINCT कीवर्ड का उपयोग क्वेरी परिणाम से डुप्लिकेट पंक्तियों को हटाने के लिए किया जाता है।",
                "correctBool": True,
                "explanation": "सत्य। SELECT DISTINCT क्वेरी के आउटपुट से दोहराव वाली पंक्तियों को हटाकर केवल अद्वितीय मान दिखाता है।",
            },
            {
                "prompt": "SQL માં SELECT સાથે DISTINCT કીવર્ડનો ઉપયોગ ક્વેરી પરિણામમાંથી ડુપ્લિકેટ પંક્તિઓ દૂર કરવા માટે થાય છે.",
                "correctBool": True,
                "explanation": "ખરું. SELECT DISTINCT માત્ર અનન્ય મૂલ્યો પરત કરે છે અને ડુપ્લિકેટ દૂર કરે છે.",
            },
            grade="Class 11", stream="All", difficulty="easy", status="pending",
        ),
        _q(
            s1_id, "objective", "school_exam", "CBSE", "ip", "Data Handling with Pandas",
            {
                "prompt": "In Python Pandas, which data structure represents a 2-dimensional labeled table with rows and columns?",
                "options": ["Series", "DataFrame", "Tuple", "Set"],
                "correctIndex": 1,
                "explanation": "A Pandas Series is 1-dimensional, while a Pandas DataFrame is a 2-dimensional labeled tabular data structure.",
            },
            {
                "prompt": "Python Pandas में कौन सा डेटा स्ट्रक्चर पंक्तियों और स्तंभों वाली द्वि-आयामी (2D) लेबल की गई तालिका को दर्शाता है?",
                "options": ["Series", "DataFrame", "Tuple", "Set"],
                "correctIndex": 1,
                "explanation": "Pandas में Series 1-आयामी होती है, जबकि DataFrame पंक्तियों और स्तंभों वाला 2-आयामी डेटा स्ट्रक्चर है।",
            },
            {
                "prompt": "Python Pandas માં કયું ડેટા સ્ટ્રક્ચર હરોળ અને કૉલમ સાથેનું દ્વિ-પરિમાણીય (2D) ટેબલ દર્શાવે છે?",
                "options": ["Series", "DataFrame", "Tuple", "Set"],
                "correctIndex": 1,
                "explanation": "Pandas માં Series એક-પરિમાણીય (1D) છે, જ્યારે DataFrame દ્વિ-પરિમાણીય (2D) ટેબલ છે.",
            },
            grade="Class 12", stream="All", difficulty="easy", status="pending",
        ),
        _q(
            s2_id, "one_word", "school_exam", "CBSE", "ip", "Data Visualization (Matplotlib)",
            {
                "prompt": "Name the matplotlib.pyplot function used to plot a vertical bar chart in Python.",
                "answer": "bar",
                "acceptableAnswers": ["bar", "bar()", "plt.bar", "plt.bar()"],
                "hint": "3-letter word",
                "explanation": "matplotlib.pyplot.bar(x, height) draws a vertical bar chart, while barh() draws a horizontal bar chart.",
            },
            {
                "prompt": "Python में ऊर्ध्वाधर बार चार्ट बनाने के लिए उपयोग किए जाने वाले matplotlib.pyplot फ़ंक्शन का नाम लिखें।",
                "answer": "bar",
                "acceptableAnswers": ["bar", "bar()", "plt.bar", "plt.bar()"],
                "hint": "3 अक्षरों का अंग्रेजी शब्द",
                "explanation": "matplotlib.pyplot.bar() ऊर्ध्वाधर बार चार्ट बनाता है।",
            },
            {
                "prompt": "Python માં ઊભો બાર ચાર્ટ દોરવા માટે વપરાતા matplotlib.pyplot ફંક્શનનું નામ લખો.",
                "answer": "bar",
                "acceptableAnswers": ["bar", "bar()", "plt.bar", "plt.bar()"],
                "hint": "3 અક્ષરનો અંગ્રેજી શબ્દ",
                "explanation": "matplotlib.pyplot.bar() ઊભો બાર ચાર્ટ દોરવા માટે વપરાય છે.",
            },
            grade="Class 12", stream="All", difficulty="medium", status="pending",
        ),
        _q(
            s1_id, "fill_blank", "school_exam", "GBSE", "ip", "Societal Impacts & Cyber Safety",
            {
                "prompt": "The trail of data a person leaves behind while using the internet is called a ______.",
                "answer": "digital footprint",
                "acceptableAnswers": ["digital footprint", "Digital Footprint", "digital footprints"],
                "hint": "Starts with digital ...",
                "explanation": "Every website visit, post, or search creates an active or passive digital footprint online.",
            },
            {
                "prompt": "इंटरनेट का उपयोग करते समय किसी व्यक्ति द्वारा पीछे छोड़े गए डेटा के निशान को ______ कहा जाता है।",
                "answer": "digital footprint",
                "acceptableAnswers": ["digital footprint", "Digital Footprint", "डिजिटल फुटप्रिंट"],
                "hint": "Digital f...",
                "explanation": "ऑनलाइन गतिविधि से बनने वाले डेटा के निशान को डिजिटल फुटप्रिंट (Digital Footprint) कहते हैं।",
            },
            {
                "prompt": "ઇન્ટરનેટનો ઉપયોગ કરતી વખતે વ્યક્તિ દ્વારા પાછળ છોડવામાં આવતા ડેટાના નિશાનને ______ કહેવાય છે.",
                "answer": "digital footprint",
                "acceptableAnswers": ["digital footprint", "Digital Footprint", "ડિજિટલ ફૂટપ્રિન્ટ"],
                "hint": "Digital f...",
                "explanation": "ઓનલાઇન પ્રવૃત્તિઓ દ્વારા બનતા ડેટાના નિશાનને ડિજિટલ ફૂટપ્રિન્ટ કહે છે.",
            },
            grade="Class 12", stream="All", difficulty="easy", status="pending",
        ),
        _q(
            s1_id, "objective", "school_exam", "CBSE", "physics", "Laws of Motion",
            {
                "prompt": "Which law of motion is also known as the Law of Inertia?",
                "options": ["First Law", "Second Law", "Third Law", "Law of Gravitation"],
                "correctIndex": 0,
                "explanation": "Newton's First Law of Motion defines inertia.",
            },
            {
                "prompt": "गति का कौन-सा नियम जड़त्व (Inertia) के नियम के रूप में जाना जाता है?",
                "options": ["प्रथम नियम", "द्वितीय नियम", "तृतीय नियम", "गुरुत्वाकर्षण का नियम"],
                "correctIndex": 0,
                "explanation": "न्यूटन का प्रथम गति नियम जड़त्व को परिभाषित करता है।",
            },
            {
                "prompt": "ગતિનો કયો નિયમ જડત્વ (Inertia) ના નિયમ તરીકે ઓળખાય છે?",
                "options": ["પ્રથમ નિયમ", "દ્વિતીય નિયમ", "તૃતીય નિયમ", "ગુરુત્વાકર્ષણનો નિયમ"],
                "correctIndex": 0,
                "explanation": "ન્યુટનનો પ્રથમ ગતિ નિયમ જડત્વને વ્યાખ્યાયિત કરે છે.",
            },
            grade="Class 11", stream="Science", difficulty="easy", status="pending",
        ),
        _q(
            s2_id, "objective", "school_exam", "CBSE", "accountancy", "Accounting Ratios",
            {
                "prompt": "What is the standard ideal Current Ratio (Current Assets : Current Liabilities)?",
                "options": ["1:1", "2:1", "3:1", "1:2"],
                "correctIndex": 1,
                "explanation": "A Current Ratio of 2:1 is traditionally considered ideal, indicating current assets are twice current liabilities.",
            },
            {
                "prompt": "मानक आदर्श चालू अनुपात (Current Ratio) क्या माना जाता है?",
                "options": ["1:1", "2:1", "3:1", "1:2"],
                "correctIndex": 1,
                "explanation": "2:1 का चालू अनुपात आदर्श माना जाता है, जिसका अर्थ है कि चालू संपत्तियाँ चालू देनदारियों से दोगुनी हैं।",
            },
            {
                "prompt": "આદર્શ ચાલુ ગુણોત્તર (Current Ratio) સામાન્ય રીતે કેટલો ગણાય છે?",
                "options": ["1:1", "2:1", "3:1", "1:2"],
                "correctIndex": 1,
                "explanation": "2:1 નો ચાલુ ગુણોત્તર આદર્શ ગણાય છે, એટલે કે ચાલુ મિલકતો ચાલુ દેવા કરતા બમણી હોય છે.",
            },
            grade="Class 12", stream="Commerce", difficulty="easy", status="pending",
        ),
        _q(
            s1_id, "one_word", "school_exam", "CBSE", "political_science", "Indian Constitution",
            {
                "prompt": "Which Part of the Indian Constitution deals with Fundamental Rights?",
                "answer": "Part III",
                "acceptableAnswers": ["Part III", "Part 3", "III", "3"],
                "hint": "Articles 12 to 35",
                "explanation": "Part III (Articles 12 to 35) of the Indian Constitution guarantees Fundamental Rights.",
            },
            {
                "prompt": "भारतीय संविधान का कौन सा भाग मौलिक अधिकारों से संबंधित है?",
                "answer": "भाग 3",
                "acceptableAnswers": ["भाग 3", "भाग III", "Part III", "Part 3", "3"],
                "hint": "अनुच्छेद 12 से 35",
                "explanation": "भारतीय संविधान का भाग 3 (अनुच्छेद 12 से 35) मौलिक अधिकारों का वर्णन करता है।",
            },
            {
                "prompt": "ભારતીય બંધારણનો કયો ભાગ મૂળભૂત અધિકારો સાથે સંબંધિત છે?",
                "answer": "ભાગ 3",
                "acceptableAnswers": ["ભાગ 3", "ભાગ III", "Part III", "Part 3", "3"],
                "hint": "અનુચ્છેદ 12 થી 35",
                "explanation": "ભારતીય બંધારણનો ભાગ 3 (અનુચ્છેદ 12 થી 35) મૂળભૂત અધિકારોની ખાતરી આપે છે.",
            },
            grade="Class 12", stream="Humanities", difficulty="easy", status="pending",
        ),
        _q(
            s2_id, "objective", "competitive", "Patwari", "state_gk", "Geography of India & Gujarat",
            {
                "prompt": "Which Indian state has the longest mainland coastline?",
                "options": ["Maharashtra", "Tamil Nadu", "Gujarat", "Andhra Pradesh"],
                "correctIndex": 2,
                "explanation": "Gujarat has the longest coastline among Indian states (approx. 1,600 km).",
            },
            {
                "prompt": "भारत के किस राज्य की मुख्य भूमि की तटरेखा सबसे लंबी है?",
                "options": ["महाराष्ट्र", "तमिलनाडु", "गुजरात", "आंध्र प्रदेश"],
                "correctIndex": 2,
                "explanation": "गुजरात की तटरेखा भारत के सभी राज्यों में सबसे लंबी (लगभग 1,600 किमी) है।",
            },
            {
                "prompt": "ભારતના કયા રાજ્યનો દરિયાકિનારો સૌથી લાંબો છે?",
                "options": ["મહારાષ્ટ્ર", "તામિલનાડુ", "ગુજરાત", "આંધ્ર પ્રદેશ"],
                "correctIndex": 2,
                "explanation": "ગુજરાત ભારતમાં સૌથી લાંબો (આશરે 1,600 કિમી) દરિયાકિનારો ધરાવે છે.",
            },
            state_name="Gujarat", difficulty="easy", status="pending",
        ),
        _q(
            s1_id, "true_false", "competitive", "Bank PRO", "banking_awareness", "Monetary Policy",
            {
                "prompt": "Repo Rate is the interest rate at which the Reserve Bank of India (RBI) lends short-term funds to commercial banks.",
                "correctBool": True,
                "explanation": "True. Commercial banks borrow from RBI against government securities at the Repo Rate.",
            },
            {
                "prompt": "रेपो दर (Repo Rate) वह ब्याज दर है जिस पर भारतीय रिज़र्व बैंक (RBI) वाणिज्यिक बैंकों को अल्पकालिक ऋण देता है।",
                "correctBool": True,
                "explanation": "सत्य। वाणिज्यिक बैंक सरकारी प्रतिभूतियों के बदले RBI से रेपो दर पर अल्पकालिक उधार लेते हैं।",
            },
            {
                "prompt": "રેપો રેટ એ વ્યાજ દર છે જેના પર ભારતીય રિઝર્વ બેંક (RBI) વાણિજ્યિક બેંકોને ટૂંકા ગાળાની લોન આપે છે.",
                "correctBool": True,
                "explanation": "ખરું. વાણિજ્યિક બેંકો RBI પાસેથી રેપો રેટ પર ટૂંકા ગાળાનું ધિરાણ મેળવે છે.",
            },
            state_name="National", difficulty="easy", status="pending",
        ),
        _q(
            s2_id, "fill_blank", "competitive", "JEE", "chemistry", "Ionic Equilibrium",
            {
                "prompt": "At 25°C (298 K), the pH value of pure neutral water is ______.",
                "answer": "7",
                "acceptableAnswers": ["7", "7.0", "seven"],
                "hint": "Neutral point on the 0-14 scale",
                "explanation": "At 298 K, [H+] = 10^-7 M in pure water, so pH = -log(10^-7) = 7.",
            },
            {
                "prompt": "25°C (298 K) पर शुद्ध उदासीन जल का pH मान ______ होता है।",
                "answer": "7",
                "acceptableAnswers": ["7", "7.0", "सात"],
                "hint": "0-14 स्केल का मध्य बिंदु",
                "explanation": "298 K पर शुद्ध जल में [H+] = 10^-7 M होता है, इसलिए pH = 7 होता है।",
            },
            {
                "prompt": "25°C (298 K) તાપમાને શુદ્ધ તટસ્થ પાણીનું pH મૂલ્ય ______ હોય છે.",
                "answer": "7",
                "acceptableAnswers": ["7", "7.0", "સાત"],
                "hint": "0-14 સ્કેલનું મધ્યબિંદુ",
                "explanation": "298 K તાપમાને શુદ્ધ પાણીમાં [H+] = 10^-7 M હોવાથી pH = 7 થાય છે.",
            },
            state_name="National", difficulty="easy", status="pending",
        ),
        *stored,
    ]


def seed_test_data(cfg) -> None:
    """Populate isolated test database with test students, questions, and PYQ table."""
    import json
    from auth import hash_password, utc_now_str
    from db import get_connection

    conn = get_connection(cfg)
    try:
        now = utc_now_str()
        user_ids: dict[str, int] = {}
        admin_row = conn.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()
        user_ids["admin"] = int(admin_row["id"])
        for username, display_name, mobile_number, role, medium, password in get_seed_users():
            existing = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
            if existing:
                user_ids[username] = int(existing["id"])
                continue
            pw_hash, salt = hash_password(password)
            cur = conn.execute(
                """
                INSERT INTO users (username, display_name, mobile_number, role, is_active, preferred_medium, password_hash, salt, created_at)
                VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?)
                """,
                (username, display_name, mobile_number, role, medium, pw_hash, salt, now),
            )
            user_ids[username] = cur.lastrowid

        for q in get_seed_questions(user_ids["admin"], user_ids["student1"], user_ids["student2"], include_demo=True):
            verified_at = now if q["status"] == "verified" else None
            conn.execute(
                """
                INSERT INTO questions (
                    author_id, qtype, exam_category, exam_name, state_name, grade, stream, subject, topic,
                    difficulty, marks, available_mediums, image_data, content_en, content_hi, content_gu,
                    status, admin_note, verified_by, verified_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, '', ?, ?, ?, ?)
                """,
                (
                    q["author_id"],
                    q["qtype"],
                    q["exam_category"],
                    q["exam_name"],
                    q.get("state_name", "All"),
                    q.get("grade", "All"),
                    q.get("stream", "All"),
                    q["subject"],
                    q["topic"],
                    q["difficulty"],
                    q["available_mediums"],
                    q.get("image_data"),
                    json.dumps(q["content_en"], ensure_ascii=False) if q.get("content_en") else None,
                    json.dumps(q["content_hi"], ensure_ascii=False) if q.get("content_hi") else None,
                    json.dumps(q["content_gu"], ensure_ascii=False) if q.get("content_gu") else None,
                    q["status"],
                    q["verified_by"],
                    verified_at,
                    now,
                    now,
                ),
            )

        conn.commit()
    finally:
        conn.close()
