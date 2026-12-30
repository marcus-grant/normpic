"""What a run did beyond the manifests it wrote."""

from dataclasses import dataclass, field
from typing import List


@dataclass(frozen=True)
class ClassPairing:
    """How many of the originals have a supplied file of one class."""

    rendition_class: str
    paired: int
    total: int


@dataclass(frozen=True)
class RunReport:
    """Findings of one run, passed to the caller when it ends.

    leftover_links holds "folder/filename" for the leftover links that were
    removed, or that a normal run would remove.
    pairings has one item for each rendition class of the run.
    """

    leftover_links: List[str]
    pairings: List[ClassPairing] = field(default_factory=list)
