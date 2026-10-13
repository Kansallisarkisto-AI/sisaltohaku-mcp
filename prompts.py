"""Everything the model reads, in one file. Plain Python: no parser, no placeholders.

The file has four parts, in the order the model meets them:

    1. SHARED SENTENCES   written once here, used in several texts below.
    2. COLLECTIONS        what the archive's experts say about each collection. A short `summary` is ALWAYS shown (it is a
                          line in the server instructions); every other key is shown only when the assistant calls
                          describe_collections. Add a key and it appears there, as written, in this order: no code to change.
    3. SERVER INSTRUCTIONS  ALWAYS shown. Built from the parts above.
    4. TOOL DESCRIPTIONS    ALWAYS shown, one per tool. (Parameter descriptions live next to the parameters, in utils/params.py
                          and the tool modules, because they must change with the logic.)

`python show_prompts.py` prints all of this as the model sees it, with sizes, and says what is always shown and what is not.

HOW TO WRITE A TEXT: put it between triple quotes inside prose(...). Wrap and indent it however reads well, and paste text in
as it comes; a blank line starts a new paragraph. To include a shared sentence write it as an f-string with the name in braces:
prose(f'''... {SEARCH_SYNTAX} ...''').

Some MCP clients do not show the server instructions to the model, but every client shows tool descriptions. So anything the
model must know to search well is repeated in the tool descriptions, written once above and included by name.
"""

import re


def prose(text: str) -> str:
    """Prose written however it wraps. Within a paragraph every run of whitespace (line breaks and indentation too) becomes one
    space, so none of the source layout reaches the model; a blank line starts a new paragraph."""
    return "\n\n".join(" ".join(paragraph.split()) for paragraph in re.split(r"\n\s*\n", text.strip()) if paragraph.strip())


# =====================================================================================================================
# 1. SHARED SENTENCES
# =====================================================================================================================

INTRO = "Full-text search over corpora of machine-transcribed archival text from Kansallisarkisto (the National Archives of Finland)."

PERIOD_LANGUAGE = prose("""
    THE TEXT IS MAINLY NOT IN MODERN FINNISH. Finland was part of the Swedish realm until 1809, so the older sources are mostly in
    early-modern Swedish, Russian, Latin and German. Finnish appears mainly in the later court records. Search in the source
    language and in period spelling: 'bref' not 'brev', 'konung' not 'kung', 'Åbo' not 'Turku'. Catalogue metadata
    (language labels, countries, index terms, archive and series names) is in Finnish.
""")

PERIOD_LANGUAGE_SHORT = prose("""
    SEARCH IN PERIOD SPELLING: older texts are mainly in early-modern Swedish ('bref' not 'brev', 'konung'
    not 'kung', 'Åbo' not 'Turku'), also in Latin, German and Russian. Finnish appears mainly in the later court records.
""")

SEARCH_SYNTAX = prose("""
    KEYWORD SYNTAX: several words must all appear; "quoted words" must appear as that phrase; a trailing * is a prefix
    ('lepros*', at least 3 letters before the *); | lists alternatives ('bref|breff', 'reval*|reual*'). AND, OR and NOT are not
    operators. Words match exactly as written, with no stemming or accent folding: 'konung' does not find 'konungen' (use
    'konung*') and 'Abo' does not find 'Åbo'.
""")

EMPTY_RESULTS = prose("""
    Spelling was never standardised, which is the usual reason a search looks empty: before concluding the archive has
    nothing, retry with fuzzy=1 on a base form or list the spelling variants with |.
""")

MACHINE_TEXT = "The text is machine-recognised, so check quotations against the archive rather than presenting them as exact."

# The Astia link rules are relied on elsewhere: tests/test_prompts.py checks that the link shape described here is the one
# add_astia_urls.py writes, and that "Never build, edit or guess" is still here. Keep both when rewording.
ASTIA = prose("""
    ASTIA is Kansallisarkisto's online service (astia.narc.fi) for searching the archive's records, viewing the digitised pages
    and ordering or requesting access to material. Users may mention it: 'in Astia' means the archive's own catalogue and image
    viewer, as opposed to this search. A page hit carries an 'Astia:' link that opens that page's original image, shaped like
    https://astia.narc.fi/uusiastia/viewer/?fileId=…&aineistoId=… Copy it exactly as shown. Never build, edit or guess one:
    fileId is Astia's own number, unrelated to the page number, and cannot be worked out from a page id or a volume. If a hit
    has no Astia line, say that no link is available.
""")

ASTIA_RULE = "Give the user a hit's Astia link exactly as shown, never built or edited; if a hit has none, say so."

