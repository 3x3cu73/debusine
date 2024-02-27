# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Image handling for executor backends."""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from shutil import rmtree
from typing import Optional

from fasteners import InterProcessLock  # type: ignore

from debusine.client.debusine import Debusine
from debusine.client.models import ArtifactResponse

CACHE_SIZE = 10

log = logging.getLogger(__name__)
_variants = {}


class ImageCache:
    """
    Download image artifacts to a local cache.

    Processed versions of an image are stored as separate variants.
    """

    image_cache_path: Path = Path.home() / "system-images"
    image_category: str
    image_variant: Optional[str] = None

    def __init__(self, debusine_api: Debusine, image_category: str):
        """
        Instantiate an ImageCache.

        :param debusine_api: object to use the debusine client API
        :param image_category: artifact category of supported images
        """
        self.debusine_api = debusine_api
        self.image_category = image_category

    def __init_subclass__(cls, **kwargs):
        """Register the variant in _variants."""
        super().__init_subclass__(**kwargs)
        if cls.image_variant:  # pragma: no cover
            _variants[cls.image_variant] = cls

    def cache_artifact_path(self, artifact_id: int) -> Path:
        """Return the path to the image cache pool for artifact_id."""
        return self.image_cache_path / str(artifact_id)

    def cache_artifact_image_path(
        self, artifact_id: int, filename: str, variant: Optional[str] = None
    ) -> Path:
        """Return the path to the cached image for filename, for variant."""
        cache_path = self.cache_artifact_path(artifact_id)
        if variant:
            cache_path = cache_path / "variants" / variant
        return cache_path / filename

    def image_artifact(self, artifact_id: int) -> ArtifactResponse:
        """Retrieve the Artifact for artifact_id."""
        r = self.debusine_api.artifact_get(artifact_id)
        if r.category != self.image_category:
            raise ValueError(f"Unexpected artifact type: {r.category}")
        return r

    def _image_lock(self, artifact_id: int):
        """Context Manager to hold a RW lock for working on a cached image."""
        cache_path = self.cache_artifact_path(artifact_id)
        cache_path.mkdir(exist_ok=True)
        return InterProcessLock(cache_path / ".lock")

    def process_downloaded_image(self, artifact: ArtifactResponse) -> None:
        """
        Handle any necessary post-download processing of the image.

        Locate the downloaded image using cache_artifact_image_path() and store
        it as a variant, if the result needs to be stored in the cache.

        This only needs to be done once, after the image is first downloaded.
        """
        pass

    def image_in_cache(self, artifact: ArtifactResponse) -> bool:
        """Return whether or not artifact is available in the local cache."""
        return self.cache_artifact_image_path(
            artifact.id, artifact.data["filename"]
        ).exists()

    def _download_image_artifact(
        self, artifact_id: int, filename: str, destination: Path
    ) -> None:
        """Atomically download filename from artifact to destination."""
        temp_path = destination.parent / (".download.tmp." + destination.name)
        temp_path.unlink(missing_ok=True)
        self.debusine_api.download_artifact_file(
            artifact_id, path_in_artifact=filename, destination=temp_path
        )
        temp_path.rename(destination)

    def download_image(self, artifact: ArtifactResponse) -> Path:
        """
        Make the image available locally.

        Fetch the image from artifact storage, if it isn't already available,
        and make it available locally.

        Return a path to the image or name, as appropriate for the backend.
        """
        self.image_cache_path.mkdir(exist_ok=True)

        filename = artifact.data["filename"]

        # Protect our image-cache directory structure
        if filename.startswith(".") or filename in ("usage.json", "variants"):
            raise ValueError("Image has an invalid filename")

        path = self.cache_artifact_image_path(artifact.id, filename)

        with self._image_lock(artifact.id):
            if not self.image_in_cache(artifact):
                if not path.exists():
                    self._download_image_artifact(artifact.id, filename, path)
                self.process_downloaded_image(artifact)
            self.record_image_use(artifact)
        self.clean_up_old_images()
        return path

    def record_image_use(self, artifact: ArtifactResponse) -> None:
        """
        Record the use of an image.

        Executed while the image lock is held.
        """
        record_file = self.cache_artifact_image_path(artifact.id, "usage.json")
        if record_file.exists():
            with record_file.open("r") as f:
                record = json.load(f)
        else:
            record = {
                "version": 1,
                "variants": [],
                "usage": [],
            }

        if self.image_variant:
            variants = set(record["variants"])
            variants.add(self.image_variant)
            record["variants"] = sorted(variants)

        record["usage"] = record["usage"][-9:]
        record["usage"].append(
            {
                "filename": artifact.data["filename"],
                "variant": self.image_variant,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )
        with record_file.open("w") as f:
            json.dump(record, f)

    @classmethod
    def clean_up_image(cls, artifact_id: int) -> None:
        """Remove images for cls.image_variant from the cache."""
        pass  # pragma: no cover

    def clean_up_old_images(self) -> None:
        """
        Purge old images from the cache.

        This implements simple LRU eviction, evicting all variants at once.
        """
        for artifact_id, variants in self._find_least_used_images():
            with self._image_lock(artifact_id):
                for variant in variants:
                    try:
                        _variants[variant].clean_up_image(artifact_id)
                    except Exception:
                        # Clean-up is in a critical code path, don't fail, just
                        # log errors. If the log gets corrupted, we'll attempt
                        # a full clean-up including variants that may not
                        # exist.
                        log.warning(
                            "Failed to clean up %i variant %s",
                            artifact_id,
                            variant,
                            exc_info=True,
                        )
                rmtree(self.cache_artifact_path(artifact_id))

    def _find_least_used_images(self) -> list[tuple[int, list[str]]]:
        """
        Find the least recently used images in the cache.

        Return a list of (artifact_id, [variants]) tuples.
        """
        last_used: dict[int, datetime] = {}
        variants: dict[int, list[str]] = {}
        unknown: list[int] = []

        for path in self.image_cache_path.iterdir():
            if not path.name.isdigit():
                continue
            artifact_id = int(path.name)
            with self._image_lock(artifact_id):
                record_file = path / "usage.json"
                if not record_file.exists():
                    log.warning("No usage log for artifact %i", artifact_id)
                    unknown.append(artifact_id)
                    continue
                with record_file.open("r") as f:
                    record = json.load(f)
                timestamp = record["usage"][-1]["timestamp"]
                last_used[artifact_id] = datetime.fromisoformat(timestamp)
                variants[artifact_id] = record["variants"]

        most_recently_used = sorted(
            last_used.items(), key=lambda item: item[1], reverse=True
        )

        least_recently_used = []

        for artifact_id, timestamp in most_recently_used[CACHE_SIZE:]:
            least_recently_used.append((artifact_id, variants[artifact_id]))

        for artifact_id in unknown:
            # Assume the worst
            least_recently_used.append((artifact_id, list(_variants.keys())))

        return least_recently_used
