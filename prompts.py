"""Everything the model reads, in one file. Plain Python: no parser, no placeholders.

The file has four parts, in the order the model meets them:

    1. SHARED SENTENCES   written once here, used in several texts below. Change one and every text that uses it follows.
    2. COLLECTIONS        what the archive's experts say about each collection. Its `description` and `time_period` are ALWAYS
                          shown (together they are its line in the server instructions); every other key is shown only when the
                          assistant calls describe_collections. Add a key and it appears there, as written, in this order: no code
                          to change. Facts about the data itself are not written anywhere: describe_collections reads them live.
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
    THE TEXT IS IN THE LANGUAGE AND SPELLING OF ITS TIME, NOT IN MODERN FINNISH BY DEFAULT. The collections run from the Middle
    Ages to the 20th century, and the language depends on the collection and the period: Latin, German, Swedish, Russian and
    Finnish all occur, and Finnish becomes common only in the 19th and 20th centuries. Search in the language of the source, and
    in the spelling of its time, which was never standardised in the older material ('bref' not 'brev', 'Åbo' not 'Turku').
    Each collection's languages are given with it; describe_collections has them. Only the catalogue metadata (archive, series
    and unit names, labels) is in Finnish (except some labels in df).
""")

PERIOD_LANGUAGE_SHORT = prose("""
    SEARCH IN THE SOURCE'S OWN LANGUAGE AND SPELLING, not in modern Finnish unless the source is Finnish: the language depends on
    the period (Latin, German, Swedish, Russian, Finnish), and older spelling is unstandardised ('bref' not 'brev'). Catalogue
    labels are in Finnish, except some labels in df.
""")