PORTTI = prose("""
    ARKISTOJEN PORTTI (the Archives Gateway) is Kansallisarkisto's guide to using its collections, in Finnish and open without
    login: https://portti.kansallisarkisto.fi/arkistojen-portti/arkistojen-portti

    It holds few records itself. Its collection guides (aineisto-oppaat) and glossary of archival terms explain what a record
    group is, how it is organised and how to read it critically, and how to find it in Astia. Use it for questions about the
    collections behind these results, never as a source of records. With a web tool, search it in Finnish; otherwise point the
    user to it and name the guide to look for. Give portal links only as written here or as your web tool returned them, never
    built by you.
""")


# =====================================================================================================================
# 2. COLLECTIONS
# =====================================================================================================================
# One entry per collection, keyed by the name in corpora.py.
#   title, tools   required. `tools` lists the collection's tool names (a test checks them against the registered tools).
#   description, time_period   required. ALWAYS shown, together, as this collection's line in the server instructions
#                  ("<title> (<tools>): <description>, <time_period>"): what it is and from when to when, short, in the experts' words.
#   everything else  shown only on request, in this order, labelled from the key ("content_type" -> "Content type").
#                  Any key can be added or removed. A web address goes last in its text, with no full stop after it.
# Facts that change when the data does (how many documents, the dated range, how they are spread over time, what is missing, the
# values in a field) are not written here or in any tool description: describe_collections reads them from the index each time.


ALWAYS_SHOWN = ("description", "time_period")  # the keys that form a collection's line in the server instructions

COLLECTIONS = {
    "df": {
        "title": "Diplomatarium Fennicum",
        "tools": ["df_search", "df_get_charter"],
        "description": "Medieval charters, letters and account entries concerning Finland",
        "time_period": "859-1530",
        "languages": "Latin, Swedish, German, Russian, Icelandic",
        "content_type": prose("""
            Administrative and legal records, ecclesiastical documents, diplomatic documents, gravestone
            inscriptions, church wall-painting texts, inscribed artifacts, and chronicle snippets
        """),
        "further_reading": prose("""
            Arkistojen Portti guide 'Keskiajan asiakirjat':
            https://portti.kansallisarkisto.fi/arkistojen-portti/keskiajan-asiakirjat
        """),
    },
    "voudintilit": {
        "title": "Voudintilit",
        "tools": ["voudintilit_search", "voudintilit_get_page"],
        "description": "Swedish crown's bailiff accounts",
        "time_period": "1539-1635",
        "languages": "Swedish",
        "content_type": prose("""
            Tax rolls, land registers, receipts, copies of letters, lists of deserted farms and penalty lists
            concerning Finland.
        """),
        "geographic_coverage": "Häme, Satakunta",
        "research_capabilities": prose("""
            The collection makes it possible to examine the era's social phenomena, settlement, economy,
            commerce and social conditions, both in bailiwicks and in individual parishes and royal estates.
        """),
        "notes": "Transcribed from handwritten records, may contain OCR errors",
        "further_reading": prose("""
            Arkistojen Portti guide 'Voudintilit':
            https://portti.kansallisarkisto.fi/arkistojen-portti/voudintilit
        """),
    },
    "tuomiokirjat": {
        "title": "Tuomiokirjat",
        "tools": ["tuomiokirjat_search", "tuomiokirjat_get_page"],
        "description": "Finnish lower-court records (town and district courts)",
        "time_period": "17th-20th centuries (1600s-1900s)",
        "languages": "Finnish appears from 19th century onwards, older records mainly Swedish",
        "content_type": prose("""
            Criminal trials and proceedings, civil disputes and resolutions, legal decisions and sentences,
            social history through legal cases, economic disputes and contracts
        """),
        "geographic_coverage": "All major Finnish court districts",
        "research_capabilities": prose("""
            Social and legal history of Finland, evolution of legal practices over centuries, regional
            variations in law and customs, language evolution (Finnish and Swedish)
        """),
        "search_tips": prose("""
            Use fuzzy search for transcription errors, try both Finnish and Swedish terms for older documents,
            court records best for social history 1600s-1900s, location searches work well for regional studies
        """),
        "notes": "Transcribed from handwritten records, may contain OCR errors",
        "further_reading": prose("""
            Arkistojen Portti guide 'Tuomiokirjat':
            https://portti.kansallisarkisto.fi/arkistojen-portti/tuomiokirjat
        """),
    },
}


# =====================================================================================================================
# 3. SERVER INSTRUCTIONS  (ALWAYS shown)
# =====================================================================================================================

_COLLECTION_LINES = "\n".join(f"- {c['title']} ({', '.join(c['tools'])}): " + ", ".join(c[key] for key in ALWAYS_SHOWN) for c in COLLECTIONS.values())

