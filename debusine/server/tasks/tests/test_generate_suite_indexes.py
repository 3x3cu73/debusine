# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for the task to generate indexes for a suite."""

import datetime as dt
import hashlib
import lzma
from pathlib import PurePath
from textwrap import dedent
from typing import Any

from django_pglocks import advisory_lock

import debusine.worker.tags as wtags
from debusine.artifacts.models import CollectionCategory
from debusine.db.locks import LockError, LockType
from debusine.db.models import (
    Artifact,
    Collection,
    CollectionItem,
    File,
    WorkRequest,
)
from debusine.db.playground import scenarios
from debusine.server.tasks import GenerateSuiteIndexes
from debusine.server.tasks.generate_suite_indexes import IndexInfo
from debusine.server.tasks.models import (
    GenerateSuiteIndexesData,
    GenerateSuiteIndexesDynamicData,
)
from debusine.tasks import TaskConfigError
from debusine.tasks.models import LookupSingle, WorkerType
from debusine.test.django import TestCase


class GenerateSuiteIndexesTests(TestCase):
    """Tests for :py:class:`GenerateSuiteIndexes`."""

    SAMPLE_TASK_DATA = {
        "suite_collection": f"bookworm@{CollectionCategory.SUITE}",
        "generate_at": dt.datetime.now(dt.UTC),
    }

    def create_suite_collection(
        self, name: str, data: dict[str, Any] | None = None
    ) -> Collection:
        """Create a `debian:suite` collection."""
        return self.playground.create_collection(
            name=name, category=CollectionCategory.SUITE, data=data
        )

    def create_work_request(
        self,
        *,
        suite_collection: LookupSingle,
        generate_at: dt.datetime | None = None,
        assign_new_worker: bool = True,
    ) -> WorkRequest:
        """Create a :py:class:`GenerateSuiteIndexes` work request."""
        if generate_at is None:
            generate_at = dt.datetime.now(dt.UTC)
        work_request = self.playground.create_server_task(
            task_name="generatesuiteindexes",
            task_data=GenerateSuiteIndexesData(
                suite_collection=suite_collection, generate_at=generate_at
            ),
        )
        if assign_new_worker:
            work_request.assign_worker(
                self.playground.create_worker(worker_type=WorkerType.CELERY)
            )
        return work_request

    def create_task(
        self,
        *,
        suite_collection: LookupSingle,
        generate_at: dt.datetime | None = None,
        assign_new_worker: bool = True,
    ) -> GenerateSuiteIndexes:
        """Create an instance of the :py:class:`GenerateSuiteIndexes` task."""
        work_request = self.create_work_request(
            suite_collection=suite_collection,
            generate_at=generate_at,
            assign_new_worker=assign_new_worker,
        )
        task = work_request.get_task()
        assert isinstance(task, GenerateSuiteIndexes)
        return task

    def test_compute_system_required_tags(self) -> None:
        self.create_suite_collection("bookworm")
        suite_collection = f"bookworm@{CollectionCategory.SUITE}"
        task = self.create_task(
            suite_collection=suite_collection, assign_new_worker=False
        )
        self.assertCountEqual(
            task.compute_system_required_tags(),
            [
                wtags.TASK_PREFIX + "server:generatesuiteindexes:version:1",
                wtags.WORKER_TYPE_CELERY,
            ],
        )

    def test_compute_dynamic_data(self) -> None:
        """Dynamic data receives relevant artifact IDs."""
        collection = self.create_suite_collection("bookworm")
        suite_collection = f"bookworm@{CollectionCategory.SUITE}"
        work_request = self.create_work_request(
            suite_collection=suite_collection, assign_new_worker=False
        )
        work_request.configure_for_worker(
            self.playground.create_worker(worker_type=WorkerType.CELERY)
        )
        self.assertEqual(
            work_request.dynamic_task_data,
            GenerateSuiteIndexesDynamicData(
                suite_collection_id=collection.pk
            ).model_dump(exclude_unset=True),
        )

    def test_get_input_artifacts_ids(self) -> None:
        """``get_input_artifacts_ids`` returns the empty list."""
        self.create_suite_collection("bookworm")
        suite_collection = f"bookworm@{CollectionCategory.SUITE}"
        task = self.create_task(suite_collection=suite_collection)
        self.assertEqual(task.get_input_artifacts_ids(), [])

    def test_suite(self) -> None:
        """``suite`` returns the requested suite collection."""
        bookworm = self.create_suite_collection("bookworm")
        suite_collection = f"bookworm@{CollectionCategory.SUITE}"
        task = self.create_task(suite_collection=suite_collection)
        self.assertEqual(task.suite, bookworm)

    def test_components(self) -> None:
        """``components`` returns the configured components."""
        self.create_suite_collection(
            "bookworm", data={"components": ["main", "contrib"]}
        )
        suite_collection = f"bookworm@{CollectionCategory.SUITE}"
        task = self.create_task(suite_collection=suite_collection)
        self.assertEqual(task.components, ["main", "contrib"])

    def test_components_unset(self) -> None:
        """``components`` raises exception: components not configured."""
        self.create_suite_collection("bookworm")
        suite_collection = f"bookworm@{CollectionCategory.SUITE}"
        task = self.create_task(suite_collection=suite_collection)
        with self.assertRaisesRegex(
            TaskConfigError,
            f"Collection '{suite_collection}' has no 'components' "
            f"configuration",
        ):
            task.components

    def test_components_not_list(self) -> None:
        """``components`` raises exception: components not a list."""
        self.create_suite_collection(
            "bookworm", data={"components": "not-a-list"}
        )
        suite_collection = f"bookworm@{CollectionCategory.SUITE}"
        task = self.create_task(suite_collection=suite_collection)
        with self.assertRaisesRegex(
            TaskConfigError, "Expected 'components' as a list; got 'not-a-list'"
        ):
            task.components

    def test_architectures(self) -> None:
        """``architectures`` returns the configured architectures."""
        self.create_suite_collection(
            "bookworm", data={"architectures": ["amd64", "i386"]}
        )
        suite_collection = f"bookworm@{CollectionCategory.SUITE}"
        task = self.create_task(suite_collection=suite_collection)
        self.assertEqual(task.architectures, ["amd64", "i386"])

    def test_architectures_unset(self) -> None:
        """``architectures`` raises exception: architectures not configured."""
        self.create_suite_collection("bookworm")
        suite_collection = f"bookworm@{CollectionCategory.SUITE}"
        task = self.create_task(suite_collection=suite_collection)
        with self.assertRaisesRegex(
            TaskConfigError,
            f"Collection '{suite_collection}' has no 'architectures' "
            f"configuration",
        ):
            task.architectures

    def test_architectures_not_list(self) -> None:
        """``architectures`` raises exception: architectures not a list."""
        self.create_suite_collection(
            "bookworm", data={"architectures": "not-a-list"}
        )
        suite_collection = f"bookworm@{CollectionCategory.SUITE}"
        task = self.create_task(suite_collection=suite_collection)
        with self.assertRaisesRegex(
            TaskConfigError,
            "Expected 'architectures' as a list; got 'not-a-list'",
        ):
            task.architectures

    def test_generate_sources(self) -> None:
        """``generate_sources`` generates a ``Sources`` file."""
        scenario = scenarios.UIPlayground(set_current=True)
        self.playground.build_scenario(scenario, set_current=True)
        suite_collection = f"play_bookworm@{CollectionCategory.SUITE}"
        task = self.create_task(suite_collection=suite_collection)
        temp_path = self.create_temporary_directory()

        task.generate_sources(temp_path=temp_path, component="main")

        dpkg = task.suite.manager.lookup("source:dpkg")
        assert dpkg is not None
        assert dpkg.artifact is not None
        dpkg_dsc = dpkg.artifact.fileinartifact_set.get(
            path="dpkg_1.21.22.dsc"
        ).file
        dpkg_orig = dpkg.artifact.fileinartifact_set.get(
            path="dpkg_1.21.22.tar.gz"
        ).file
        hello = task.suite.manager.lookup("source:hello")
        assert hello is not None
        assert hello.artifact is not None
        hello_dsc = hello.artifact.fileinartifact_set.get(
            path="hello_1.0-1.dsc"
        ).file
        hello_debian = hello.artifact.fileinartifact_set.get(
            path="hello_1.0-1.debian.tar.xz"
        ).file
        hello_orig = hello.artifact.fileinartifact_set.get(
            path="hello_1.0.orig.tar.gz"
        ).file
        expected_sources = dedent(
            f"""\
            Package: dpkg
            Binary: dpkg, dpkg-doc, libdpkg-perl
            Version: 1.21.22
            Maintainer: Example Maintainer <example@example.org>
            Architecture: any
            Standards-Version: 4.3.0
            Format: 3.0 (quilt)
            Checksums-Sha256:
             {dpkg_dsc.sha256.hex()} {dpkg_dsc.size} dpkg_1.21.22.dsc
             {dpkg_orig.sha256.hex()} {dpkg_orig.size} dpkg_1.21.22.tar.gz
            Homepage: http://www.gnu.org/software/dpkg/
            Package-List:{" "}
             dpkg deb devel optional arch=any
             dpkg-doc deb devel optional arch=any
             libdpkg-perl deb devel optional arch=any
            Directory: pool/main/d/dpkg
            Priority: source
            Section: devel

            Package: hello
            Binary: hello
            Version: 1.0-1
            Maintainer: Example Maintainer <example@example.org>
            Architecture: any
            Standards-Version: 4.3.0
            Format: 3.0 (quilt)
            Checksums-Sha256:
             {hello_debian.sha256.hex()} {hello_debian.size} hello_1.0-1.debian.tar.xz
             {hello_dsc.sha256.hex()} {hello_dsc.size} hello_1.0-1.dsc
             {hello_orig.sha256.hex()} {hello_orig.size} hello_1.0.orig.tar.gz
            Homepage: http://www.gnu.org/software/hello/
            Package-List:{" "}
             hello deb devel optional arch=any
            Directory: pool/main/h/hello
            Priority: source
            Section: devel

            """  # noqa: E501
        )

        self.assertIsNone(
            task.suite.manager.lookup("index:main/source/Sources")
        )
        sources_xz_item = task.suite.manager.lookup(
            "index:main/source/Sources.xz"
        )
        assert sources_xz_item is not None
        self.assertEqual(sources_xz_item.created_at, task.data.generate_at)
        assert sources_xz_item.artifact is not None
        sources_xz_file = sources_xz_item.artifact.files.get()
        file_backend = scenario.scope.download_file_backend(sources_xz_file)
        with file_backend.get_stream(sources_xz_file) as compressed:
            got_sources = lzma.decompress(compressed.read())
            self.assertEqual(got_sources.decode(), expected_sources)
        self.assertEqual(
            task.index_info,
            {
                PurePath("main", "source", "Sources"): IndexInfo(
                    size=len(got_sources),
                    sha256=hashlib.sha256(got_sources).hexdigest(),
                ),
                PurePath("main", "source", "Sources.xz"): IndexInfo(
                    size=sources_xz_file.size,
                    sha256=sources_xz_file.sha256.hex(),
                    artifact=sources_xz_item.artifact,
                ),
            },
        )

    def test_generate_packages(self) -> None:
        """``generate_packages`` generates a ``Packages`` file."""
        scenario = scenarios.UIPlayground(set_current=True)
        self.playground.build_scenario(scenario, set_current=True)
        suite_collection = f"play_bookworm@{CollectionCategory.SUITE}"
        task = self.create_task(suite_collection=suite_collection)
        temp_path = self.create_temporary_directory()

        task.generate_packages(
            temp_path=temp_path, component="main", architecture="amd64"
        )

        dpkg_amd64 = task.suite.manager.lookup("binary:dpkg_amd64")
        assert dpkg_amd64 is not None
        assert dpkg_amd64.artifact is not None
        dpkg_amd64_deb = dpkg_amd64.artifact.fileinartifact_set.get(
            path="dpkg_1.21.22_amd64.deb"
        ).file
        hello_amd64 = task.suite.manager.lookup("binary:hello_amd64")
        assert hello_amd64 is not None
        assert hello_amd64.artifact is not None
        hello_amd64_deb = hello_amd64.artifact.fileinartifact_set.get(
            path="hello_1.0-1_amd64.deb"
        ).file
        expected_packages = dedent(
            f"""\
            Package: dpkg
            Version: 1.21.22
            Maintainer: Example Maintainer <example@example.org>
            Architecture: amd64
            Description: Example description
            Section: devel
            Priority: optional
            Filename: pool/main/d/dpkg/dpkg_1.21.22_amd64.deb
            Size: {dpkg_amd64_deb.size}
            SHA256: {dpkg_amd64_deb.sha256.hex()}

            Package: hello
            Version: 1.0-1
            Maintainer: Example Maintainer <example@example.org>
            Architecture: amd64
            Description: Example description
            Section: devel
            Priority: optional
            Filename: pool/main/h/hello/hello_1.0-1_amd64.deb
            Size: {hello_amd64_deb.size}
            SHA256: {hello_amd64_deb.sha256.hex()}

            """
        )

        self.assertIsNone(
            task.suite.manager.lookup("index:main/binary-amd64/Packages")
        )
        packages_xz_item = task.suite.manager.lookup(
            "index:main/binary-amd64/Packages.xz"
        )
        assert packages_xz_item is not None
        self.assertEqual(packages_xz_item.created_at, task.data.generate_at)
        assert packages_xz_item.artifact is not None
        packages_xz_file = packages_xz_item.artifact.files.get()
        file_backend = scenario.scope.download_file_backend(packages_xz_file)
        with file_backend.get_stream(packages_xz_file) as compressed:
            got_packages = lzma.decompress(compressed.read())
            self.assertEqual(got_packages.decode(), expected_packages)
        self.assertEqual(
            task.index_info,
            {
                PurePath("main", "binary-amd64", "Packages"): IndexInfo(
                    size=len(got_packages),
                    sha256=hashlib.sha256(got_packages).hexdigest(),
                ),
                PurePath("main", "binary-amd64", "Packages.xz"): IndexInfo(
                    size=packages_xz_file.size,
                    sha256=packages_xz_file.sha256.hex(),
                    artifact=packages_xz_item.artifact,
                ),
            },
        )

    def test_generate_packages_duplicate_architecture_all(self) -> None:
        """The ``duplicate_architecture_all`` flag works."""
        scenario = scenarios.UIPlayground(set_current=True)
        self.playground.build_scenario(scenario, set_current=True)
        scenario.suite.data["duplicate_architecture_all"] = True
        scenario.suite.save()
        suite_collection = f"play_bookworm@{CollectionCategory.SUITE}"
        task = self.create_task(suite_collection=suite_collection)
        temp_path = self.create_temporary_directory()

        task.generate_packages(
            temp_path=temp_path, component="main", architecture="amd64"
        )

        debs: dict[str, File] = {}
        for pkg in (
            "dpkg_amd64",
            "dpkg-doc_all",
            "libdpkg-perl_all",
            "hello_amd64",
        ):
            item = task.suite.manager.lookup(f"binary:{pkg}")
            assert item is not None
            assert item.artifact is not None
            debs[pkg] = item.artifact.fileinartifact_set.get().file

        expected_packages = dedent(
            f"""\
            Package: dpkg
            Version: 1.21.22
            Maintainer: Example Maintainer <example@example.org>
            Architecture: amd64
            Description: Example description
            Section: devel
            Priority: optional
            Filename: pool/main/d/dpkg/dpkg_1.21.22_amd64.deb
            Size: {debs["dpkg_amd64"].size}
            SHA256: {debs["dpkg_amd64"].sha256.hex()}

            Package: dpkg-doc
            Source: dpkg
            Version: 1.21.22
            Maintainer: Example Maintainer <example@example.org>
            Architecture: all
            Description: Example description
            Section: devel
            Priority: optional
            Filename: pool/main/d/dpkg/dpkg-doc_1.21.22_all.deb
            Size: {debs["dpkg-doc_all"].size}
            SHA256: {debs["dpkg-doc_all"].sha256.hex()}

            Package: libdpkg-perl
            Source: dpkg
            Version: 1.21.22
            Maintainer: Example Maintainer <example@example.org>
            Architecture: all
            Description: Example description
            Section: devel
            Priority: optional
            Filename: pool/main/d/dpkg/libdpkg-perl_1.21.22_all.deb
            Size: {debs["libdpkg-perl_all"].size}
            SHA256: {debs["libdpkg-perl_all"].sha256.hex()}

            Package: hello
            Version: 1.0-1
            Maintainer: Example Maintainer <example@example.org>
            Architecture: amd64
            Description: Example description
            Section: devel
            Priority: optional
            Filename: pool/main/h/hello/hello_1.0-1_amd64.deb
            Size: {debs["hello_amd64"].size}
            SHA256: {debs["hello_amd64"].sha256.hex()}

            """
        )

        self.assertIsNone(
            task.suite.manager.lookup("index:main/binary-amd64/Packages")
        )
        packages_xz_item = task.suite.manager.lookup(
            "index:main/binary-amd64/Packages.xz"
        )
        assert packages_xz_item is not None
        assert packages_xz_item.artifact is not None
        packages_xz_file = packages_xz_item.artifact.files.get()
        file_backend = scenario.scope.download_file_backend(packages_xz_file)
        with file_backend.get_stream(packages_xz_file) as compressed:
            got_packages = lzma.decompress(compressed.read())
            self.assertEqual(got_packages.decode(), expected_packages)
        self.assertEqual(
            task.index_info,
            {
                PurePath("main", "binary-amd64", "Packages"): IndexInfo(
                    size=len(got_packages),
                    sha256=hashlib.sha256(got_packages).hexdigest(),
                ),
                PurePath("main", "binary-amd64", "Packages.xz"): IndexInfo(
                    size=packages_xz_file.size,
                    sha256=packages_xz_file.sha256.hex(),
                    artifact=packages_xz_item.artifact,
                ),
            },
        )

    def test_generate_release(self) -> None:
        """``generate_release`` generates a ``Release`` file."""
        scenario = scenarios.UIPlayground(set_current=True)
        self.playground.build_scenario(scenario, set_current=True)
        suite_collection = f"play_bookworm@{CollectionCategory.SUITE}"
        task = self.create_task(suite_collection=suite_collection)
        temp_path = self.create_temporary_directory()
        sources_xz_artifact = self.playground.create_repository_index(
            "Sources.xz"
        )
        sources_xz = sources_xz_artifact.files.get()
        packages_xz_artifact = self.playground.create_repository_index(
            "Packages.xz"
        )
        packages_xz = packages_xz_artifact.files.get()
        task.index_info = {
            PurePath("main", "source", "Sources"): IndexInfo(
                size=1, sha256="sources-sha256"
            ),
            PurePath("main", "source", "Sources.xz"): IndexInfo(
                size=sources_xz.size,
                sha256=sources_xz.sha256.hex(),
                artifact=sources_xz_artifact,
            ),
            PurePath("main", "binary-amd64", "Packages"): IndexInfo(
                size=2, sha256="packages-sha256"
            ),
            PurePath("main", "binary-amd64", "Packages.xz"): IndexInfo(
                size=packages_xz.size,
                sha256=packages_xz.sha256.hex(),
                artifact=packages_xz_artifact,
            ),
        }

        task.generate_release(temp_path=temp_path)

        expected_date = task.data.generate_at.strftime(
            "%a, %d %b %Y %H:%M:%S UTC"
        )
        expected_release = dedent(
            f"""\
            Suite: stable
            Codename: bookworm
            Date: {expected_date}
            Acquire-By-Hash: yes
            Architectures: {" ".join(task.architectures)}
            Components: {" ".join(task.components)}
            SHA256:
             packages-sha256 {2:16} main/binary-amd64/Packages
             {packages_xz.sha256.hex()} {packages_xz.size:16} main/binary-amd64/Packages.xz
             sources-sha256 {1:16} main/source/Sources
             {sources_xz.sha256.hex()} {sources_xz.size:16} main/source/Sources.xz
            """  # noqa: E501
        )

        release_item = task.suite.manager.lookup("index:Release")
        assert release_item is not None
        self.assertEqual(release_item.created_at, task.data.generate_at)
        assert release_item.artifact is not None
        self.assertEqual(
            release_item.artifact.fileinartifact_set.get().content_type,
            "text/plain; charset=utf-8",
        )
        release_file = release_item.artifact.files.get()
        file_backend = scenario.scope.download_file_backend(release_file)
        with file_backend.get_stream(release_file) as f:
            got_release = f.read().decode()
            self.assertEqual(got_release, expected_release)
        self.assertQuerySetEqual(
            Artifact.objects.filter(
                targeted_by__artifact=release_item.artifact
            ),
            [sources_xz_artifact, packages_xz_artifact],
            ordered=False,
        )

    def test_generate_release_field_ordering(self) -> None:
        """``generate_release`` orders ``Release`` fields appropriately."""
        scenario = scenarios.UIPlayground(set_current=True)
        self.playground.build_scenario(scenario, set_current=True)
        scenario.suite.data["release_fields"].update(
            {
                "Version": "12.0",
                "NotAutomatic": True,
                "ButAutomaticUpgrades": False,
                "Acquire-By-Hash": "yes",
                "Custom-Field": "foo",
            }
        )
        scenario.suite.data["duplicate_architecture_all"] = True
        scenario.suite.save()
        suite_collection = f"play_bookworm@{CollectionCategory.SUITE}"
        task = self.create_task(suite_collection=suite_collection)
        temp_path = self.create_temporary_directory()
        sources_xz_artifact = self.playground.create_repository_index(
            "Sources.xz"
        )
        sources_xz = sources_xz_artifact.files.get()
        task.index_info = {
            PurePath("main", "source", "Sources"): IndexInfo(
                size=1, sha256="sources-sha256"
            ),
            PurePath("main", "source", "Sources.xz"): IndexInfo(
                size=sources_xz.size,
                sha256=sources_xz.sha256.hex(),
                artifact=sources_xz_artifact,
            ),
        }

        task.generate_release(temp_path=temp_path)

        expected_date = task.data.generate_at.strftime(
            "%a, %d %b %Y %H:%M:%S UTC"
        )
        expected_release = dedent(
            f"""\
            Suite: stable
            Version: 12.0
            Codename: bookworm
            Date: {expected_date}
            NotAutomatic: yes
            Acquire-By-Hash: yes
            No-Support-for-Architecture-all: Packages
            Architectures: {" ".join(task.architectures)}
            Components: {" ".join(task.components)}
            Custom-Field: foo
            SHA256:
             sources-sha256 {1:16} main/source/Sources
             {sources_xz.sha256.hex()} {sources_xz.size:16} main/source/Sources.xz
            """  # noqa: E501
        )

        release_item = task.suite.manager.lookup("index:Release")
        assert release_item is not None
        assert release_item.artifact is not None
        release_file = release_item.artifact.files.get()
        file_backend = scenario.scope.download_file_backend(release_file)
        with file_backend.get_stream(release_file) as f:
            got_release = f.read().decode()
            self.assertEqual(got_release, expected_release)
        self.assertQuerySetEqual(
            Artifact.objects.filter(
                targeted_by__artifact=release_item.artifact
            ),
            [sources_xz_artifact],
        )

    def test_override_acquire_by_hash(self) -> None:
        """``generate_release`` lets ``Acquire-By-Hash: yes`` be overridden."""
        scenario = scenarios.UIPlayground(set_current=True)
        self.playground.build_scenario(scenario, set_current=True)
        scenario.suite.data["release_fields"]["Acquire-By-Hash"] = False
        scenario.suite.save()

        suite_collection = f"play_bookworm@{CollectionCategory.SUITE}"
        task = self.create_task(suite_collection=suite_collection)
        temp_path = self.create_temporary_directory()
        task.generate_release(temp_path=temp_path)

        release_item = task.suite.manager.lookup("index:Release")
        assert release_item is not None
        assert release_item.artifact is not None
        release_file = release_item.artifact.files.get()
        file_backend = scenario.scope.download_file_backend(release_file)
        with file_backend.get_stream(release_file) as f:
            got_release = f.read().decode()
            self.assertNotIn("Acquire-By-Hash:", got_release)

    def test_supersede_older_items(self) -> None:
        """Remove superseded old items before generating new ones."""
        bookworm = self.create_suite_collection("bookworm")
        suite_collection = f"bookworm@{CollectionCategory.SUITE}"
        trixie = self.create_suite_collection("trixie")
        dts = [
            dt.datetime(2025, month, 1, tzinfo=dt.UTC) for month in (1, 2, 3, 4)
        ]
        to_remove = [
            (bookworm, "index:main/source/Sources.xz"),
            (bookworm, "index:main/binary-amd64/Packages.xz"),
            (bookworm, "index:Release"),
        ]
        to_ignore = [
            (bookworm, "index:something-else"),
            (bookworm, "hello_1.0"),
            (trixie, "index:Release"),
        ]
        for collection, name in to_remove + to_ignore:
            for created_at in dts:
                # Even during test setup, we have to remove old items to
                # avoid constraint violations.
                collection.child_items.active().filter(
                    child_type=CollectionItem.Types.ARTIFACT, name=name
                ).update(
                    removed_by_user=self.playground.get_default_user(),
                    removed_at=created_at,
                )
                artifact, _ = self.playground.create_artifact()
                item = CollectionItem.objects.create_from_artifact(
                    artifact,
                    parent_collection=collection,
                    name=name,
                    data={},
                    created_by_user=self.playground.get_default_user(),
                )
                item.created_at = created_at
                item.save()

        task1 = self.create_task(
            suite_collection=suite_collection,
            generate_at=dt.datetime(2024, 12, 15, tzinfo=dt.UTC),
        )
        task1.supersede_older_items()

        expected_values: list[
            tuple[int, str, dt.datetime, dt.datetime | None]
        ] = []
        for collection, name in to_remove + to_ignore:
            expected_values += [
                (collection.id, name, dts[0], dts[1]),
                (collection.id, name, dts[1], dts[2]),
                (collection.id, name, dts[2], dts[3]),
                (collection.id, name, dts[3], None),
            ]
        self.assertQuerySetEqual(
            CollectionItem.objects.filter(
                parent_collection__in={bookworm, trixie}
            ).values_list(
                "parent_collection", "name", "created_at", "removed_at"
            ),
            expected_values,
            ordered=False,
        )

        task2 = self.create_task(
            suite_collection=suite_collection,
            generate_at=dt.datetime(2025, 3, 15, tzinfo=dt.UTC),
        )
        task2.supersede_older_items()

        expected_values = []
        for collection, name in to_remove:
            expected_values += [
                (collection.id, name, dts[0], dts[1]),
                (collection.id, name, dts[1], dts[2]),
                (collection.id, name, dts[2], task2.data.generate_at),
                (collection.id, name, dts[3], None),
            ]
        for collection, name in to_ignore:
            expected_values += [
                (collection.id, name, dts[0], dts[1]),
                (collection.id, name, dts[1], dts[2]),
                (collection.id, name, dts[2], dts[3]),
                (collection.id, name, dts[3], None),
            ]
        self.assertQuerySetEqual(
            CollectionItem.objects.filter(
                parent_collection__in={bookworm, trixie}
            ).values_list(
                "parent_collection", "name", "created_at", "removed_at"
            ),
            expected_values,
            ordered=False,
        )

        task3 = self.create_task(
            suite_collection=suite_collection,
            generate_at=dt.datetime(2025, 4, 15, tzinfo=dt.UTC),
        )
        task3.supersede_older_items()

        expected_values = []
        for collection, name in to_remove:
            expected_values += [
                (collection.id, name, dts[0], dts[1]),
                (collection.id, name, dts[1], dts[2]),
                (collection.id, name, dts[2], task2.data.generate_at),
                (collection.id, name, dts[3], task3.data.generate_at),
            ]
        for collection, name in to_ignore:
            expected_values += [
                (collection.id, name, dts[0], dts[1]),
                (collection.id, name, dts[1], dts[2]),
                (collection.id, name, dts[2], dts[3]),
                (collection.id, name, dts[3], None),
            ]
        self.assertQuerySetEqual(
            CollectionItem.objects.filter(
                parent_collection__in={bookworm, trixie}
            ).values_list(
                "parent_collection", "name", "created_at", "removed_at"
            ),
            expected_values,
            ordered=False,
        )

    def test_find_newer_item(self) -> None:
        """Find the next generation of index files."""
        bookworm = self.create_suite_collection("bookworm")
        suite_collection = f"bookworm@{CollectionCategory.SUITE}"
        trixie = self.create_suite_collection("trixie")
        dts = [
            dt.datetime(2025, month, 1, tzinfo=dt.UTC) for month in (1, 2, 3, 4)
        ]
        to_remove = [
            (bookworm, "index:main/source/Sources.xz"),
            (bookworm, "index:main/binary-amd64/Packages.xz"),
            (bookworm, "index:Release"),
        ]
        to_ignore = [
            (bookworm, "index:something-else"),
            (bookworm, "hello_1.0"),
            (trixie, "index:Release"),
        ]
        for collection, name in to_remove + to_ignore:
            for created_at in dts:
                # Even during test setup, we have to remove old items to
                # avoid constraint violations.
                collection.child_items.active().filter(
                    child_type=CollectionItem.Types.ARTIFACT, name=name
                ).update(
                    removed_by_user=self.playground.get_default_user(),
                    removed_at=created_at,
                )
                artifact, _ = self.playground.create_artifact()
                item = CollectionItem.objects.create_from_artifact(
                    artifact,
                    parent_collection=collection,
                    name=name,
                    data={},
                    created_by_user=self.playground.get_default_user(),
                )
                item.created_at = created_at
                item.save()

        for generate_at, expected_item in (
            (
                dt.datetime(2025, 2, 15, tzinfo=dt.UTC),
                bookworm.child_items.get(
                    name="index:main/source/Sources.xz", created_at=dts[2]
                ),
            ),
            (
                dt.datetime(2025, 3, 1, tzinfo=dt.UTC),
                bookworm.child_items.get(
                    name="index:main/source/Sources.xz", created_at=dts[3]
                ),
            ),
            (dt.datetime(2025, 4, 15, tzinfo=dt.UTC), None),
        ):
            with self.subTest(generate_at=generate_at.isoformat()):
                task = self.create_task(
                    suite_collection=suite_collection, generate_at=generate_at
                )
                self.assertEqual(task.find_newer_item(), expected_item)

    def test_execute(self) -> None:
        """Test end-to-end execution."""
        scenario = scenarios.UIPlayground(set_current=True)
        self.playground.build_scenario(scenario, set_current=True)
        suite_collection = f"play_bookworm@{CollectionCategory.SUITE}"
        dts = [
            dt.datetime(2025, month, 1, tzinfo=dt.UTC) for month in (1, 2, 3)
        ]
        older_release = self.playground.create_repository_index("Release")
        older_release_item = scenario.suite.manager.add_artifact(
            older_release,
            user=self.playground.get_default_user(),
            variables={"path": "Release"},
        )
        older_release_item.created_at = dts[0]
        older_release_item.removed_by_user = self.playground.get_default_user()
        older_release_item.removed_at = dts[2]
        older_release_item.save()
        newer_release = self.playground.create_repository_index("Release")
        newer_release_item = scenario.suite.manager.add_artifact(
            newer_release,
            user=self.playground.get_default_user(),
            variables={"path": "Release"},
        )
        newer_release_item.created_at = dts[2]
        newer_release_item.save()

        task = self.create_task(
            suite_collection=suite_collection, generate_at=dts[1]
        )

        # Pretend that a lock for another collection is held, to make sure
        # that such a lock doesn't interfere.
        with (
            self.separate_connection(
                non_conflicting_alias := "non-conflicting-lock"
            ),
            advisory_lock(
                (
                    LockType.GENERATE_SUITE_INDEXES,
                    (scenario.suite.id + 1) & (2**31 - 1),
                ),
                wait=False,
                using=non_conflicting_alias,
            ) as acquired,
        ):
            assert acquired
            self.assertEqual(task.execute(), WorkRequest.Results.SUCCESS)

        self.assertQuerySetEqual(
            scenario.suite.child_items.filter(
                name__startswith="index:"
            ).values_list("name", "created_at", "removed_at"),
            [
                (f"index:{component}/source/Sources.xz", dts[1], dts[2])
                for component in scenario.suite.data["components"]
            ]
            + [
                (
                    f"index:{component}/binary-{architecture}/Packages.xz",
                    dts[1],
                    dts[2],
                )
                for component in scenario.suite.data["components"]
                for architecture in scenario.suite.data["architectures"]
            ]
            + [
                ("index:Release", dts[0], dts[1]),
                ("index:Release", dts[1], dts[2]),
                ("index:Release", dts[2], None),
            ],
            ordered=False,
        )

    def test_execute_lock_error(self) -> None:
        """The task fails if its lock is already held."""
        bookworm = self.create_suite_collection("bookworm")
        suite_collection = f"bookworm@{CollectionCategory.SUITE}"
        task = self.create_task(suite_collection=suite_collection)

        with (
            self.separate_connection(conflicting_alias := "conflicting-lock"),
            advisory_lock(
                (
                    LockType.GENERATE_SUITE_INDEXES,
                    bookworm.id & (2**31 - 1),
                ),
                wait=False,
                using=conflicting_alias,
            ) as acquired,
            self.assertRaisesRegex(
                LockError,
                f"Another GenerateSuiteIndexes task for "
                f"{suite_collection} is already running",
            ),
        ):
            assert acquired
            task.execute()

    def test_get_label(self) -> None:
        """Test get_label."""
        self.create_suite_collection("bookworm")
        suite_collection = f"bookworm@{CollectionCategory.SUITE}"
        generate_at = dt.datetime(2025, 1, 1, tzinfo=dt.UTC)
        task = self.create_task(
            suite_collection=suite_collection, generate_at=generate_at
        )
        self.assertEqual(
            task.get_label(),
            f"generate indexes for {suite_collection} "
            f"at 2025-01-01 00:00:00+00:00",
        )
