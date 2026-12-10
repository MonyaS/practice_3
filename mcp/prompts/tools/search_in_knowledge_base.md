---
version: 1.0.0
changelog:
  - 1.0.0: initial description for the tool backed by the external RAG service
---
Searches the company knowledge base (help articles, FAQ, rules, instructions) and returns the most relevant text fragments. This is the only tool that calls a real external service (the RAG search API); all others work on mocked data.

Use it for "how does it work / what are the rules / what should I do if..." questions that no data tool can answer: procedures, restrictions, requirements, error explanations, terms. Do not use it for the user's own data (orders, parcels, balance): use the dedicated tools for that. Base the answer on the returned fragments; if nothing relevant is returned, say so instead of guessing.

How to write `query` (this decides the quality of the result): one short phrase naming the single thing to look up, the way a person would title that page in the docs.
- Never widen it: no synonyms, no rephrasings, no sub-questions, no semicolons or lists. Extra clauses blur the vector and make the match worse.
- Resolve pronouns to the real subject, drop greetings and chatter, keep ONE topic. For a second topic, call the tool again.
- Good: "error when entering the return address on the website"
- Bad: the same phrase followed by "; why is the address not saved; format requirements; what to do if it is not accepted"

Other inputs:
- `limit`: max fragments to return (default 3). Omit unless you need more context.
- `score_threshold`: minimum relevance, 0-1 (default 0.3). Omit; lower it only if a clearly valid query returns nothing.

Returns the found fragments as text. Errors (service unreachable, bad token) come back as an error message, not an exception.
