"""Post dataclass for representing a LinkedIn feed post."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Post:
    author: str
    author_url: str
    content: str
    likes: int
    timestamp_text: str
    post_url: str
    post_id: str = ""
    discovered_at: datetime = field(default_factory=datetime.now)

    def summary(self, max_len: int = 120) -> str:
        """Return a truncated summary of the post content."""
        text = self.content.replace("\n", " ").strip()
        if len(text) > max_len:
            return text[: max_len - 3] + "..."
        return text

    def __str__(self) -> str:
        return f"[{self.author}] ({self.likes} likes) {self.summary()}"
