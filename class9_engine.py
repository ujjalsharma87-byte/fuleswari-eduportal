"""Class IX Preparation Guide & ASSEB Division-I (2026-27) Academic Readiness Engine.

Connects live Class IX school timetables with:
  1. Syllabus-to-Timetable Period Pacing & Chapter Mastery Blueprints
  2. Conflict-Free ASSEB Unit Test Auto-Scheduler (Weekday P5-P6 / Saturday P3-P4)
  3. Server-Backed ASSEB 20/30/50 Weightage + 50% OMR/MCQ & 50% Descriptive Diagnostic Ledger
  4. Synced Student Home-Study & Revision Routine Generator
  5. Multi-Sheet Official .xlsx Export
"""
import datetime
import json
import sqlite3

from xlsx_writer import Workbook

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]

IX_SCHEMA = """
CREATE TABLE IF NOT EXISTS ix_chapters (
    id INTEGER PRIMARY KEY,
    section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
    subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
    unit_no INTEGER NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'Theory',
    weightage_marks INTEGER NOT NULL DEFAULT 8,
    mcq_focus_marks INTEGER NOT NULL DEFAULT 4,
    desc_focus_marks INTEGER NOT NULL DEFAULT 4,
    est_periods INTEGER NOT NULL DEFAULT 6,
    completed_periods INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','IN_PROGRESS','COMPLETED','REVISION_DONE')),
    key_concepts TEXT NOT NULL DEFAULT '',
    exam_tip TEXT NOT NULL DEFAULT '',
    updated_by TEXT DEFAULT 'system',
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(section_id, subject_id, unit_no)
);

CREATE TABLE IF NOT EXISTS ix_unit_tests (
    id INTEGER PRIMARY KEY,
    section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
    exam_cycle TEXT NOT NULL DEFAULT 'UT-2',
    exam_date TEXT NOT NULL,
    day_index INTEGER NOT NULL CHECK (day_index BETWEEN 0 AND 5),
    period_slot TEXT NOT NULL,
    subject_group_label TEXT NOT NULL,
    subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
    max_marks INTEGER NOT NULL DEFAULT 50,
    mcq_marks INTEGER NOT NULL DEFAULT 25,
    desc_marks INTEGER NOT NULL DEFAULT 25,
    invigilator_id INTEGER REFERENCES teachers(id) ON DELETE SET NULL,
    syllabus_scope TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS ix_students (
    id INTEGER PRIMARY KEY,
    section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
    roll_no INTEGER NOT NULL,
    student_name TEXT NOT NULL,
    elective_name TEXT NOT NULL DEFAULT 'Optional Subject',
    status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','ABSENT','WITHHELD')),
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(section_id, roll_no)
);

CREATE TABLE IF NOT EXISTS ix_student_marks (
    id INTEGER PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES ix_students(id) ON DELETE CASCADE,
    subject_key TEXT NOT NULL CHECK (subject_key IN ('eng','math','sci','ssci','asm','elec')),
    ut1 REAL NOT NULL DEFAULT 0,
    ut2 REAL NOT NULL DEFAULT 0,
    hy_mcq REAL NOT NULL DEFAULT 0,
    hy_desc REAL NOT NULL DEFAULT 0,
    hy_ia REAL NOT NULL DEFAULT 0,
    an_mcq REAL NOT NULL DEFAULT 0,
    an_desc REAL NOT NULL DEFAULT 0,
    an_ia REAL NOT NULL DEFAULT 0,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(student_id, subject_key)
);

CREATE TABLE IF NOT EXISTS ix_committee_checklist (
    item_no INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    checked INTEGER NOT NULL DEFAULT 0,
    verified_by TEXT DEFAULT '',
    verified_at TEXT DEFAULT ''
);
"""

# Official ASSEB Division-I Class IX Evaluation Subject Definitions (90+10 Core/Elective, 100 MIL)
ASSEB_EVAL_SUBJECTS = [
    {"key": "asm", "name": "Assamese (MIL / L1)", "ut_max": 50, "theory_max": 100, "mcq_max": 50, "desc_max": 50, "ia_max": 0, "theory_pass": 30, "ia_pass": 0},
    {"key": "eng", "name": "English (L2)", "ut_max": 50, "theory_max": 90, "mcq_max": 45, "desc_max": 45, "ia_max": 10, "theory_pass": 27, "ia_pass": 3},
    {"key": "math", "name": "General Mathematics", "ut_max": 50, "theory_max": 90, "mcq_max": 45, "desc_max": 45, "ia_max": 10, "theory_pass": 27, "ia_pass": 3},
    {"key": "sci", "name": "General Science", "ut_max": 50, "theory_max": 90, "mcq_max": 45, "desc_max": 45, "ia_max": 10, "theory_pass": 27, "ia_pass": 3},
    {"key": "ssci", "name": "Social Science", "ut_max": 50, "theory_max": 90, "mcq_max": 45, "desc_max": 45, "ia_max": 10, "theory_pass": 27, "ia_pass": 3},
    {"key": "elec", "name": "Elective / Optional", "ut_max": 50, "theory_max": 90, "mcq_max": 45, "desc_max": 45, "ia_max": 10, "theory_pass": 27, "ia_pass": 3},
]

CHECKLIST_ITEMS = [
    "Student names and roll numbers verified against institutional register.",
    "Class IX sections and student elective choices verified.",
    "Zero duplicate roll numbers confirmed across sections.",
    "Subject maximum marks verified (90+10 Core/Elective; 100 MIL).",
    "OMR / Multiple Choice Question (50%) marks audited.",
    "Descriptive / Constructed Response (50%) marks audited.",
    "Internal Assessment / Practical / Project (10 marks) records verified.",
    "Unit Test I (50 marks) scores verified.",
    "Unit Test II (50 marks) scores verified.",
    "Half-Yearly Examination marks verified.",
    "Annual Examination marks verified.",
    "20% Unit Test + 30% Half-Yearly + 50% Annual weightage verified.",
    "Separate Theory (27/90) and IA (3/10) pass thresholds enforced.",
    "Overall 30% subject and aggregate promotion criteria checked.",
    "Absent / Withheld student cases documented properly.",
    "Syllabus-to-Timetable period completion audited by Academic In-Charge.",
    "Subject-wise MCQ vs. Descriptive gap remediation reviewed.",
    "Results cross-checked by Class IX Examination Committee.",
    "SERC Progress Cards reviewed and approved by Principal.",
    "Backup snapshot taken before final portal lock.",
]

