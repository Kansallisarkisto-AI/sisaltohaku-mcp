"""Parameter definitions shared by the search tools, so each is described once.

What is specific to one corpus (its filters) is described in that corpus's module; the prose guidance on how to search
is in prompts.py. These descriptions are what the model sees in each tool's parameter schema.
"""

from typing import Annotated

from pydantic import Field

from utils.tooling import MAX_LIMIT

Keyword = Annotated[str, Field(description="What to search for, in the source's own language and spelling. The syntax (several words, \"phrases\", prefix*, a|b) is in the tool description.")]
Offset = Annotated[int, Field(ge=0, description="Pagination start (0, 20, 40, ...).")]
Limit = Annotated[int, Field(ge=1, le=MAX_LIMIT, description=f"Max results (1–{MAX_LIMIT}).")]
YearMin = Annotated[int | None, Field(description="Earliest year. Documents whose dating overlaps [year_min, year_max] are returned.")]
YearMax = Annotated[int | None, Field(description="Latest year.")]
MatchAll = Annotated[bool, Field(description="Require every word (default). False matches any word: wider, and the total then counts documents matching a single word.")]
Fuzzy = Annotated[int, Field(ge=0, le=2, description="Edit distance per word, 0–2 (default 0). Not applied to prefixes or quoted phrases.")]
PageId = Annotated[str, Field(description="The 'Page id:' line of a search hit, copied exactly. It is not the page number.")]
ResearchContext = Annotated[str | None, Field(description="Brief summary of the user's research goal. Used for logging only.")]