SERVER_INSTRUCTIONS = "\n\n".join([
    INTRO,
    "The collections:\n\n" + _COLLECTION_LINES,
    PERIOD_LANGUAGE,
    prose("""
        HOW TO SEARCH: each search tool describes its keyword syntax and what to try when a search looks empty, and its parameters
        describe its filters. For background on a collection (what it holds, how to read it, further reading) and for what the
        index holds now, call describe_collections.
    """),
    ASTIA,
    PORTTI,
])


# =====================================================================================================================
# 4. TOOL DESCRIPTIONS  (ALWAYS shown). The keys are the tool names.
# =====================================================================================================================

TOOLS = {
    "df_search": prose(f"""
        Search Diplomatarium Fennicum, the scholarly edition of medieval charters, letters and account entries concerning Finland.

        {PERIOD_LANGUAGE_SHORT}

        {SEARCH_SYNTAX} The catalogue fields are searched too, so index-term words work (Finnish, e.g. 'Piispat' bishops, 'Kirjeet'
        letters).

        A PLACE IS TWO DIFFERENT QUESTIONS: the issuingplace filter finds charters ISSUED there and leaves out those with no recorded
        place; charters ABOUT a place name it in period spelling in the text, so search that as a keyword — Tallinn is
        'reval*|reual*|revel*|reuel*|reffl*'.

        Some charters are catalogued but not transcribed: they are still returned (findable by place and index term, or with the
        language filter) and marked as untranscribed. Every hit has a DF number, the citable identifier: pass it to df_get_charter for
        the full transcript, and give the user the link shown. Coverage is uneven in time, so a thin result for a period may reflect
        the archive, not the query; describe_collections shows how the charters are spread.

        {EMPTY_RESULTS} {MACHINE_TEXT}

        Example: df_search(keyword='konung', issuingplace='Åbo', year_min=1300, year_max=1400).
    """),
    "df_get_charter": prose("""
        Fetch one Diplomatarium Fennicum charter by its DF number — the citable identifier shown on every df_search hit — and
        return its full transcript with dating, place of issue, language and index term. Use it after df_search to read a hit in
        full instead of its snippet. The charter's own page at https://df.kansallisarkisto.fi/document/<number>
        carries the printed-edition references and any images. Example: df_get_charter(df_number=1451).
    """),
    "voudintilit_search": prose(f"""
        Search the bailiff accounts (voudintilit) of the Swedish crown held by Kansallisarkisto. Each hit is ONE PAGE of an account
        book (a volume holds one bailiwick's accounts for one year), and accounts continue across pages.

        {PERIOD_LANGUAGE_SHORT}

        {SEARCH_SYNTAX}

        Narrow with the filters before paging. Cite a page as the hit leads (account book, years, page). {ASTIA_RULE} Pass a page id
        to voudintilit_get_page for the full text and the neighbouring pages.

        Background on what these accounts are and how to read them critically: Arkistojen Portti guide 'Voudintilit'
        https://portti.kansallisarkisto.fi/arkistojen-portti/voudintilit

        {EMPTY_RESULTS} {MACHINE_TEXT}
    """),
    "voudintilit_get_page": prose("""
        Fetch one bailiff-account page by its page id (shown on every voudintilit_search hit) and return its full text, with the ids
        of the previous and next pages in the same volume — accounts continue across pages, so follow next_page_id to keep reading.
    """),
    "tuomiokirjat_search": prose(f"""
        Search tuomiokirjat, the Finnish lower-court records (town and district courts). Each hit is ONE PAGE of a court volume, and a
        case runs across pages.

        {PERIOD_LANGUAGE_SHORT}

        {SEARCH_SYNTAX}

        The text is handwriting-recognition output with many errors: try spelling variants and fuzzy=1. Common words match thousands
        of pages, so narrow with the filters before paging. Cite a page as the hit leads (series, years, page) with the archive named
        beneath. {ASTIA_RULE} Pass a hit's page id to tuomiokirjat_get_page for the full page and its neighbours.

        {EMPTY_RESULTS} {MACHINE_TEXT}
    """),
    "tuomiokirjat_get_page": prose("""
        Fetch one court-record page by its page id (shown on every tuomiokirjat_search hit) and return its full text, with the ids of
        the previous and next pages in the same volume — a case runs across pages, so follow the neighbours to read it through.
    """),
    "describe_collections": prose("""
        What each collection is, in the archive experts' words (period, languages, content, how to read it critically, further
        reading), plus what the index holds now. No argument gives an overview of all. Use it when asked what is available, and
        before searching a collection you do not know.
    """),
}