# Sisältöhaku – MCP server

A [Model Context Protocol](https://modelcontextprotocol.io) server, built with [FastMCP](https://gofastmcp.com), that lets an LLM search machine-transcribed historical records held by the National Archives of Finland (Kansallisarkisto). The records live in Elasticsearch indices, and are available also via the [Sisältöhaku](https://sisaltohaku.demo.kansallisarkisto.fi) search interface. The server turns the indices into search and read tools, and describes them to the LLM.

The text is in the languages of its time (Latin, German, Swedish, Russian and, increasingly from the 19th century, Finnish), and it is machine-recognised (handwriting recognition), so it contains errors.

## Collections and tools

| Collection (index) | What it is | Tools |
|---|---|---|
| `df` | Diplomatarium Fennicum: medieval charters, letters and account entries concerning Finland | `df_search`, `df_get_charter` |
| `voudintilit` | Bailiff accounts of the Swedish crown, 16th–17th century; one hit is one page | `voudintilit_search`, `voudintilit_get_page` |
| `tuomiokirjat` | Finnish lower-court records, 17th–20th century; one hit is one page | `tuomiokirjat_search`, `tuomiokirjat_get_page` |
| `perukirjat` | Estate inventories filed with Finnish lower courts, 18th–20th century; one hit is one page | `perukirjat_search`, `perukirjat_get_page` |
| `ortodoksiset_kirkonkirjat` | Orthodox church records (parish registers) in Finland, 18th–20th century; one hit is one page | `ortodoksiset_kirkonkirjat_search`, `ortodoksiset_kirkonkirjat_get_page` |

| Tool | Purpose |
|---|---|
| `*_search` | Full-text search of one collection, with filters (years, and for `df` place and language; for the page collections the collection (archive) plus `series` for tuomiokirjat, `account_book` for voudintilit, `municipality` for perukirjat and `record_type` for ortodoksiset_kirkonkirjat) |
| `df_get_charter` | One charter in full, by its DF number |
| `*_get_page` | One page in full by its page id, with the ids of the pages either side of it |
| `describe_collections` | What each collection is, plus live figures read from the index: document counts, the dated range, the spread over centuries, what is missing, the values of a field |

Keyword syntax in the search tools: several words must all appear; `"quoted words"` match as a phrase; a trailing `*` matches any word starting with those letters (at least three before the `*`); `a|b` lists alternatives; `fuzzy` allows 1–2 edits per word. There is no stemming, so spelling variants are listed explicitly (`konung*`, `bref|breff`).

## Quick start

Python 3.11 or newer.

    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt

Create a `.env` file (or set the variables in the environment):

    ES_URL=http://localhost:9200
    ES_API_KEY=...

Run it:

    python main.py

| Variable | Required | Meaning |
|---|---|---|
| `ES_URL` | yes | Address of the Elasticsearch cluster |
| `ES_API_KEY` | no | API key for the cluster. Use a **read-only** key |
| `MCP_PATH` | no, default `/mcp/` | Where the MCP endpoint is mounted (see "Behind a load balancer or proxy") |

The server listens on `0.0.0.0:4200`:

| Path | |
|---|---|
| `/mcp/` and `/mcp` | The MCP endpoint (streamable HTTP). Both work and neither redirects: Claude's connector form removes a trailing slash, so the server answers either way |
| `/health` | Liveness: the process is up |
| `/ready` | Readiness: Elasticsearch answers for every collection. Reports document counts and a hash of everything the model is shown (the prompt version), which is also logged at startup |

## Docker

    docker build -t sisaltohaku-mcp-server .
    docker run -p 4200:4200 --env-file .env sisaltohaku-mcp-server

A minimal `Dockerfile`:

    FROM python:3.11-slim
    WORKDIR /app
    COPY requirements.txt .
    RUN pip install --no-cache-dir -r requirements.txt
    COPY . .
    EXPOSE 4200
    CMD ["python", "main.py"]

Inside a container, `localhost` is the container itself. A container reaches Elasticsearch running on the host at `http://host.docker.internal:9200` (on Linux Docker Engine add `--add-host=host.docker.internal:host-gateway`), and an Elasticsearch service in the same Docker network at its service name, for example `http://elasticsearch:9200`. Do not put quotes around values in a file that `docker run --env-file` reads.

## Connecting a client

- **MCP Inspector:** `npx @modelcontextprotocol/inspector`, choose *Streamable HTTP*, URL `http://localhost:4200/mcp/`. Leave optional fields empty, not `0`.
- **Claude Code:** `claude mcp add --transport http kansallisarkisto http://localhost:4200/mcp/`
- **Claude Desktop** (server on the same machine): add a stdio server that runs `npx mcp-remote http://localhost:4200/mcp/`.
- **Claude.ai and other cloud-hosted clients** connect from the internet, so `localhost` is not reachable. Expose the server over HTTPS through a reverse proxy, or for a short test through a tunnel such as Cloudflare Tunnel or ngrok.

After changing the server, restart it and start a new chat: clients cache the tool list for a session.

## Behind a load balancer or proxy

A load balancer forwards a path as it is; it does not strip a prefix. So the server has to listen at the path the balancer routes. Set `MCP_PATH` to match, for example `MCP_PATH=/mcp/`. `/health` and `/ready` stay at the root whatever the path is, so point health checks at `/health`. Two copies of the server can run side by side on different ports and paths, for example to test a new version before replacing the old one.

## Security

The server has **no authentication**: anyone who can reach it can search the indices. Give it a read-only Elasticsearch key, restrict the network, and put authentication in front of it (the reverse proxy or the platform) if it is reachable from the internet. Check the terms of use of the data you serve.

## What the indices must contain

Each collection module declares the fields it relies on, and the integration tests check them against the real cluster. Fields marked *keyword* need a `.keyword` subfield (Elasticsearch's default for text fields); filters match on it.

| Index | text | keyword | numeric |
|---|---|---|---|
| `df` | `transcript`, `indexterm` | `df`, `language`, `issuingplace`, `issuingplacecountry`, `transcript` | `dating_start_year`, `dating_end_year` |
| `voudintilit` | `teksti` | `aineistokokonaisuus`, `arkistoyksikkö` | `alkuvuosi`, `loppuvuosi`, `ay_id` |
| `tuomiokirjat` | `teksti` | `aineistokokonaisuus`, `pääsarja` | `alkuvuosi`, `loppuvuosi`, `ay_id` |
| `perukirjat` | `teksti` | `aineistokokonaisuus`, `arkistoyksikkö` | `alkuvuosi`, `loppuvuosi`, `ay_id` |
| `ortodoksiset_kirkonkirjat` | `teksti` | `aineistokokonaisuus`, `arkistoyksikkö` | `alkuvuosi`, `loppuvuosi`, `ay_id` |

Conventions: a year of `0` or none means unknown, and a document with no end year counts as a single year, its start. The page collections use `ay_id` (the volume) and `file_id` (the page number within it) to find the neighbouring pages, and an optional `url` field is shown as the link to the page image.

## Tests

    pip install pytest pytest-asyncio pyflakes
    python -m pytest                                          # fast, no network: a fake Elasticsearch stands in
    KA_INTEGRATION=1 python -m pytest -m integration -v       # read-only, against the real cluster (needs ES_URL and ES_API_KEY)
    KA_INTEGRATION=1 KA_EXTERNAL=1 python -m pytest -m "integration or external" -v -s    # also fetches the web links in the prompts

## Project layout

    main.py            entry point: loads every tool, logs the prompt version, serves
    server.py          the FastMCP instance, /health and /ready
    corpora.py         the list of collections; main.py, /ready and the tests all read it
    prompts.py         the text the model reads: instructions, tool descriptions, collection descriptions
    show_prompts.py    prints exactly what the model is shown, with sizes (--live adds the figures read from the index)
    tools/             one module per collection, plus describe_collections
    utils/             Elasticsearch access, keyword syntax, shared parameter definitions
    tests/             unit tests and opt-in tests against a real cluster

## Adding a collection

1. `tools/<name>.py`: copy the closest existing module. It declares `INDEX`, `UNIT`, `YEAR_FIELDS` and `REQUIRES` (the fields its filters rely on), and registers `<name>_search` and `<name>_get_*` tools. It may also declare `LISTED_VALUES` and `COUNT_MISSING` (fields whose values, or missing values, `describe_collections` reports live).
2. `prompts.py`: an entry in `COLLECTIONS` (title, tools, description, time_period) and a description for each tool in `TOOLS`.
3. Add `"<name>"` to `CORPORA` in `corpora.py`.

The tests catch the usual slips: a module missing from `CORPORA`, a collection whose tools differ from the registered ones, a tool with no description, a placeholder left in a prompt, or a tool description that states a fact the index can answer.