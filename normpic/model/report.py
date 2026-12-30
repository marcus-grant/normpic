"""What a run did beyond the manifests it wrote."""

from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class RunReport:
    """Findings of one run, passed to the caller when it ends.

    leftover_links holds the sorted filenames of the leftover links that
    were removed, or that a normal run would remove.
    """

    leftover_links: List[str]
