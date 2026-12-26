from dataclasses import dataclass
from typing import Protocol

from .model import CategoryExpectation, DiscoveredFile, SearchShard


@dataclass(frozen=True)
class SearchPage:
    files: tuple[DiscoveredFile, ...]
    continuation: dict | None = None
    dense: bool = False


class DiscoverySource(Protocol):
    def search_page(self, shard: SearchShard, continuation: dict | None = None) -> SearchPage: ...

    def fetch_thumbnail(self, file: DiscoveredFile) -> bytes: ...

    def check_category(self, title: str) -> CategoryExpectation: ...


class DiscoveryRepository(Protocol):
    def create_collection(self, collection_id: str, name: str, query_spec: dict) -> None: ...

    def save_checkpoint(self, collection_id: str, shard: SearchShard, continuation: dict | None, status: str) -> None: ...

    def pending_checkpoints(self, collection_id: str) -> list[tuple[SearchShard, dict | None]]: ...

    def upsert_file(self, collection_id: str, file: DiscoveredFile, thumb_path: str | None,
                    privacy_route: str, security_status: str) -> list: ...

    def collection_files(self, collection_id: str) -> list[DiscoveredFile]: ...

    def record_category_expectation(self, expectation: CategoryExpectation) -> None: ...

    def update_coverage(self, collection_id: str, limitations: tuple[str, ...]) -> None: ...