# Authentic ASSEB Division-I Class IX Chapter Blueprints keyed by normalized subject family
CHAPTER_BLUEPRINTS = {
    "ENGLISH": [
        (1, "Beehive Prose: The Fun They Had, The Sound of Music & The Little Girl", "Prose", 18, 9, 9, 14, "COMPLETED", "Character arcs, comprehension inference, vocabulary in context", "Practice 1-mark extract OMR items alongside 4-mark character comparison answers."),
        (2, "Beehive Prose: A Truly Beautiful Mind, My Childhood & Reach for the Top", "Prose", 16, 8, 8, 14, "COMPLETED", "Biographical chronology, values, textual evidence", "Focus on Kalam's Rameswaram anecdotes — high frequency in both MCQ and 3-mark questions."),
        (3, "Beehive Poetry: The Road Not Taken, Wind, Rain on the Roof & Lake Isle of Innisfree", "Poetry", 14, 7, 7, 10, "IN_PROGRESS", "Poetic devices, metaphor, rhyme scheme, central theme", "Memorize exact poet names and poetic devices (alliteration, personification, imagery) for OMR."),
        (4, "Moments Supplementary Reader (Selected Stories)", "Supplementary", 15, 7, 8, 12, "IN_PROGRESS", "The Lost Child, Adventures of Toto, In the Kingdom of Fools, Happy Prince", "Supplementary questions reward concise 60-word narrative summaries."),
        (5, "English Grammar: Determiners, Tense, Voice, Narration & Prepositions", "Grammar", 15, 10, 5, 14, "IN_PROGRESS", "Concord, past-perfect vs simple past, interrogative narration", "Solve 15 timed OMR grammar transformations weekly during afternoon Grammar slots."),
        (6, "Reading Unseen Passage, Translation, Amplification & Formal Writing", "Writing", 12, 4, 8, 10, "PENDING", "Unseen factual/discursive comprehension, report/story/letter format", "Keep formal letter & report layouts crisp — 2 marks are tied strictly to format accuracy."),
    ],
    "ASSAMESE": [
        (1, "গদ্য খণ্ড (Prose Unit I — চানেকি পাঠ)", "Prose", 22, 11, 11, 16, "COMPLETED", "লেখক পৰিচয়, মূলভাৱ, প্ৰসংগ সংগতি দৰ্শাই ব্যাখ্যা", "Memorize author literary titles and birthplaces for 1-mark OMR accuracy."),
        (2, "গদ্য খণ্ড (Prose Unit II — আধুনিক অসমীয়া গদ্য)", "Prose", 20, 10, 10, 14, "IN_PROGRESS", "শব্দাৰ্থ, চমু উত্তৰ, বিশ্লেষণাত্মক প্ৰশ্ন", "Structure 4-mark answers in 3 clear paragraphs: source, context, explanation."),
        (3, "পদ্য খণ্ড (Poetry — বৰগীত আৰু আধুনিক কবিতা)", "Poetry", 22, 11, 11, 14, "IN_PROGRESS", "বৰগীতৰ ভাষা, অলংকাৰ, কবিতাৰ সাৰাংশ", "Distinguish Brajavali vocabulary meanings carefully for MCQ distractors."),
        (4, "ব্যাকৰণ আৰু ৰচনা (Grammar, Idioms & Essay)", "Grammar", 20, 12, 8, 14, "IN_PROGRESS", "সন্ধি, সমাস, প্রত্যয়, জতুৱা ঠাঁচ, ভাব-সম্প্ৰসাৰণ", "Practice Sandhi & Samas classification tables weekly."),
        (5, "দ্রুত পাঠ (Rapid Reader / বৈচিত্ৰ্যময় অসম)", "Supplementary", 16, 6, 10, 10, "PENDING", "জনগোষ্ঠীয় সংস্কৃতি, ঐতিহ্য আৰু ব্যক্তিত্ব", "Create 1-page community summary flashcards for quick pre-exam revision."),
    ],
    "ASSAMESE GRAMMAR": [
        (1, "বৰ্ণ বিভাজন, সন্ধি আৰু ণত্ব-ষত্ব বিধি", "Grammar", 10, 6, 4, 8, "COMPLETED", "স্বৰসন্ধি, ব্যঞ্জনসন্ধি, ণত্ব আৰু ষত্ব নিৰ্ণয়ৰ নিয়ম", "High-scoring OMR unit — test rule exceptions every week."),
        (2, "শব্দৰূপ, ধাতুৰূপ, সমাস আৰু প্ৰত্যয়", "Grammar", 10, 6, 4, 8, "IN_PROGRESS", "কৃৎ আৰু তদ্ধিত প্ৰত্যয়, সমাসৰ প্ৰকাৰভেদ", "Pair each Samas type with 3 textbook examples."),
        (3, "বাক্য ৰীতি, জতুৱা ঠাঁচ আৰু ফকৰা যোজনা", "Grammar", 10, 5, 5, 8, "PENDING", "বাক্য পৰিৱৰ্তন, জতুৱা ঠাঁচৰ অৰ্থ আৰু বাক্য ৰচনা", "Write crisp meaningful sentences showing exact idiom sense."),
    ],
    "MATH": [
        (1, "Number Systems & Polynomials", "Theory", 18, 10, 8, 16, "COMPLETED", "Irrational numbers, laws of radicals, Remainder & Factor Theorems, algebraic identities", "Factor Theorem & cubic identities carry guaranteed OMR + 4-mark step problems."),
        (2, "Coordinate Geometry & Linear Equations in Two Variables", "Theory", 12, 6, 6, 12, "COMPLETED", "Cartesian quadrants, plotting ax + by + c = 0, solution pairs", "Always label axes and scale on graph questions to secure full descriptive marks."),
        (3, "Lines & Angles, Triangles & Quadrilaterals", "Geometry", 22, 10, 12, 18, "IN_PROGRESS", "SAS/ASA/SSS/RHS congruence, Mid-Point Theorem, angle-sum proofs", "Write Given / To Prove / Construction / Proof explicitly in every 4-mark geometry theorem."),
        (4, "Circles & Heron's Formula", "Geometry", 16, 8, 8, 14, "IN_PROGRESS", "Chord properties, cyclic quadrilaterals, semi-perimeter area applications", "Subtended center-vs-arc angle ratios are top OMR favorites."),
        (5, "Surface Areas & Volumes (Cone, Sphere, Hemisphere)", "Mensuration", 12, 6, 6, 12, "PENDING", "Curved vs total surface area, unit conversions, composite solids", "Leave pi substitution to the final step to avoid rounding drift."),
        (6, "Statistics & Weekly Maths Lab Activities", "Practical / Activity", 10, 5, 5, 10, "PENDING", "Bar graphs, histograms with unequal widths, frequency polygons + IA record", "Verify adjusted rectangle length formula for unequal class intervals."),
    ],
    "GENERAL SCIENCE": [
        (1, "Matter in Our Surroundings & Is Matter Around Us Pure?", "Chemistry", 16, 8, 8, 13, "COMPLETED", "Latent heat, evaporation factors, true solutions vs colloids & suspensions", "Compare Tyndall effect & particle size across solutions/colloids/suspensions."),
        (2, "Atoms & Molecules and Structure of the Atom", "Chemistry", 16, 9, 7, 14, "COMPLETED", "Mole concept, chemical formulae, Rutherford/Bohr models, valency, isotopes", "Practice criss-cross valency formula writing and atomic nucleon counts for OMR."),
        (3, "Fundamental Unit of Life (Cell) & Tissues", "Biology", 18, 9, 9, 14, "IN_PROGRESS", "Prokaryotic vs eukaryotic organelles, osmosis, meristematic & animal tissues", "Neat labeled diagrams of plant cell, neuron & stomata secure instant descriptive marks."),
        (4, "Motion, Force & Laws of Motion", "Physics", 16, 8, 8, 14, "IN_PROGRESS", "v-t graphs, equations of motion, inertia, momentum conservation, F = ma", "Check SI unit conversions (km/h to m/s) before substituting into kinematic equations."),
        (5, "Gravitation, Work & Energy, Sound & Improvement in Food Resources", "Physics / Bio", 16, 8, 8, 15, "PENDING", "Universal law of gravitation, Archimedes principle, kinetic/potential energy, sound waves", "Practice numericals on KE = 1/2 mv^2 and echo distance d = vt/2."),
        (6, "Science Laboratory Practicals & Internal Assessment Portfolio", "Practical / Activity", 10, 3, 7, 10, "IN_PROGRESS", "Onion peel/cheek cell mount, mixture separation, melting/boiling point, sound reflection", "Maintain signed lab notebook weekly during Tuesday/Friday practical slots."),
    ],
    "SOCIAL SCIENCE": [
        (1, "History: French Revolution, Growth of Indian Nationalism & Assam History (Moamoria to 1826)", "History", 25, 12, 13, 18, "COMPLETED", "1789 causes, 1857 awakening, Moamoria Rebellion, Burmese invasions & Treaty of Yandaboo", "Create a chronological timeline sheet (1769–1826) for Assam History OMR dates."),
        (2, "Geography: Change of Earth's Surface, Atmosphere, Geography of India & Assam", "Geography", 25, 12, 13, 18, "IN_PROGRESS", "Exogenic agents, pressure belts/winds, Indian physiography, Assam rivers/climate/resources", "Dedicate 1 period every fortnight to outline map location drills (India & Assam)."),
        (3, "Political Science: Political Parties in India & Types of Government", "Pol. Science", 20, 11, 9, 12, "IN_PROGRESS", "National vs regional parties, coalition politics, unitary vs federal & parliamentary systems", "Use comparative two-column tables when contrasting Parliamentary and Presidential systems."),
        (4, "Economics: Basic Concepts, Economic Problems, Poverty & Unemployment", "Economics", 20, 10, 10, 12, "PENDING", "Scarcity, national/per-capita income, poverty alleviation & Assam economic challenges", "Learn exact definitions of GDP, NNP, disguised unemployment, and food security."),
    ],
    "ENVIRONMENTAL SCIENCE": [
        (1, "Ecosystems, Biodiversity of Assam & Sustainable Resource Conservation", "Map / Project", 25, 12, 13, 8, "IN_PROGRESS", "Kaziranga/Manas biodiversity hotspots, wetland conservation, waste segregation", "Link local school/community eco-observations into the annual EVS project file."),
        (2, "Pollution Control, Climate Resilience & Field Project Report", "Practical / Activity", 25, 13, 12, 6, "PENDING", "Flood preparedness, plastic-free campus audit, viva presentation", "Complete field survey observations before mid-December."),
    ],
    "ADVANCE MATHEMATICS": [
        (1, "System of Numeration, Sets & Surds", "Theory", 24, 12, 12, 15, "COMPLETED", "Binary/base conversions, Venn algebra, rationalization of surds", "Verify De Morgan's identities with both Venn diagrams and element proofs."),
        (2, "Logarithms, Special Products & Inequalities", "Theory", 24, 12, 12, 15, "IN_PROGRESS", "Change-of-base theorem, symmetric cyclic factorizations, AM >= GM", "Drill logarithm domain conditions (base > 0, base != 1) for tricky OMR items."),
        (3, "Sequences & Plane Geometry Extensions", "Geometry", 22, 11, 11, 14, "IN_PROGRESS", "Arithmetic & Geometric progressions, Apollonius theorem, concurrency", "Write clean auxiliary construction lines for Apollonius & concurrency proofs."),
        (4, "Plane Trigonometry & Analytical Applications", "Theory", 20, 10, 10, 12, "PENDING", "Trigonometric ratios, fundamental identities, allied angles", "Master identity reductions before Annual Exam mock papers."),
    ],
    "GEOGRAPHY": [
        (1, "Physical Geomorphology & Weathering Processes", "Theory", 24, 12, 12, 14, "COMPLETED", "Folding, faulting, weathering, fluvial & glacial landforms", "Include cross-section sketches for fold/fault & river valley landforms."),
        (2, "Climatology, Hydrosphere & Biosphere", "Theory", 24, 12, 12, 14, "IN_PROGRESS", "Insolation, monsoon mechanism, ocean currents, major biomes", "Compare warm vs cold ocean currents on world sketch maps."),
        (3, "Regional Geography of Monsoon Asia & Assam", "Theory", 22, 11, 11, 14, "IN_PROGRESS", "Brahmaputra & Barak basin agriculture, tea/agro-industries, transport", "Prepare district-wise mineral & wildlife distribution table of Assam."),
        (4, "Practical Geography: Scale, Contours & Map Reading", "Practical / Activity", 20, 10, 10, 12, "PENDING", "R.F. linear scale construction, conventional symbols, lab record", "Check R.F. metric unit conversions twice before drawing linear scale divisions."),
    ],
    "HISTORY": [
        (1, "Ancient Civilizations & Early Medieval Transitions", "Theory", 25, 13, 12, 14, "COMPLETED", "River valley civilizations, classical statecraft, trade routes", "Focus on comparative governance & archaeological sources."),
        (2, "Modern World Awakenings: Renaissance to Democratic Revolutions", "Theory", 25, 12, 13, 14, "IN_PROGRESS", "Renaissance humanism, Industrial Revolution, constitutionalism", "Connect cause-and-consequence chains clearly in 5-mark essays."),
        (3, "Medieval & Early Modern Assam: Ahom Administration & Paik System", "Theory", 25, 12, 13, 14, "IN_PROGRESS", "Sukapha's state formation, Momai Tamuli Barbaruah, Battle of Saraighat", "High-priority ASSEB topic — revise Paik Khel & officer titles thoroughly."),
        (4, "Historical Map Work & Source-Based Project", "Map / Project", 15, 8, 7, 10, "PENDING", "Historic capitals of Assam, trade centers & source commentary", "Complete historical site portfolio with clean map index."),
    ],
    "HINDI": [
        (1, "गद्य खंड (Prose Selections)", "Prose", 25, 12, 13, 15, "COMPLETED", "पाठ का मूलभाव, लेखक परिचय, सप्रसंग व्याख्या", "Revise author names and central moral of each story for 1-mark OMR."),
        (2, "काव्य खंड (Bhakti & Modern Hindi Poetry)", "Poetry", 25, 13, 12, 14, "IN_PROGRESS", "दोहे, भावार्थ, काव्य-सौंदर्य", "Practice concise 3-point भावार्थ answers."),
        (3, "व्याकरण (Varn, Sandhi, Upsarg-Pratyay, Ling, Vachan, Karak)", "Grammar", 25, 15, 10, 14, "IN_PROGRESS", "संधि-विच्छेद, उपसर्ग-प्रत्यय, मुहावरे, वाक्य-शुद्धि", "Daily 5-minute spelling & Karak sign drill boosts OMR accuracy."),
        (4, "रचना विभाग (Patra Lekhan, Nibandh & Anuvad)", "Writing", 15, 5, 10, 10, "PENDING", "औपचारिक/अनौपचारिक पत्र, अनुच्छेद लेखन, अनुवाद", "Practice Assamese/English to Hindi sentence translation weekly."),
    ],
    "BEAUTY AND WELLNESS": [
        (1, "Introduction to Beauty & Wellness Sector & Salon Hygiene (NSQF)", "Vocational", 20, 10, 10, 12, "COMPLETED", "Sterilization vs sanitization, PPE, ergonomics, client consultation", "Know exact autoclave vs chemical sanitization steps for OMR & viva."),
        (2, "Skin Structure, Basic Facial Care & Manicure/Pedicure", "Vocational", 25, 13, 12, 14, "IN_PROGRESS", "Epidermis/dermis layers, skin types, nail anatomy, contraindications", "Label nail & skin layer diagrams neatly for descriptive questions."),
        (3, "Hair Care Fundamentals, Mehendi & Basic Make-up", "Vocational", 20, 10, 10, 12, "IN_PROGRESS", "Hair growth cycle (anagen/catagen/telogen), scalp care, color wheel", "Memorize contraindications where salon treatment must be deferred."),
        (4, "Employability Skills & Practical Portfolio / Viva", "Practical / Activity", 25, 12, 13, 12, "PENDING", "Communication, IT literacy, green salon practices, practical demonstration", "Complete client record cards in the practical file before mid-December."),
    ],
    "TOURISM AND HOSPITALITY": [
        (1, "Introduction to Tourism & Hospitality Industry (NSQF)", "Vocational", 20, 10, 10, 12, "COMPLETED", "Components of tourism (5 A's: Attraction, Accessibility, Accommodation, Amenities, Activities)", "5 A's of Tourism & domestic vs inbound definitions are guaranteed OMR questions."),
        (2, "Classification of Hotels, Front Office & Housekeeping Basics", "Vocational", 25, 13, 12, 14, "IN_PROGRESS", "Star categorization, guest cycle, room status codes, etiquette", "Memorize standard hotel room status abbreviations (OOO, VD, VC, OCC)."),
        (3, "Food & Beverage Service & Eco/Cultural Tourism in Assam", "Vocational", 20, 10, 10, 12, "IN_PROGRESS", "Cover layout, hygiene (FSSAI), Kaziranga/Majuli/Sivasagar heritage circuits", "Prepare a 5-day Assam Heritage Itinerary case study for descriptive questions."),
        (4, "Employability Skills, Grooming & Field Visit Portfolio", "Practical / Activity", 25, 12, 13, 12, "PENDING", "Customer greeting role-play, digital booking literacy, practical file", "Finalize heritage site project portfolio before 20.12.2026."),
    ],
}

