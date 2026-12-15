import asyncio
import datetime
import os
import requests
from google.antigravity import Agent, LocalAgentConfig

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
DEVTO_API_KEY = os.environ["DEVTO_API_KEY"]


async def generate_article() -> tuple[str, str]:
    today = datetime.date.today().isoformat()
    config = LocalAgentConfig(
        vertex=False,
        api_key=GEMINI_API_KEY,
        system_instructions=(
            "You are a senior software engineer and technical writer. "
            "Write an original, practical technical article in clean Markdown. "
            "Start the first line with an H1 title (# Title). "
            "Include clear headings, concise explanations, and working code examples."
        ),
    )

    prompt = (
        f"Today's date is {today}. Write an in-depth, practical tutorial on a "
        "specific, non-generic topic in AI engineering, developer automation, or cloud architecture."
    )

    async with Agent(config) as agent:
        response = await agent.chat(prompt)
        markdown_text = (await response.text()).strip()

    lines = markdown_text.splitlines()
    title = lines[0].lstrip("# ").strip() if lines and lines[0].startswith("#") else f"Engineering Notes - {today}"
    # Remove duplicate H1 from body since Dev.to renders the title field separately
    body = "\n".join(lines[1:]).strip() if lines and lines[0].startswith("#") else markdown_text
    return title, body


def publish_to_devto(title: str, body_markdown: str) -> str:
    headers = {
        "api-key": DEVTO_API_KEY,
        "Content-Type": "application/json",
    }
    payload = {
        "article": {
            "title": title,
            "published": True,  # Set to False if you want drafts first
            "body_markdown": body_markdown,
            "tags": ["ai", "programming", "automation", "tutorial"],
        }
    }

    res = requests.post("https://dev.to/api/articles", json=payload, headers=headers, timeout=30)
    res.raise_for_status()
    article_url = res.json()["url"]
    print(f"Published live: {article_url}")
    return article_url


async def main():
    title, body = await generate_article()

    today = datetime.date.today().isoformat()
    os.makedirs("posts", exist_ok=True)
    with open(f"posts/{today}.md", "w", encoding="utf-8") as f:
        f.write(f"# {title}\n\n{body}\n")

    publish_to_devto(title, body)


if __name__ == "__main__":
    asyncio.run(main())
