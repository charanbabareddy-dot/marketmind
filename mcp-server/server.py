import os, json, time, hashlib
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv
from serpapi import GoogleSearch
from mcp.server.fastmcp import FastMCP

load_dotenv()
mcp = FastMCP("Market Research Server", host="127.0.0.1", port=3001)

CACHE_DIR = Path(__file__).parent / "cache"
CACHE_DIR.mkdir(exist_ok=True)


@mcp.tool()
def research_query(query: str, num_results: int = 5) -> str:
    """Search the web for market research and competitor info.
    Returns JSON with title, snippet, link and accessed_at for each result."""

    # 1. Cache: same query again = no new SerpAPI call (saves money)
    key = hashlib.md5(f"{query}|{num_results}".encode()).hexdigest()
    cache_file = CACHE_DIR / f"{key}.json"
    if cache_file.exists():
        data = json.loads(cache_file.read_text())
        data["from_cache"] = True
        print(f"[cache] {query}")
        return json.dumps(data)

    api_key = os.getenv("SERPAPI_API_KEY")
    if not api_key:
        return json.dumps({"error": "SERPAPI_API_KEY is not set"})

    # 2. Retry: try 3 times, wait 1s then 2s (exponential backoff)
    results = {}
    for attempt in range(3):
        try:
            params = {"engine": "google", "q": query,
                      "api_key": api_key, "num": num_results}
            results = GoogleSearch(params).get_dict()
            if "error" in results:
                return json.dumps({"error": results["error"]})
            break
        except Exception as e:
            if attempt == 2:
                return json.dumps({"error": str(e)})
            time.sleep(2 ** attempt)

    # 3. Timestamp every result (the PDF asks for this)
    accessed = datetime.now(timezone.utc).isoformat()
    items = [
        {"title": r.get("title"), "snippet": r.get("snippet"),
         "link": r.get("link"), "accessed_at": accessed}
        for r in results.get("organic_results", [])[:num_results]
    ]
    data = {"query": query, "accessed_at": accessed,
            "results": items, "from_cache": False}
    cache_file.write_text(json.dumps(data, indent=2))
    print(f"[serpapi] {query} -> {len(items)} results")
    return json.dumps(data)


if __name__ == "__main__":
    mcp.run(transport="streamable-http")