STARTER_STUDENTS_A = [
    (1, "Ananya Baruah", "ADVANCE MATHEMATICS", {"asm": (41, 43, 39, 37, 0, 41, 39, 0), "eng": (42, 44, 37, 36, 9, 39, 37, 9), "math": (45, 46, 40, 38, 10, 42, 40, 10), "sci": (41, 43, 37, 35, 9, 39, 36, 9), "ssci": (39, 41, 35, 34, 9, 37, 35, 9), "elec": (44, 46, 40, 39, 10, 42, 40, 10)}),
    (2, "Bhagyashree Gogoi", "GEOGRAPHY", {"asm": (37, 38, 35, 33, 0, 37, 35, 0), "eng": (35, 37, 31, 29, 8, 33, 31, 9), "math": (33, 35, 30, 27, 8, 32, 29, 9), "sci": (36, 38, 32, 30, 8, 34, 32, 9), "ssci": (38, 40, 34, 33, 9, 36, 35, 9), "elec": (40, 42, 36, 35, 9, 38, 36, 9)}),
    (3, "Chayanika Bora", "BEAUTY AND WELLNESS", {"asm": (34, 35, 31, 29, 0, 33, 30, 0), "eng": (30, 32, 27, 23, 8, 29, 24, 8), "math": (24, 26, 22, 16, 7, 24, 17, 8), "sci": (29, 31, 26, 21, 8, 28, 22, 8), "ssci": (32, 34, 29, 26, 8, 31, 27, 8), "elec": (42, 44, 38, 37, 9, 40, 38, 10)}),
    (4, "Dipশিখা Hazarika", "TOURISM AND HOSPITALITY", {"asm": (39, 40, 36, 35, 0, 38, 36, 0), "eng": (38, 39, 34, 32, 9, 35, 33, 9), "math": (36, 38, 33, 31, 9, 35, 32, 9), "sci": (35, 37, 32, 30, 9, 34, 31, 9), "ssci": (37, 39, 34, 32, 9, 36, 34, 9), "elec": (43, 45, 39, 38, 10, 41, 39, 10)}),
    (5, "Gitashree Saikia", "HISTORY", {"asm": (29, 31, 27, 25, 0, 29, 26, 0), "eng": (26, 28, 22, 18, 7, 24, 19, 7), "math": (20, 22, 17, 11, 6, 18, 12, 7), "sci": (25, 27, 21, 17, 7, 23, 18, 7), "ssci": (30, 32, 27, 25, 8, 29, 26, 8), "elec": (34, 36, 30, 29, 8, 32, 30, 9)}),
]

STARTER_STUDENTS_B = [
    (1, "Himashree Dutta", "GEOGRAPHY", {"asm": (40, 42, 38, 36, 0, 40, 38, 0), "eng": (39, 41, 35, 34, 9, 37, 35, 9), "math": (42, 44, 38, 36, 9, 40, 38, 10), "sci": (40, 41, 36, 34, 9, 38, 35, 9), "ssci": (38, 40, 35, 33, 9, 37, 34, 9), "elec": (41, 43, 37, 36, 9, 39, 37, 9)}),
    (2, "Jharna Kalita", "HINDI", {"asm": (35, 36, 32, 30, 0, 34, 32, 0), "eng": (33, 35, 29, 27, 8, 31, 28, 8), "math": (30, 32, 27, 23, 8, 29, 24, 8), "sci": (32, 34, 29, 26, 8, 31, 27, 8), "ssci": (34, 36, 30, 28, 8, 32, 30, 8), "elec": (38, 40, 34, 33, 9, 36, 35, 9)}),
    (3, "Karishma Sarmah", "BEAUTY AND WELLNESS", {"asm": (38, 39, 35, 34, 0, 37, 35, 0), "eng": (36, 38, 33, 30, 9, 34, 31, 9), "math": (34, 36, 31, 28, 8, 33, 29, 9), "sci": (35, 37, 32, 29, 9, 34, 30, 9), "ssci": (36, 38, 33, 31, 9, 35, 32, 9), "elec": (44, 45, 40, 38, 10, 41, 39, 10)}),
    (4, "Monideepa Chetia", "TOURISM AND HOSPITALITY", {"asm": (31, 33, 28, 26, 0, 30, 27, 0), "eng": (28, 30, 24, 20, 7, 26, 21, 8), "math": (22, 24, 19, 13, 7, 21, 14, 7), "sci": (27, 29, 24, 19, 7, 25, 20, 8), "ssci": (31, 33, 28, 25, 8, 30, 26, 8), "elec": (39, 41, 35, 34, 9, 37, 35, 9)}),
]


def _one(conn: sqlite3.Connection, sql: str, args=()):
    r = conn.execute(sql, args).fetchone()
    return dict(r) if r else None


def _rows(conn: sqlite3.Connection, sql: str, args=()) -> list:
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def _is_class_ix_name(name: str) -> bool:
    u = (name or "").strip().upper()
    return u in ("CLASS IX", "IX", "CLASS 9", "9", "STD IX", "GRADE 9") or u.endswith(" IX")


