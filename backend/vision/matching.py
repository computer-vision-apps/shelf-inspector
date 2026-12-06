"""Category matching by image embeddings: compare each product crop with a small labelled reference gallery.

Each embedding has unit length, so the dot product of two embeddings is their cosine similarity (1.0 means the
same direction, 0 means unrelated). A crop's score for a category is the mean of its `k` highest similarities to
that category's reference crops: averaging a few neighbours is less fragile than trusting the single closest one.
A product is a "possibly misplaced" candidate when its best category is not the planogram's expected category and
beats it by at least `margin`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from backend.vision.embedding import Embeddings


@dataclass(frozen=True)
class Gallery:
    embeddings: Embeddings  # (N, D), unit rows
    labels: list[str]  # category of each row

    @property
    def categories(self) -> list[str]:
        return sorted(set(self.labels))

    @classmethod
    def load(cls, path: Path) -> Gallery:
        with np.load(path, allow_pickle=False) as data:
            return cls(data["embeddings"].astype(np.float32), [str(label) for label in data["labels"]])

    def save(self, path: Path) -> None:
        np.savez_compressed(path, embeddings=self.embeddings.astype(np.float32), labels=np.asarray(self.labels))


def category_scores(crops: Embeddings, gallery: Gallery, k: int = 3) -> NDArray[np.float64]:
    """(crops, categories) mean of the top-k cosine similarities, categories in `gallery.categories` order."""
    similarity = crops.astype(np.float64) @ gallery.embeddings.T.astype(np.float64)
    labels = np.asarray(gallery.labels)
    columns = []
    for category in gallery.categories:
        block = similarity[:, labels == category]
        top = np.sort(block, axis=1)[:, -min(k, block.shape[1]):]
        columns.append(top.mean(axis=1))
    return np.stack(columns, axis=1) if columns else np.zeros((len(crops), 0))


@dataclass(frozen=True)
class Match:
    best: str
    best_score: float
    expected_score: float

    @property
    def margin(self) -> float:
        return self.best_score - self.expected_score


def match_categories(crops: Embeddings, gallery: Gallery, expected: list[str], k: int = 3) -> list[Match]:
    scores = category_scores(crops, gallery, k)
    categories = gallery.categories
    matches = []
    for row, wanted in zip(scores, expected, strict=True):
        best = int(np.argmax(row))
        expected_score = float(row[categories.index(wanted)]) if wanted in categories else float("nan")
        matches.append(Match(categories[best], float(row[best]), expected_score))
    return matches


def is_misplaced(found: Match, expected: str, margin: float) -> bool:
    return found.best != expected and not np.isnan(found.expected_score) and found.margin >= margin
