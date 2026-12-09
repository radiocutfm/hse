import json
import re
import unicodedata

from sphinx_lens import Lens

from .settings import LENS_INDEX

kb_request = re.compile(r"\b(?:lens|kb|base de conocimiento|seg[uú]n (?:los procedimientos de )?transpile)\b", re.I)
reference_request = re.compile(r"\b(?:(?:TP|AR|INT)-[A-Z0-9-]+|(?:ley|decreto|resoluci[oó]n|asme|iso)\s+\d[\d./]*)", re.I)


def words(text):
    plain = unicodedata.normalize("NFKD", text.casefold()).encode("ascii", "ignore").decode()
    return {word.rstrip("s") for word in re.findall(r"[a-z0-9]+", plain)}


def lookup_transpile(message, references):
    lens = Lens.open(LENS_INDEX)
    approved = {source["code"]: source for source in references}
    queries = []
    for match in reference_request.finditer(message):
        query = match.group().rstrip("./")
        scope = "transpile" if query.upper().startswith("TP-") else "transpile/referencias"
        queries.append((query, scope))

    terms = words(message)
    if any(term.startswith(("llov", "precipitacion")) for term in terms):
        terms.add("lluvia")
    relevant = []
    for path, document in lens.documents.items():
        if path.startswith("transpile/procedimientos/"):
            tags = json.loads(document.metadata.get("tags", "[]"))
            score = sum(words(tag) <= terms for tag in tags)
            if score:
                relevant.append((score, path, document.metadata["id"]))
    for _, path, code in sorted(relevant, key=lambda item: -item[0])[:2]:
        queries.append((f"{code}-S3", path))

    results = {}
    for query, scope in queries[:4]:
        for hit in lens.locate(query, kinds={"section"}, under={scope}, limit=1):
            code = hit.entry.title.partition(" — ")[0]
            source = approved.get(code)
            revision = lens.documents[hit.entry.document].metadata.get("revision")
            if source and source["revision"] == revision and code not in results:
                results[code] = {**source, "text": lens.read(hit.entry.location)}
    return list(results.values())