def _blueprint_for_subject(sub_name: str, sub_type: str) -> list:
    u = (sub_name or "").strip().upper()
    if u in CHAPTER_BLUEPRINTS:
        return CHAPTER_BLUEPRINTS[u]
    if "ASSAMESE" in u and "GRAMMAR" in u:
        return CHAPTER_BLUEPRINTS["ASSAMESE GRAMMAR"]
    if "ASSAMESE" in u:
        return CHAPTER_BLUEPRINTS["ASSAMESE"]
    if "ENGLISH" in u and "GRAMMAR" not in u:
        return CHAPTER_BLUEPRINTS["ENGLISH"]
    if "ADVANCE" in u and "MATH" in u:
        return CHAPTER_BLUEPRINTS["ADVANCE MATHEMATICS"]
    if "MATH" in u:
        return CHAPTER_BLUEPRINTS["MATH"]
    if "SCIENCE" in u and "SOCIAL" not in u and "ENVIRONMENTAL" not in u:
        return CHAPTER_BLUEPRINTS["GENERAL SCIENCE"]
    if "SOCIAL" in u:
        return CHAPTER_BLUEPRINTS["SOCIAL SCIENCE"]
    if "ENVIRONMENTAL" in u or u == "EVS":
        return CHAPTER_BLUEPRINTS["ENVIRONMENTAL SCIENCE"]
    if "GEOGRAPHY" in u:
        return CHAPTER_BLUEPRINTS["GEOGRAPHY"]
    if "HISTORY" in u:
        return CHAPTER_BLUEPRINTS["HISTORY"]
    if "HINDI" in u:
        return CHAPTER_BLUEPRINTS["HINDI"]
    if "BEAUTY" in u:
        return CHAPTER_BLUEPRINTS["BEAUTY AND WELLNESS"]
    if "TOURISM" in u:
        return CHAPTER_BLUEPRINTS["TOURISM AND HOSPITALITY"]
    # Generic structured fallback for any custom subject
    is_opt = (sub_type or "").lower() in ("optional", "elective")
    return [
        (1, f"{sub_name.title()} — Foundation & Core Concepts", "Theory", 25, 13, 12, 12, "COMPLETED", "Definitions, foundational principles, terminology", "Build concise 1-mark OMR concept flashcards."),
        (2, f"{sub_name.title()} — Analytical Applications", "Theory", 25, 12, 13, 12, "IN_PROGRESS", "Structured problem solving, textual analysis", "Practice balanced 3-mark and 4-mark descriptive answers."),
        (3, f"{sub_name.title()} — Advanced Topics & Case Studies", "Theory", 25, 13, 12, 10 if is_opt else 12, "IN_PROGRESS", "Applied reasoning, comparative diagrams", "Review past ASSEB sample blueprints."),
        (4, f"{sub_name.title()} — Revision, Practical / IA Portfolio", "Practical / Activity", 15, 7, 8, 8, "PENDING", "Internal assessment record, mock OMR test", "Complete IA submission before 20.12.2026."),
    ]


