import glob
import os
import shutil
import requests

DEVTO_API_KEY = os.environ["DEVTO_API_KEY"]
QUEUE_DIR = "queue"
POSTS_DIR = "posts"


def get_next_queued_article() -> str | None:
    files = sorted(glob.glob(os.path.join(QUEUE_DIR, "*.md")))
    return files[0] if files else None


def parse_markdown_article(filepath: str) -> tuple[str, str]:
    with open(filepath, "r", encoding="utf-8") as f:
        markdown_text = f.read().strip()

    lines = markdown_text.splitlines()
    if lines and lines[0].startswith("#"):
        title = lines[0].lstrip("# ").strip()
        # Remove duplicate H1 from body since Dev.to renders the title field separately
        body = "\n".join(lines[1:]).strip()
    else:
        title = os.path.splitext(os.path.basename(filepath))[0].replace("-", " ")
        body = markdown_text

    return title, body


def publish_to_devto(title: str, body_markdown: str) -> str:
    headers = {
        "api-key": DEVTO_API_KEY,
        "Content-Type": "application/json",
    }
    payload = {
        "article": {
            "title": title,
            "published": True,
            "body_markdown": body_markdown,
            "tags": ["ai", "programming", "mcp", "architecture"],
        }
    }

    res = requests.post("https://dev.to/api/articles", json=payload, headers=headers, timeout=30)
    res.raise_for_status()
    article_url = res.json()["url"]
    print(f"Published live: {article_url}")
    return article_url


def main():
    next_file = get_next_queued_article()
    if not next_file:
        print("No queued articles found in queue/. Nothing to publish.")
        return

    title, body = parse_markdown_article(next_file)
    publish_to_devto(title, body)

    os.makedirs(POSTS_DIR, exist_ok=True)
    dest = os.path.join(POSTS_DIR, os.path.basename(next_file))
    shutil.move(next_file, dest)
    print(f"Moved {next_file} -> {dest}")


if __name__ == "__main__":
    main()
