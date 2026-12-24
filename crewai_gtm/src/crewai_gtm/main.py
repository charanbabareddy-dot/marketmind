"""
COMMAND LINE ENTRY POINT
Run with:  uv run run_flow
(The MCP server must already be running in another terminal.)
"""

from crewai_gtm.flow import run_flow

DEFAULT_BRIEF = (
    "Develop a go-to-market strategy for an AI-powered interview preparation platform "
    "for engineering students in India. Competitors: Scaler and Simplilearn. Research "
    "market size and trends, customer pain points, competitor pricing, features and "
    "marketing, and market gaps."
)


def run():
    print("\n=== Multi-Agent Market Research and GTM Planner (CrewAI) ===\n")
    brief = input("Enter your business brief (press Enter for the default):\n> ").strip()
    flow = run_flow(brief or DEFAULT_BRIEF, on_step=lambda s: print(f"\n>>> {s}\n"))

    m = flow.state.metrics
    print("\n=== RUN FINISHED ===")
    for key, value in m.items():
        print(f"{key}: {value}")
    print(f"\nAll files: {flow.state.run_dir}")


if __name__ == "__main__":
    run()