SEARCH_SYNTAX = prose("""
    KEYWORD SYNTAX: several words must all appear; "quoted words" must appear as that phrase; a trailing * matches any word
    starting with those letters ('lepros*' finds leprosi, leprosorum; at least 3 letters before the *); | lists alternatives
    ('bref|breff', 'reval*|reual*'). AND, OR and NOT are not operators. Words match as written, with no stemming: 'konung' does
    not find 'konungen' (use 'konung*'). Spelling variants are separate words: list them, 'Åbo|Abo'.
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
    login: https://portti.kansallisarkisto.fi/arkistojen-portti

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
# The domain experts' wording below was pasted from their worksheet as they wrote it; their 'Document count' is not used for
# that reason.

ALWAYS_SHOWN = ("description", "time_period")  # the keys that form a collection's line in the server instructions

COLLECTIONS = {
    "df": {
        "title": "Diplomatarium Fennicum",
        "tools": ["df_search", "df_get_charter"],
        "description": "Medieval charters, letters and account entries concerning Finland, mainly in Latin and Swedish.",
        "time_period": "859-1530",
        "languages": prose("""
            Sources in Latin, Swedish, German, Russian and Icelandic; the metadata language field refers 
            to the original source. The searchable text varies by document: a regest in modern Swedish, 
            the source text in its original language (Old Swedish, Latin, German or Icelandic), or a 
            translation (e.g. Finnish). Swedish (modern and old) and Latin are most common
        """),
        "content_type": prose("""
            Administrative and legal records, ecclesiastical documents, diplomatic documents, 
            gravestone inscriptions, church wall-painting texts, inscribed artifacts, and chronicle snippets
        """),
        "geographic_coverage": "Finland and documents concerning Finland held elsewhere (Sweden, Baltic, etc.)",
        "notes": prose("""
            Searchable text is a regest or actual transcribed source. Regest is in modern Swedish and the source text in 
            Old Swedish, German or Icelandic
        """),
        "search_tips": prose("""
            Since the searchable text varies in language, try several languages (e.g. modern Swedish, Latin, Old Swedish, 
            Finnish) and spelling variants. Rely on the metadata date rather than dates in the text
        """),
        "further_reading": prose("""
            Arkistojen Portti guide 'Keskiajan asiakirjat':
            https://portti.kansallisarkisto.fi/arkistojen-portti/keskiajan-asiakirjat
        """),
    },
    "voudintilit": {
        "title": "Voudintilit",
        "tools": ["voudintilit_search", "voudintilit_get_page"],
        "description": "Swedish crown's bailiff accounts from Häme and Satakunta",
        "time_period": "1539–1635",
        "languages": "Swedish",
        "content_type": prose("""
            Tax rolls, land registers, receipts, copies of letters, lists of deserted farms and 
            penalty lists concerning Finland
        """),
        "geographic_coverage": "Häme, Satakunta",
        "research_capabilities": prose("""
            Settlement, economy, trade and social conditions at bailiwick, parish and royal-estate level.
        """),
        "search_tips": prose("""
            Records use 16th–17th-century Swedish with variable spelling; try variant forms or fuzzy search. 
            Finnish farm, village and parish names appear in Swedish or Swedish-influenced forms that vary between 
            years and scribes (e.g. Sääksmäki/Säxmäcki)
        """),    
        "notes": prose("""
            Transcribed from handwritten records, may contain OCR errors, e.g. similar-looking letters and digits confused, 
            abbreviations and units misread.
        """),
        "further_reading": prose("""
            Arkistojen Portti guide 'Voudintilit':
            https://portti.kansallisarkisto.fi/arkistojen-portti/voudintilit
        """),
    },
    "tuomiokirjat": {
        "title": "Tuomiokirjat",
        "tools": ["tuomiokirjat_search", "tuomiokirjat_get_page"],
        "description": prose("""
            Finnish court records, mainly lower courts (district and town courts), with some appellate and special-court. 
            Also includes few other state authorities' records
        """),
        "time_period": "1610–1931",
        "languages": "Mainly Swedish until the late 1800s; Finnish increasingly from then on, varying by region",
        "content_type": prose("""
            Records of district courts (kihlakunnanoikeus), town courts (raastuvanoikeus), kämnär courts (kämnerinoikeus), 
            lagman's courts (laamanninoikeus), land division courts (maanjako-oikeus), some courts of appeal (hovioikeus), 
            and a few other authorities. Criminal trials and proceedings, civil disputes and resolutions, legal decisions 
            and sentences, economic disputes and contracts, correspondence on civil matters
        """),
        "geographic_coverage": "Court districts and other state authorities across Finland; coverage varies by district and period",
        "research_capabilities": prose("""
            Social and legal history of Finland, esp. social history through legal, cases evolution of legal practices 
            over centuries, regional variations in law and customs, language evolution (Finnish and Swedish) 
        """),
        "search_tips": prose("""
            Use fuzzy search for transcription errors, try both Finnish and Swedish terms for older documents, 
            location searches work well for regional studies. No results does not mean no records exist; 
            the material may not be included. Refer users to Astia for the full holdings
        """),
        "notes": "Transcribed from handwritten records, may contain OCR errors",
        "further_reading": prose("""
            Arkistojen Portti guide 'Tuomiokirjat':
            https://portti.kansallisarkisto.fi/arkistojen-portti/tuomiokirjat
        """),
    },
    "perukirjat": {
        "title": "Perukirjat",
        "tools": ["perukirjat_search", "perukirjat_get_page"],
        "description": "Estate inventories (perukirjat) filed with Finnish lower courts",
        "time_period": "1772-1925",
        "languages": "Mainly Swedish until the late 1800s, then increasingly Finnish",
        "content_type": prose("""
            Inventories of a deceased person's property, drawn up for the division of the estate and delivered to the court 
            (hence the series 'Saapuneet asiakirjat', incoming documents)
        """),
        "geographic_coverage": "Court districts from eastern Finland (Pohjois-Savo, Pohjois-Karjala",
        "research_capabilities": "Geneaology, family relations and inheritance, material culture, wealth differences",
        "search_tips": prose("""
            Each volume is one municipality's or court sessions district's inventories, e.g. 'Kerimäen käräjäkunnan perukirjat' 
            in the archive of Kiteen tuomiokunta. Search by the deceased's name, also in its Swedish or normalised form 
            (e.g. Erkki / Erik / Erich). Objects and currency units appear under their historical names. 
            No results does not mean no records exist; the material may not be included. Refer users to Astia for the full 
            holdings
        """),
        "notes": prose("""
            Transcribed from handwritten records, may contain OCR errors. Tabular lists of items and values may be misrecognised, 
            and rows may be mixed up, so an item may be paired with the wrong value.
        """),
        "further_reading": prose("""
            Arkistojen Portti guide 'Perukirjat':s
            https://portti.kansallisarkisto.fi/arkistojen-portti/perukirjat
        """),
    },
    "ortodoksiset_kirkonkirjat": {
        "title": "Ortodoksiset kirkonkirjat",
        "tools": ["ortodoksiset_kirkonkirjat_search", "ortodoksiset_kirkonkirjat_get_page"],
        "description": "Orthodox church records (parish registers) in Finland in Russian, Swedish and Finnish",
        "time_period": "1772 –1941",
        "languages": "Russian transcribed in cyrillic alphabet, or Swedish; Finnish is also used from the 1920s",
        "content_type": prose("""
            Records kept by Orthodox parishes and the Eastern Finland travelling-priest service, in the civil-registration 
            archive (väestörekisteriarkisto): communion and parish books (rippikirjat), registers of births, marriages and 
            deaths (metrikat), banns and marriage records, migration lists and certificates, main books (pääkirjat) and 
            indexes, military-service lists, and some estate inventories
        """),
        "geographic_coverage": prose("""
            Orthodox parishes in Finland. Does not include parish registers from the territories ceded to the Soviet Union
        """),
        "research_capabilities": "Population history, genealogy, migration of the Orthodox population, and wartime evacuation",
        "search_tips": prose("""
            The record type is given in the volume's unit name, e.g. 'Rippikirjat'. Personal names vary between Russian, 
            Swedish and Finnish forms (e.g. Иван / Iwan / Ivan / Johannes / Juho); try several forms and include patronymics. 
            Search in both Cyrillic and Latin script. Dates may follow the Julian calendar (12–13 days behind the Gregorian). 
            Some estate inventories are included; search the perukirjat collection as well
        """),
        "notes": "Transcribed from handwritten records, may contain OCR errors",
        "further_reading": prose("""
            Arkistojen Portti guide 'Ortodoksiset kirkonarkistot':
            https://portti.kansallisarkisto.fi/arkistojen-portti/ortodoksiset-kirkonarkistot
        """),
    },
}

# =====================================================================================================================
# 3. SERVER INSTRUCTIONS  (ALWAYS shown)
# =====================================================================================================================

# One line per collection, from the experts' description and period: a list, so built here, not in prose().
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
    prose(f"""
        READING RESULTS: {MACHINE_TEXT} Missing catalogue fields mean 'not recorded', not 'none'. Cite the document or page as each
        hit leads, and give the user the link the hit carries. Reply in the user's language, but reproduce ids, place names and
        labels verbatim: they are what the user cites and what you pass back as filters.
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

        {PERIOD_LANGUAGE_SHORT} Languages here: {COLLECTIONS['df']['languages']}.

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
        Search the bailiff accounts (voudintilit) of the Swedish crown. Each hit is ONE PAGE of an account
        book (a volume holds one bailiwick's accounts for one year), and accounts continue across pages.

        {PERIOD_LANGUAGE_SHORT} Languages here: {COLLECTIONS['voudintilit']['languages']}.

        {SEARCH_SYNTAX}

        Narrow with the filters before paging. Cite a page as the hit leads (account book, years, page). {ASTIA_RULE} Pass a page id
        to voudintilit_get_page for the full text and the neighbouring pages.

        {EMPTY_RESULTS} {MACHINE_TEXT}
    """),
    "voudintilit_get_page": prose("""
        Fetch one bailiff-account page by its page id (shown on every voudintilit_search hit) and return its full text, with the ids
        of the previous and next pages in the same volume — accounts continue across pages, so follow next_page_id to keep reading.
    """),
    "tuomiokirjat_search": prose(f"""
        Search tuomiokirjat, the Finnish lower-court records (town and district courts). Each hit is ONE PAGE of a court volume, and a
        case runs across pages.

        {PERIOD_LANGUAGE_SHORT} Languages here: {COLLECTIONS['tuomiokirjat']['languages']}.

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
    "perukirjat_search": prose(f"""
        Search perukirjat, estate inventories filed with Finnish lower courts. Each hit is ONE PAGE of a volume, and an
        inventory runs across pages.

        {PERIOD_LANGUAGE_SHORT} Languages here: {COLLECTIONS['perukirjat']['languages']}.

        {SEARCH_SYNTAX}

        The text is handwriting-recognition output with many errors: try spelling variants and fuzzy=1. Narrow with the filters
        before paging: collection is the court district's archive, municipality the place (the unit is named like 'Kerimäen
        käräjäkunnan perukirjat'). Cite a page as the hit leads (unit, years, page) with the archive named beneath. {ASTIA_RULE}
        Pass a hit's page id to perukirjat_get_page for the full page and its neighbours.

        {EMPTY_RESULTS} {MACHINE_TEXT}
    """),
    "perukirjat_get_page": prose("""
        Fetch one estate-inventory page by its page id (shown on every perukirjat_search hit) and return its full text, with the ids
        of the previous and next pages in the same volume — an inventory runs across pages, so follow the neighbours to read it through.
    """),
    "ortodoksiset_kirkonkirjat_search": prose(f"""
        Search ortodoksiset kirkonkirjat, Orthodox church records in Finland. Each hit is ONE PAGE of a register volume.

        Languages: {COLLECTIONS['ortodoksiset_kirkonkirjat']['languages']}.

        {SEARCH_SYNTAX}

        The text is handwriting-recognition output with many errors: try spelling variants and fuzzy=1. Narrow with the filters
        before paging: collection is the parish archive, record_type the kind of record (e.g. 'Rippikirja', 'Metrikka', 'Vihkimä').
        Cite a page as the hit leads (record type, years, page) with the archive named beneath.
        {ASTIA_RULE} Pass a hit's page id to ortodoksiset_kirkonkirjat_get_page for the full page and its neighbours.

        {EMPTY_RESULTS} {MACHINE_TEXT}
    """),
    "ortodoksiset_kirkonkirjat_get_page": prose("""
        Fetch one church-record page by its page id (shown on every ortodoksiset_kirkonkirjat_search hit) and return its full text, with
        the ids of the previous and next pages in the same volume.
    """),
    "describe_collections": prose("""
        What each collection is, in the archive experts' words (period, languages, content, how to read it critically, further
        reading), plus what the index holds now. No argument gives an overview of all. Use it when asked what is available, and
        before searching a collection you do not know.
    """),
}