def ensure_ix_schema(conn: sqlite3.Connection) -> None:
    """Create Class IX Preparation Guide tables and non-destructively seed blueprints & checklist."""
    conn.executescript(IX_SCHEMA)

    # Seed 20-point ASSEB Examination Committee Checklist if empty
    if conn.execute("SELECT COUNT(*) FROM ix_committee_checklist").fetchone()[0] == 0:
        for idx, title in enumerate(CHECKLIST_ITEMS, start=1):
            conn.execute(
                "INSERT OR IGNORE INTO ix_committee_checklist (item_no, title, checked) VALUES (?, ?, ?)",
                (idx, title, 1 if idx <= 6 else 0),
            )

    ix_sections = get_ix_sections(conn)
    for sec in ix_sections:
        sid = sec["id"]
        # Seed chapter blueprints for every assigned subject in this Class IX section
        assigns = _rows(
            conn,
            """
            SELECT DISTINCT a.subject_id, sub.name AS subject_name, sub.subject_type
              FROM assignments a
              JOIN subjects sub ON sub.id = a.subject_id
             WHERE a.section_id = ?
            """,
            (sid,),
        )
        for a in assigns:
            existing_cnt = conn.execute(
                "SELECT COUNT(*) FROM ix_chapters WHERE section_id=? AND subject_id=?",
                (sid, a["subject_id"]),
            ).fetchone()[0]
            if existing_cnt == 0:
                bp = _blueprint_for_subject(a["subject_name"], a["subject_type"])
                for unit_no, title, cat, wt, mcq_m, desc_m, est_p, st, concepts, tip in bp:
                    comp_p = est_p if st in ("COMPLETED", "REVISION_DONE") else (max(1, est_p // 2) if st == "IN_PROGRESS" else 0)
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO ix_chapters
                          (section_id, subject_id, unit_no, title, category, weightage_marks,
                           mcq_focus_marks, desc_focus_marks, est_periods, completed_periods,
                           status, key_concepts, exam_tip)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (sid, a["subject_id"], unit_no, title, cat, wt, mcq_m, desc_m, est_p, comp_p, st, concepts, tip),
                    )

        # Seed starter Class IX students & ASSEB marks only if section has 0 students
        st_cnt = conn.execute("SELECT COUNT(*) FROM ix_students WHERE section_id=?", (sid,)).fetchone()[0]
        if st_cnt == 0:
            roster = STARTER_STUDENTS_A if (sec["name"] or "").upper() == "A" else STARTER_STUDENTS_B
            for roll_no, sname, elec_name, marks_map in roster:
                cur = conn.execute(
                    "INSERT INTO ix_students (section_id, roll_no, student_name, elective_name, status) VALUES (?, ?, ?, ?, 'ACTIVE')",
                    (sid, roll_no, sname.replace("Dipশিখা", "Dipsikha"), elec_name),
                )
                student_id = cur.lastrowid
                for skey, vals in marks_map.items():
                    ut1, ut2, hy_m, hy_d, hy_ia, an_m, an_d, an_ia = vals
                    conn.execute(
                        """
                        INSERT INTO ix_student_marks
                          (student_id, subject_key, ut1, ut2, hy_mcq, hy_desc, hy_ia, an_mcq, an_desc, an_ia)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (student_id, skey, ut1, ut2, hy_m, hy_d, hy_ia, an_m, an_d, an_ia),
                    )

        # Auto-seed an initial UT-2 schedule if none exists yet for this section
        ut_cnt = conn.execute("SELECT COUNT(*) FROM ix_unit_tests WHERE section_id=?", (sid,)).fetchone()[0]
        if ut_cnt == 0:
            generate_unit_test_schedule(conn, sid, exam_cycle="UT-2", start_date_str="2026-12-07")

    conn.commit()


def get_ix_sections(conn: sqlite3.Connection) -> list:
    """Return all Class IX sections (or fallback cleanly if school only has XI-XII demo data)."""
    all_secs = _rows(
        conn,
        """
        SELECT s.id, s.name, s.stream, s.room, c.id AS class_id, c.name AS class_name,
               t.name AS class_teacher_name
          FROM sections s
          JOIN classes c ON c.id = s.class_id
          LEFT JOIN teachers t ON t.id = s.class_teacher_id
         ORDER BY c.name, s.name
        """,
    )
    ix = [s for s in all_secs if _is_class_ix_name(s["class_name"])]
    for s in ix:
        s["label"] = f"{s['class_name']} - {s['name']}"
    return ix


def _get_timings_map(conn: sqlite3.Connection) -> dict:
    row = _one(conn, "SELECT value FROM settings WHERE key='timings_json'")
    if row:
        try:
            data = json.loads(row["value"])
            return {int(p["no"]): f"{p['start']}–{p['end']}" for p in data.get("periods", [])}
        except (ValueError, KeyError, TypeError):
            pass
    return {
        1: "09:20–10:00", 2: "10:00–10:40", 3: "10:50–11:30", 4: "11:30–12:10",
        5: "12:45–13:20", 6: "13:20–13:55", 7: "13:55–14:30", 8: "14:30–15:05",
    }


def compute_pacing_matrix(conn: sqlite3.Connection, section_id: int, remaining_weeks: int = 10) -> dict:
    """Link live scheduled timetable periods per week to remaining Class IX syllabus chapters."""
    remaining_weeks = max(1, min(36, int(remaining_weeks or 10)))
    assigns = _rows(
        conn,
        """
        SELECT a.id AS assignment_id, a.subject_id, a.teacher_id, a.periods_per_week AS assigned_ppw,
               sub.name AS subject_name, sub.code AS subject_code, sub.color, sub.subject_type,
               t.name AS teacher_name,
               (SELECT COUNT(*) FROM timetable tt WHERE tt.assignment_id = a.id) AS scheduled_ppw
          FROM assignments a
          JOIN subjects sub ON sub.id = a.subject_id
          JOIN teachers t ON t.id = a.teacher_id
         WHERE a.section_id = ?
         ORDER BY CASE WHEN LOWER(sub.subject_type)='optional' THEN 2 ELSE 1 END, sub.name
        """,
        (section_id,),
    )

    subjects_out = []
    total_est = 0
    total_comp = 0
    behind_count = 0

    for a in assigns:
        chaps = _rows(
            conn,
            """
            SELECT id, unit_no, title, category, weightage_marks, mcq_focus_marks, desc_focus_marks,
                   est_periods, completed_periods, status, key_concepts, exam_tip, updated_by, updated_at
              FROM ix_chapters
             WHERE section_id = ? AND subject_id = ?
             ORDER BY unit_no
            """,
            (section_id, a["subject_id"]),
        )
        est_p = sum(c["est_periods"] for c in chaps)
        comp_p = sum(min(c["est_periods"], c["completed_periods"]) for c in chaps)
        rem_p = max(0, est_p - comp_p)
        eff_weekly = a["scheduled_ppw"] if a["scheduled_ppw"] > 0 else a["assigned_ppw"]
        avail_p = eff_weekly * remaining_weeks
        buffer_p = avail_p - rem_p

        pct = round((comp_p / est_p) * 100, 1) if est_p > 0 else 100.0
        done_units = sum(1 for c in chaps if c["status"] in ("COMPLETED", "REVISION_DONE"))

        if rem_p == 0:
            pacing_status = "COMPLETED"
            advice = "All units covered — dedicate remaining periods to timed OMR + Descriptive mock papers."
        elif buffer_p < 0:
            pacing_status = "BEHIND"
            behind_count += 1
            advice = f"Deficit of {abs(buffer_p)} periods over {remaining_weeks} weeks — allocate remedial/substitution slots."
        elif buffer_p <= eff_weekly:
            pacing_status = "TIGHT"
            advice = f"Tight margin (+{buffer_p} buffer periods) — stay strictly on weekly chapter schedule."
        else:
            pacing_status = "ON_TRACK"
            advice = f"Healthy pace (+{buffer_p} revision periods available after syllabus completion)."

        if (a["subject_type"] or "").lower() != "optional":
            total_est += est_p
            total_comp += comp_p

        subjects_out.append(
            {
                **a,
                "total_units": len(chaps),
                "completed_units": done_units,
                "est_periods": est_p,
                "completed_periods": comp_p,
                "remaining_periods": rem_p,
                "available_periods": avail_p,
                "buffer_periods": buffer_p,
                "completion_pct": pct,
                "pacing_status": pacing_status,
                "advice": advice,
                "chapters": chaps,
            }
        )

    overall_pct = round((total_comp / total_est) * 100, 1) if total_est > 0 else 0.0
    today = datetime.date.today()
    deadline_days = (datetime.date(2026, 12, 31) - today).days

    return {
        "remaining_weeks": remaining_weeks,
        "overall_core_completion_pct": overall_pct,
        "behind_subjects_count": behind_count,
        "days_to_dec31": deadline_days,
        "subjects": subjects_out,
    }


def update_chapter_progress(
    conn: sqlite3.Connection, chapter_id: int, status: str, completed_periods: int | None, exam_tip: str | None, actor: str
) -> dict:
    chap = _one(conn, "SELECT * FROM ix_chapters WHERE id=?", (chapter_id,))
    if not chap:
        raise ValueError("Chapter not found.")
    valid_statuses = ("PENDING", "IN_PROGRESS", "COMPLETED", "REVISION_DONE")
    st = (status or chap["status"]).upper()
    if st not in valid_statuses:
        raise ValueError("Invalid chapter status.")

    est = chap["est_periods"]
    if completed_periods is None:
        if st in ("COMPLETED", "REVISION_DONE"):
            comp = est
        elif st == "PENDING":
            comp = 0
        else:
            comp = chap["completed_periods"] or max(1, est // 2)
    else:
        comp = max(0, min(est, int(completed_periods)))

    tip = chap["exam_tip"] if exam_tip is None else str(exam_tip).strip()[:500]
    conn.execute(
        """
        UPDATE ix_chapters
           SET status = ?, completed_periods = ?, exam_tip = ?, updated_by = ?, updated_at = CURRENT_TIMESTAMP
         WHERE id = ?
        """,
        (st, comp, tip, actor, chapter_id),
    )
    conn.commit()
    return _one(conn, "SELECT * FROM ix_chapters WHERE id=?", (chapter_id,))


def generate_unit_test_schedule(
    conn: sqlite3.Connection, section_id: int, exam_cycle: str = "UT-2", start_date_str: str | None = None
) -> list:
    """Auto-schedule conflict-free Class IX Unit Tests in ASSEB slots (Mon-Fri P5&P6, Sat P3&P4)."""
    tmap = _get_timings_map(conn)
    if start_date_str:
        try:
            cur_date = datetime.date.fromisoformat(start_date_str)
        except ValueError:
            cur_date = datetime.date(2026, 12, 7)
    else:
        cur_date = datetime.date(2026, 12, 7)

    # Advance to Monday if Sunday
    if cur_date.weekday() == 6:
        cur_date += datetime.timedelta(days=1)

    assigns = _rows(
        conn,
        """
        SELECT a.subject_id, a.teacher_id, sub.name AS subject_name, sub.subject_type, t.name AS teacher_name
          FROM assignments a
          JOIN subjects sub ON sub.id = a.subject_id
          JOIN teachers t ON t.id = a.teacher_id
         WHERE a.section_id = ?
         ORDER BY sub.name
        """,
        (section_id,),
    )
    core_subs = [
        a for a in assigns
        if (a["subject_type"] or "").lower() not in ("optional", "evs", "grammar")
    ]
    opt_subs = [a for a in assigns if (a["subject_type"] or "").lower() == "optional"]

    exam_items = []
    for c in core_subs:
        exam_items.append(
            {
                "label": c["subject_name"],
                "subject_id": c["subject_id"],
                "preferred_teacher_id": c["teacher_id"],
                "scope": f"Units 1–3 ({c['subject_name']} · 25 OMR + 25 Descriptive)",
            }
        )
    if opt_subs:
        opt_names = " / ".join(o["subject_name"].title() for o in opt_subs[:4])
        if len(opt_subs) > 4:
            opt_names += f" (+{len(opt_subs) - 4} more)"
        exam_items.append(
            {
                "label": f"Simultaneous Optional Block ({opt_names})",
                "subject_id": opt_subs[0]["subject_id"],
                "preferred_teacher_id": opt_subs[0]["teacher_id"],
                "scope": "Units 1–2 of Chosen Elective (25 OMR + 25 Descriptive)",
            }
        )

    all_teachers = [r["id"] for r in _rows(conn, "SELECT id FROM teachers ORDER BY id")]
    conn.execute("DELETE FROM ix_unit_tests WHERE section_id=? AND exam_cycle=?", (section_id, exam_cycle))

    d = cur_date
    for item in exam_items:
        while d.weekday() == 6:  # Skip Sundays
            d += datetime.timedelta(days=1)
        dow = d.weekday()  # 0=Mon .. 5=Sat
        if dow == 5:
            p_pair = (3, 4)
            p5_t = tmap.get(3, "10:50–11:30").split("–")[0]
            p6_t = tmap.get(4, "11:30–12:10").split("–")[-1]
            slot_label = f"Periods 3 & 4 ({p5_t}–{p6_t})"
        else:
            p_pair = (5, 6)
            p5_t = tmap.get(5, "12:45–13:20").split("–")[0]
            p6_t = tmap.get(6, "13:20–13:55").split("–")[-1]
            slot_label = f"Periods 5 & 6 ({p5_t}–{p6_t})"

        # Find conflict-free invigilator not teaching OTHER sections during p_pair on dow
        busy_other = {
            r["teacher_id"]
            for r in _rows(
                conn,
                """
                SELECT DISTINCT teacher_id FROM timetable
                 WHERE day = ? AND period IN (?, ?) AND section_id != ?
                """,
                (dow, p_pair[0], p_pair[1], section_id),
            )
        }
        invig_id = None
        if item["preferred_teacher_id"] not in busy_other:
            invig_id = item["preferred_teacher_id"]
        else:
            for tid in all_teachers:
                if tid not in busy_other:
                    invig_id = tid
                    break

        conn.execute(
            """
            INSERT INTO ix_unit_tests
              (section_id, exam_cycle, exam_date, day_index, period_slot, subject_group_label,
               subject_id, max_marks, mcq_marks, desc_marks, invigilator_id, syllabus_scope)
            VALUES (?, ?, ?, ?, ?, ?, ?, 50, 25, 25, ?, ?)
            """,
            (
                section_id,
                exam_cycle,
                d.isoformat(),
                dow,
                slot_label,
                item["label"],
                item["subject_id"],
                invig_id,
                item["scope"],
            ),
        )
        d += datetime.timedelta(days=1)

    conn.commit()
    return get_unit_tests(conn, section_id, exam_cycle)


def get_unit_tests(conn: sqlite3.Connection, section_id: int, exam_cycle: str | None = None) -> list:
    sql = """
        SELECT ut.*, t.name AS invigilator_name
          FROM ix_unit_tests ut
          LEFT JOIN teachers t ON t.id = ut.invigilator_id
         WHERE ut.section_id = ?
    """
    args = [section_id]
    if exam_cycle:
        sql += " AND ut.exam_cycle = ?"
        args.append(exam_cycle)
    sql += " ORDER BY ut.exam_date, ut.id"
    out = _rows(conn, sql, args)
    for r in out:
        r["day_name"] = DAYS[r["day_index"]]
    return out


def evaluate_asseb_ledger(conn: sqlite3.Connection, section_id: int) -> dict:
    """Compute ASSEB Division-I 20% UT + 30% HY + 50% Annual ledger & MCQ/Descriptive skill diagnostics."""
    students = _rows(
        conn,
        "SELECT * FROM ix_students WHERE section_id = ? ORDER BY roll_no",
        (section_id,),
    )
    sub_defs = {s["key"]: s for s in ASSEB_EVAL_SUBJECTS}
    student_rows = []

    diag_acc = {
        s["key"]: {"name": s["name"], "mcq_pcts": [], "desc_pcts": [], "weighted_totals": [], "fails": 0}
        for s in ASSEB_EVAL_SUBJECTS
    }

    passed_students = 0
    active_students = 0

    for st in students:
        marks_rows = _rows(
            conn,
            "SELECT * FROM ix_student_marks WHERE student_id = ?",
            (st["id"],),
        )
        m_by_key = {m["subject_key"]: m for m in marks_rows}
        subj_results = {}
        grand_weighted = 0.0
        all_sub_passed = True

        for sdef in ASSEB_EVAL_SUBJECTS:
            k = sdef["key"]
            m = m_by_key.get(
                k,
                {"ut1": 0, "ut2": 0, "hy_mcq": 0, "hy_desc": 0, "hy_ia": 0, "an_mcq": 0, "an_desc": 0, "an_ia": 0},
            )
            ut1 = float(m["ut1"] or 0)
            ut2 = float(m["ut2"] or 0)
            hy_mcq = float(m["hy_mcq"] or 0)
            hy_desc = float(m["hy_desc"] or 0)
            hy_ia = float(m["hy_ia"] or 0)
            an_mcq = float(m["an_mcq"] or 0)
            an_desc = float(m["an_desc"] or 0)
            an_ia = float(m["an_ia"] or 0)

            ut_w = round(((ut1 + ut2) / 100.0) * 20.0, 2)
            hy_total = hy_mcq + hy_desc + hy_ia
            hy_w = round((hy_total / 100.0) * 30.0, 2)
            an_theory = an_mcq + an_desc
            an_total = an_theory + an_ia
            an_w = round((an_total / 100.0) * 50.0, 2)
            weighted = round(ut_w + hy_w + an_w, 2)

            theory_ok = an_theory >= sdef["theory_pass"]
            ia_ok = an_ia >= sdef["ia_pass"]
            total_ok = weighted >= 30.0
            passed = bool(st["status"] == "ACTIVE" and theory_ok and ia_ok and total_ok)
            if not passed:
                all_sub_passed = False

            grand_weighted += weighted

            if st["status"] == "ACTIVE":
                mcq_pct = ((hy_mcq + an_mcq) / (2.0 * sdef["mcq_max"])) * 100.0
                desc_pct = ((hy_desc + an_desc) / (2.0 * sdef["desc_max"])) * 100.0
                diag_acc[k]["mcq_pcts"].append(mcq_pct)
                diag_acc[k]["desc_pcts"].append(desc_pct)
                diag_acc[k]["weighted_totals"].append(weighted)
                if not passed:
                    diag_acc[k]["fails"] += 1

            subj_results[k] = {
                "ut1": ut1, "ut2": ut2, "ut_weighted": ut_w,
                "hy_mcq": hy_mcq, "hy_desc": hy_desc, "hy_ia": hy_ia, "hy_total": hy_total, "hy_weighted": hy_w,
                "an_mcq": an_mcq, "an_desc": an_desc, "an_ia": an_ia, "an_theory": an_theory, "an_total": an_total, "an_weighted": an_w,
                "weighted_score": weighted,
                "theory_ok": theory_ok,
                "ia_ok": ia_ok,
                "passed": passed,
            }

        overall_pct = round(grand_weighted / len(ASSEB_EVAL_SUBJECTS), 2)
        promoted = bool(st["status"] == "ACTIVE" and all_sub_passed and overall_pct >= 30.0)
        if st["status"] == "ACTIVE":
            active_students += 1
            if promoted:
                passed_students += 1

        grade = (
            "A1" if overall_pct >= 90 else
            "A2" if overall_pct >= 80 else
            "B1" if overall_pct >= 70 else
            "B2" if overall_pct >= 60 else
            "C1" if overall_pct >= 50 else
            "C2" if overall_pct >= 40 else
            "D" if promoted else "NI"
        )

        student_rows.append(
            {
                "id": st["id"],
                "roll_no": st["roll_no"],
                "student_name": st["student_name"],
                "elective_name": st["elective_name"],
                "status": st["status"],
                "subjects": subj_results,
                "grand_weighted": round(grand_weighted, 2),
                "percentage": overall_pct,
                "grade": grade,
                "result": "PROMOTED" if promoted else (st["status"] if st["status"] != "ACTIVE" else "NEEDS_REMEDIAL"),
            }
        )

    diagnostics = []
    for sdef in ASSEB_EVAL_SUBJECTS:
        k = sdef["key"]
        acc = diag_acc[k]
        avg_mcq = round(sum(acc["mcq_pcts"]) / len(acc["mcq_pcts"]), 1) if acc["mcq_pcts"] else 0.0
        avg_desc = round(sum(acc["desc_pcts"]) / len(acc["desc_pcts"]), 1) if acc["desc_pcts"] else 0.0
        avg_wt = round(sum(acc["weighted_totals"]) / len(acc["weighted_totals"]), 1) if acc["weighted_totals"] else 0.0
        gap = round(avg_mcq - avg_desc, 1)
        if avg_desc < 55 or gap >= 8.0:
            focus_tag = "DESCRIPTIVE_DRILL"
            recommendation = f"Descriptive accuracy ({avg_desc}%) trails OMR ({avg_mcq}%) by {gap}% — schedule structured 4-mark answer-writing practice."
        elif avg_mcq < 55 or gap <= -8.0:
            focus_tag = "OMR_DRILL"
            recommendation = f"OMR/MCQ accuracy ({avg_mcq}%) lags Descriptive ({avg_desc}%) — run 20-question timed OMR sheets weekly."
        else:
            focus_tag = "BALANCED"
            recommendation = f"Balanced 50/50 readiness ({avg_mcq}% OMR · {avg_desc}% Descriptive)."
        diagnostics.append(
            {
                "key": k,
                "name": sdef["name"],
                "avg_mcq_pct": avg_mcq,
                "avg_desc_pct": avg_desc,
                "avg_weighted": avg_wt,
                "remedial_count": acc["fails"],
                "focus_tag": focus_tag,
                "recommendation": recommendation,
            }
        )

    checklist = _rows(conn, "SELECT * FROM ix_committee_checklist ORDER BY item_no")
    pass_rate = round((passed_students / active_students) * 100, 1) if active_students else 0.0

    return {
        "subject_defs": ASSEB_EVAL_SUBJECTS,
        "students": student_rows,
        "diagnostics": diagnostics,
        "checklist": checklist,
        "summary": {
            "total_students": len(students),
            "active_students": active_students,
            "promoted_count": passed_students,
            "remedial_count": max(0, active_students - passed_students),
            "pass_rate_pct": pass_rate,
            "checklist_done": sum(1 for c in checklist if c["checked"]),
            "checklist_total": len(checklist),
        },
    }


def map_subject_to_eval_key(subject_name: str, subject_type: str = "Core") -> str | None:
    """Map a school subject row to one of ASSEB's 6 Class IX evaluation keys (asm, eng, math, sci, ssci, elec)."""
    stype_l = (subject_type or "Core").strip().lower()
    name_u = (subject_name or "").strip().upper()
    if stype_l in ("evs", "evs / project", "project", "environmental studies") or "ENVIRONMENTAL" in name_u or name_u == "EVS":
        return None
    if stype_l in ("optional", "elective") or ("ADVANCE" in name_u and "MATH" in name_u):
        return "elec"
    if "ASSAMESE" in name_u:
        return "asm"
    if "ENGLISH" in name_u:
        return "eng"
    if "SOCIAL" in name_u:
        return "ssci"
    if "MATH" in name_u:
        return "math"
    if "SCIENCE" in name_u:
        return "sci"
    return None


def get_teacher_section_scope(conn: sqlite3.Connection, section_id: int, teacher_id: int) -> dict:
    """Return assigned subjects and permitted ASSEB evaluation keys for a teacher in a Class IX section."""
    assigns = _rows(
        conn,
        """
        SELECT sub.name AS subject_name, sub.subject_type
          FROM assignments a
          JOIN subjects sub ON sub.id = a.subject_id
         WHERE a.section_id = ? AND a.teacher_id = ?
        """,
        (int(section_id), int(teacher_id)),
    )
    eval_keys = set()
    optional_names = set()
    for a in assigns:
        ek = map_subject_to_eval_key(a["subject_name"], a["subject_type"])
        if ek:
            eval_keys.add(ek)
        if ek == "elec":
            optional_names.add((a["subject_name"] or "").strip().upper())
    return {
        "assigned_in_section": len(assigns) > 0,
        "eval_keys": sorted(eval_keys),
        "optional_names": sorted(optional_names),
    }


def save_student_with_marks(
    conn: sqlite3.Connection,
    section_id: int,
    payload: dict,
    allowed_subject_keys: set[str] | None = None,
    allow_roster_edit: bool = True,
) -> dict:
    """Create or update a Class IX student and their 6-subject ASSEB assessment marks."""
    sid = payload.get("id")
    existing_st = None
    if sid:
        existing_st = _one(
            conn,
            "SELECT * FROM ix_students WHERE id=? AND section_id=?",
            (int(sid), int(section_id)),
        )
        if not existing_st:
            raise ValueError("Student not found in this Class IX section.")

    if not allow_roster_edit:
        if not existing_st:
            raise PermissionError("Only Principal, Academic In-Charge, or Office Staff can add new students.")
        req_roll = payload.get("roll_no")
        req_name = str(payload.get("student_name") or existing_st["student_name"]).strip()
        req_elec = str(payload.get("elective_name") or existing_st["elective_name"]).strip()
        req_stat = str(payload.get("status") or existing_st["status"]).strip().upper()
        if (
            (req_roll is not None and int(req_roll) != int(existing_st["roll_no"]))
            or req_name != existing_st["student_name"]
            or req_elec.upper() != (existing_st["elective_name"] or "").strip().upper()
            or req_stat != (existing_st["status"] or "ACTIVE").upper()
        ):
            raise PermissionError("Teachers cannot modify student roster fields (roll, name, elective, or status).")
        student_id = int(existing_st["id"])
    else:
        roll_no = int(payload.get("roll_no") or 0)
        if roll_no < 1 or roll_no > 500:
            raise ValueError("Roll number must be between 1 and 500.")
        name = str(payload.get("student_name") or "").strip()
        if len(name) < 2:
            raise ValueError("Student name is required.")
        elective = str(payload.get("elective_name") or "Optional Subject").strip()
        status = str(payload.get("status") or "ACTIVE").upper()
        if status not in ("ACTIVE", "ABSENT", "WITHHELD"):
            status = "ACTIVE"

        if existing_st:
            conn.execute(
                "UPDATE ix_students SET roll_no=?, student_name=?, elective_name=?, status=? WHERE id=? AND section_id=?",
                (roll_no, name, elective, status, int(existing_st["id"]), section_id),
            )
            student_id = int(existing_st["id"])
        else:
            cur = conn.execute(
                "INSERT INTO ix_students (section_id, roll_no, student_name, elective_name, status) VALUES (?, ?, ?, ?, ?)",
                (section_id, roll_no, name, elective, status),
            )
            student_id = cur.lastrowid

    existing_marks = {
        r["subject_key"]: r
        for r in _rows(conn, "SELECT * FROM ix_student_marks WHERE student_id=?", (student_id,))
    }

    marks_dict = payload.get("marks") or {}
    sub_defs = {s["key"]: s for s in ASSEB_EVAL_SUBJECTS}
    for k, sdef in sub_defs.items():
        if k not in marks_dict:
            continue
        m = marks_dict[k] or {}
        ut1 = max(0.0, min(float(sdef["ut_max"]), float(m.get("ut1") or 0)))
        ut2 = max(0.0, min(float(sdef["ut_max"]), float(m.get("ut2") or 0)))
        hy_m = max(0.0, min(float(sdef["mcq_max"]), float(m.get("hy_mcq") or 0)))
        hy_d = max(0.0, min(float(sdef["desc_max"]), float(m.get("hy_desc") or 0)))
        hy_i = max(0.0, min(float(sdef["ia_max"]), float(m.get("hy_ia") or 0)))
        an_m = max(0.0, min(float(sdef["mcq_max"]), float(m.get("an_mcq") or 0)))
        an_d = max(0.0, min(float(sdef["desc_max"]), float(m.get("an_desc") or 0)))
        an_i = max(0.0, min(float(sdef["ia_max"]), float(m.get("an_ia") or 0)))

        if allowed_subject_keys is not None and k not in allowed_subject_keys:
            cur_m = existing_marks.get(k)
            if cur_m:
                unchanged = (
                    abs(float(cur_m["ut1"] or 0) - ut1) < 1e-6
                    and abs(float(cur_m["ut2"] or 0) - ut2) < 1e-6
                    and abs(float(cur_m["hy_mcq"] or 0) - hy_m) < 1e-6
                    and abs(float(cur_m["hy_desc"] or 0) - hy_d) < 1e-6
                    and abs(float(cur_m["hy_ia"] or 0) - hy_i) < 1e-6
                    and abs(float(cur_m["an_mcq"] or 0) - an_m) < 1e-6
                    and abs(float(cur_m["an_desc"] or 0) - an_d) < 1e-6
                    and abs(float(cur_m["an_ia"] or 0) - an_i) < 1e-6
                )
                if unchanged:
                    continue
            raise PermissionError(
                f"You are not authorized to modify '{sdef['name']}' marks in this section."
            )

        conn.execute(
            """
            INSERT INTO ix_student_marks
              (student_id, subject_key, ut1, ut2, hy_mcq, hy_desc, hy_ia, an_mcq, an_desc, an_ia, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(student_id, subject_key) DO UPDATE SET
              ut1=excluded.ut1, ut2=excluded.ut2,
              hy_mcq=excluded.hy_mcq, hy_desc=excluded.hy_desc, hy_ia=excluded.hy_ia,
              an_mcq=excluded.an_mcq, an_desc=excluded.an_desc, an_ia=excluded.an_ia,
              updated_at=CURRENT_TIMESTAMP
            """,
            (student_id, k, ut1, ut2, hy_m, hy_d, hy_i, an_m, an_d, an_i),
        )
    conn.commit()
    return {"student_id": student_id}


def toggle_checklist_item(conn: sqlite3.Connection, item_no: int, checked: bool, actor: str) -> dict:
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M") if checked else ""
    conn.execute(
        "UPDATE ix_committee_checklist SET checked=?, verified_by=?, verified_at=? WHERE item_no=?",
        (1 if checked else 0, actor if checked else "", ts, int(item_no)),
    )
    conn.commit()
    return _one(conn, "SELECT * FROM ix_committee_checklist WHERE item_no=?", (int(item_no),))


def build_home_study_plan(conn: sqlite3.Connection, section_id: int) -> list:
    """Synthesize a daily Class IX Student Self-Study & Revision Routine synced to the live school timetable."""
    slots = _rows(
        conn,
        """
        SELECT tt.day, tt.period, sub.name AS subject_name, sub.subject_type
          FROM timetable tt
          JOIN assignments a ON a.id = tt.assignment_id
          JOIN subjects sub ON sub.id = a.subject_id
         WHERE tt.section_id = ?
         ORDER BY tt.day, tt.period
        """,
        (section_id,),
    )
    by_day = {d: [] for d in range(6)}
    for s in slots:
        by_day[s["day"]].append(s)

    plan = []
    for d in range(6):
        today_subs = []
        for s in by_day[d]:
            if s["subject_name"] not in today_subs:
                today_subs.append(s["subject_name"])
        next_day = (d + 1) % 6
        next_morning = []
        for s in by_day[next_day]:
            if s["period"] <= 4 and s["subject_name"] not in next_morning:
                next_morning.append(s["subject_name"])

        quant_focus = next((x for x in today_subs if "MATH" in x.upper() or "SCIENCE" in x.upper()), "General Mathematics & Science")
        lang_soc_focus = next((x for x in today_subs if any(k in x.upper() for k in ("ENGLISH", "ASSAMESE", "SOCIAL"))), "English / Assamese / Social Science")
        opt_or_gram = next((x for x in today_subs if any(k in x.upper() for k in ("GRAMMAR", "ADVANCE", "GEOGRAPHY", "HISTORY", "HINDI", "BEAUTY", "TOURISM", "ENVIRONMENTAL"))), "Chosen Elective & Grammar")

        if d == 5:  # Saturday Half-Day advantage!
            plan.append(
                {
                    "day": DAYS[d],
                    "morning_slot": "06:00–07:00 AM · Weekly Formula, Map & Poetic Device Recall",
                    "evening_slot_1": "02:30–04:00 PM · Full 45-Mark Timed OMR + 45-Mark Descriptive Mock Practice",
                    "evening_slot_2": f"06:30–07:45 PM · Lab / IA Record Completion & Error Log Review ({opt_or_gram})",
                    "prep_tomorrow": f"Sunday Revision Setup · Organize notes for {', '.join(next_morning[:3]) or 'Monday Core Classes'}",
                }
            )
        else:
            plan.append(
                {
                    "day": DAYS[d],
                    "morning_slot": f"06:00–06:45 AM · Active Recall & Pre-Read for Today's P1–P3 ({', '.join(today_subs[:2]) or 'Core Subjects'})",
                    "evening_slot_1": f"05:30–06:30 PM · Problem Solving & Numericals ({quant_focus})",
                    "evening_slot_2": f"06:45–07:45 PM · 10 OMR Questions + 2 Structured Answers ({lang_soc_focus})",
                    "prep_tomorrow": f"08:30–09:00 PM · Pack & Preview Tomorrow's Morning Core ({', '.join(next_morning[:3]) or 'Core Subjects'}) + {opt_or_gram}",
                }
            )
    return plan


def get_workspace(
    conn: sqlite3.Connection,
    section_id: int | None = None,
    remaining_weeks: int = 10,
    user: dict | None = None,
) -> dict:
    ensure_ix_schema(conn)
    sections = get_ix_sections(conn)
    if not sections:
        return {"has_ix": False, "sections": []}
    valid_ids = {s["id"] for s in sections}
    chosen_id = int(section_id) if section_id and int(section_id) in valid_ids else sections[0]["id"]
    chosen_sec = next(s for s in sections if s["id"] == chosen_id)

    pacing = compute_pacing_matrix(conn, chosen_id, remaining_weeks=remaining_weeks)
    unit_tests = get_unit_tests(conn, chosen_id)
    ledger = evaluate_asseb_ledger(conn, chosen_id)
    study_plan = build_home_study_plan(conn, chosen_id)

    school_row = _one(conn, "SELECT value FROM settings WHERE key='school_name'")
    school_name = school_row["value"] if school_row else "Higher Secondary School"

    all_keys = [s["key"] for s in ASSEB_EVAL_SUBJECTS]
    permissions = {
        "can_manage_roster": True,
        "assigned_in_section": True,
        "allowed_eval_keys": all_keys,
        "optional_names": [],
    }
    if user and user.get("role") == "teacher":
        tid = user.get("teacher_id")
        if tid:
            scope = get_teacher_section_scope(conn, chosen_id, int(tid))
            permissions = {
                "can_manage_roster": False,
                "assigned_in_section": scope["assigned_in_section"],
                "allowed_eval_keys": scope["eval_keys"],
                "optional_names": scope["optional_names"],
            }
        else:
            permissions = {
                "can_manage_roster": False,
                "assigned_in_section": False,
                "allowed_eval_keys": [],
                "optional_names": [],
            }

    return {
        "has_ix": True,
        "school_name": school_name,
        "session": "2026–27",
        "authority": "ASSEB Division-I (Class IX Examination & Curriculum Framework)",
        "sections": sections,
        "active_section": chosen_sec,
        "pacing": pacing,
        "unit_tests": unit_tests,
        "ledger": ledger,
        "study_plan": study_plan,
        "permissions": permissions,
    }


def export_ix_workbook(conn: sqlite3.Connection, section_id: int, remaining_weeks: int = 10) -> tuple[bytes, str]:
    """Generate a 5-sheet .xlsx workbook for Class IX Preparation, Pacing, Unit Tests & ASSEB 20/30/50 Ledger."""
    ws_data = get_workspace(conn, section_id=section_id, remaining_weeks=remaining_weeks)
    sec = ws_data.get("active_section")
    if not sec:
        raise ValueError("No Class IX section found to export.")
    school = ws_data["school_name"]
    wb = Workbook()

    st_title = wb.style(bold=True, size=13, color="FFFFFF", fill="1E3A8A", h="left")
    st_sub = wb.style(italic=True, size=10, color="1E293B", fill="DBEAFE", h="left")
    st_th = wb.style(bold=True, size=10, color="FFFFFF", fill="1D4ED8", border=True, h="center")
    st_cell = wb.style(size=10, border=True, h="center")
    st_left = wb.style(size=10, border=True, h="left", wrap=True)
    st_ok = wb.style(bold=True, size=10, color="065F46", fill="ECFDF5", border=True, h="center")
    st_warn = wb.style(bold=True, size=10, color="92400E", fill="FFFBEB", border=True, h="center")
    st_bad = wb.style(bold=True, size=10, color="991B1B", fill="FEF2F2", border=True, h="center")

    def _status_style(val: str) -> int:
        if val in ("COMPLETED", "REVISION_DONE", "ON_TRACK", "PROMOTED"):
            return st_ok
        if val in ("BEHIND", "NEEDS_REMEDIAL", "WITHHELD"):
            return st_bad
        return st_warn

    # Sheet 1: Syllabus-to-Timetable Pacing (1-indexed rows & cols)
    s1 = wb.add_sheet("1_Syllabus_Pacing")
    s1.widths = {1: 26, 2: 12, 3: 24, 4: 13, 5: 13, 6: 13, 7: 13, 8: 11, 9: 15, 10: 46}
    s1.freeze = (4, 1)
    s1.merge(1, 1, 1, 10)
    s1.set(1, 1, f"{school} — {sec['label']} Syllabus-to-Timetable Pacing (ASSEB 2026–27)", st_title)
    s1.merge(2, 1, 2, 10)
    s1.set(2, 1, f"Remaining Teaching Weeks: {remaining_weeks} · Overall Core Completion: {ws_data['pacing']['overall_core_completion_pct']}%", st_sub)
    headers1 = ["Subject", "Type", "Assigned Teacher", "TT Periods/Wk", "Est. Periods", "Done Periods", "Avail. Periods", "Buffer", "Status", "Engineering / Academic Action"]
    for ci, h in enumerate(headers1, start=1):
        s1.set(3, ci, h, st_th)
    for ri, sub in enumerate(ws_data["pacing"]["subjects"], start=4):
        s1.set(ri, 1, sub["subject_name"], st_left)
        s1.set(ri, 2, sub["subject_type"], st_cell)
        s1.set(ri, 3, sub["teacher_name"], st_left)
        s1.set(ri, 4, sub["scheduled_ppw"], st_cell)
        s1.set(ri, 5, sub["est_periods"], st_cell)
        s1.set(ri, 6, sub["completed_periods"], st_cell)
        s1.set(ri, 7, sub["available_periods"], st_cell)
        s1.set(ri, 8, sub["buffer_periods"], st_cell)
        s1.set(ri, 9, sub["pacing_status"], _status_style(sub["pacing_status"]))
        s1.set(ri, 10, sub["advice"], st_left)

    # Sheet 2: Chapter Blueprints
    s2 = wb.add_sheet("2_Chapter_Blueprints")
    s2.widths = {1: 24, 2: 8, 3: 40, 4: 16, 5: 10, 6: 10, 7: 10, 8: 15, 9: 46}
    s2.freeze = (3, 1)
    s2.merge(1, 1, 1, 9)
    s2.set(1, 1, f"{sec['label']} — ASSEB Chapter Mastery & OMR/Descriptive Exam Tips", st_title)
    for ci, h in enumerate(["Subject", "Unit", "Chapter / Unit Title", "Category", "Marks", "OMR", "Desc", "Status", "High-Yield Exam Tip"], start=1):
        s2.set(2, ci, h, st_th)
    r_idx = 3
    for sub in ws_data["pacing"]["subjects"]:
        for ch in sub["chapters"]:
            s2.set(r_idx, 1, sub["subject_name"], st_left)
            s2.set(r_idx, 2, ch["unit_no"], st_cell)
            s2.set(r_idx, 3, ch["title"], st_left)
            s2.set(r_idx, 4, ch["category"], st_cell)
            s2.set(r_idx, 5, ch["weightage_marks"], st_cell)
            s2.set(r_idx, 6, ch["mcq_focus_marks"], st_cell)
            s2.set(r_idx, 7, ch["desc_focus_marks"], st_cell)
            s2.set(r_idx, 8, ch["status"], _status_style(ch["status"]))
            s2.set(r_idx, 9, ch["exam_tip"], st_left)
            r_idx += 1

    # Sheet 3: Unit Test Schedule
    s3 = wb.add_sheet("3_Unit_Test_Schedule")
    s3.widths = {1: 14, 2: 14, 3: 26, 4: 40, 5: 18, 6: 24, 7: 40}
    s3.freeze = (3, 1)
    s3.merge(1, 1, 1, 7)
    s3.set(1, 1, f"{sec['label']} — Conflict-Free ASSEB Unit Test Schedule (Weekday P5-P6 · Sat P3-P4)", st_title)
    for ci, h in enumerate(["Date", "Day", "ASSEB Period Window", "Subject / Block", "Max Marks", "Invigilator", "Syllabus Scope"], start=1):
        s3.set(2, ci, h, st_th)
    for ri, ut in enumerate(ws_data["unit_tests"], start=3):
        s3.set(ri, 1, ut["exam_date"], st_cell)
        s3.set(ri, 2, ut["day_name"], st_cell)
        s3.set(ri, 3, ut["period_slot"], st_cell)
        s3.set(ri, 4, ut["subject_group_label"], st_left)
        s3.set(ri, 5, f"{ut['mcq_marks']} MCQ + {ut['desc_marks']} Desc", st_cell)
        s3.set(ri, 6, ut["invigilator_name"] or "TBA", st_left)
        s3.set(ri, 7, ut["syllabus_scope"], st_left)

    # Sheet 4: ASSEB 20/30/50 Weighted Result Ledger
    s4 = wb.add_sheet("4_ASSEB_20_30_50_Ledger")
    s4.widths = {1: 8, 2: 24, 3: 24, 4: 12, 5: 12, 6: 12, 7: 12, 8: 12, 9: 12, 10: 13, 11: 12, 12: 10, 13: 18}
    s4.freeze = (3, 1)
    s4.merge(1, 1, 1, 13)
    s4.set(1, 1, f"{sec['label']} — ASSEB Division-I Weighted Evaluation Ledger (20% UT + 30% HY + 50% Annual)", st_title)
    cols4 = ["Roll", "Student Name", "Elective", "Assamese", "English", "Gen. Maths", "Gen. Science", "Social Sci.", "Elective", "Grand Total", "Percent %", "Grade", "Promotion Status"]
    for ci, h in enumerate(cols4, start=1):
        s4.set(2, ci, h, st_th)
    for ri, st in enumerate(ws_data["ledger"]["students"], start=3):
        s4.set(ri, 1, st["roll_no"], st_cell)
        s4.set(ri, 2, st["student_name"], st_left)
        s4.set(ri, 3, st["elective_name"], st_left)
        for idx_k, k in enumerate(("asm", "eng", "math", "sci", "ssci", "elec"), start=4):
            s4.set(ri, idx_k, st["subjects"][k]["weighted_score"], st_cell)
        s4.set(ri, 10, st["grand_weighted"], st_cell)
        s4.set(ri, 11, st["percentage"], st_cell)
        s4.set(ri, 12, st["grade"], st_cell)
        s4.set(ri, 13, st["result"], _status_style(st["result"]))

    # Sheet 5: Weekly Student Home-Study Routine
    s5 = wb.add_sheet("5_Home_Study_Routine")
    s5.widths = {1: 14, 2: 42, 3: 42, 4: 42, 5: 42}
    s5.freeze = (3, 1)
    s5.merge(1, 1, 1, 5)
    s5.set(1, 1, f"{sec['label']} — Recommended Daily Home-Study & Revision Routine (Synced to School Timetable)", st_title)
    for ci, h in enumerate(["Day", "Morning Active Recall", "Evening Session 1 (Quant / Core)", "Evening Session 2 (OMR + Writing)", "Night Prep for Tomorrow"], start=1):
        s5.set(2, ci, h, st_th)
    for ri, sp in enumerate(ws_data["study_plan"], start=3):
        s5.set(ri, 1, sp["day"], st_cell)
        s5.set(ri, 2, sp["morning_slot"], st_left)
        s5.set(ri, 3, sp["evening_slot_1"], st_left)
        s5.set(ri, 4, sp["evening_slot_2"], st_left)
        s5.set(ri, 5, sp["prep_tomorrow"], st_left)

    fname = f"Class_IX_{sec['name']}_Preparation_And_ASSEB_Pack.xlsx"
    return wb.to_bytes(), fname
