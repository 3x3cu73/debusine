# Copyright 2019, 2021-2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for the workspace models."""
from typing import ClassVar

from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.db import IntegrityError, transaction
from django.test import override_settings

from debusine.artifacts.models import CollectionCategory
from debusine.db.context import ContextConsistencyError, context
from debusine.db.models import (
    Collection,
    FileInArtifact,
    FileInStore,
    FileStore,
    Group,
    Scope,
    Workspace,
    default_workspace,
)
from debusine.db.models.auth import User
from debusine.db.models.workspaces import WorkspaceChain, WorkspaceRole
from debusine.test.django import TestCase


class WorkspaceManagerTests(TestCase):
    """Tests for the WorkspaceManager class."""

    def test_create_on_default_scope(self) -> None:
        """Test create_on_default_scope uses default FileStore."""
        name = "nas-01"
        created = Workspace.objects.create_on_default_scope(name=name)
        created.refresh_from_db()
        self.assertEqual(created.name, name)
        self.assertEqual(created.scope.name, settings.DEBUSINE_DEFAULT_SCOPE)
        self.assertEqual(created.default_file_store, FileStore.default())

    @override_settings(DEBUSINE_DEFAULT_SCOPE="testscope")
    def test_create_on_different_default_scope(self) -> None:
        """Test create_on_default_scope uses default FileStore."""
        test_scope = Scope.objects.create(name="testscope")
        name = "nas-01"
        created = Workspace.objects.create_on_default_scope(name=name)
        created.refresh_from_db()
        self.assertEqual(created.name, name)
        self.assertEqual(created.scope, test_scope)
        self.assertEqual(created.default_file_store, FileStore.default())

    def test_get_roles_model(self) -> None:
        """Test the get_roles_model method."""
        self.assertIs(Workspace.objects.get_roles_model(), WorkspaceRole)


class WorkspaceTests(TestCase):
    """Tests for the Workspace class."""

    a: ClassVar[Workspace]
    b: ClassVar[Workspace]
    c: ClassVar[Workspace]
    d: ClassVar[Workspace]
    user: ClassVar[User]
    scope: ClassVar[Scope]

    @staticmethod
    def _get_collection(
        workspace: Workspace,
        name: str,
        category: CollectionCategory = CollectionCategory.SUITE,
        user: User | AnonymousUser | None = None,
    ) -> Collection:
        """Shortcut to lookup a collection from a workspace."""
        if user is None:
            user = AnonymousUser()
        return workspace.get_collection(name=name, category=category, user=user)

    @classmethod
    def setUpTestData(cls) -> None:
        """Set up common data for tests."""
        super().setUpTestData()
        cls.scope = cls.playground.default_scope
        cls.user = cls.playground.get_default_user()
        cls.a = cls.playground.create_workspace(name="a", public=True)
        cls.b = cls.playground.create_workspace(name="b", public=True)
        cls.c = cls.playground.create_workspace(name="c", public=True)
        cls.d = cls.playground.create_workspace(name="d", public=True)

    def assertInherits(
        self, child: Workspace, parents: list[Workspace]
    ) -> None:
        """Ensure inheritance chain matches."""
        chain = list(
            child.chain_parents.order_by("order").values_list(
                "child__name", "parent__name", "order"
            )
        )

        expected: list[tuple[str, str, int]] = []
        for idx, parent in enumerate(parents):
            expected.append((child.name, parent.name, idx))
        self.assertEqual(chain, expected)

    def assertGetCollectionEqual(
        self,
        workspace: Workspace,
        name: str,
        expected: Collection,
        *,
        category: CollectionCategory = CollectionCategory.SUITE,
        user: User | None = None,
    ) -> None:
        """Check that collection lookup yields the given result."""
        self.assertEqual(
            self._get_collection(
                workspace, name=name, category=category, user=user
            ),
            expected,
        )

    def assertGetCollectionFails(
        self,
        workspace: Workspace,
        name: str,
        *,
        category: CollectionCategory = CollectionCategory.SUITE,
        user: User | None = None,
    ) -> None:
        """Check that collection lookup fails."""
        with self.assertRaises(Collection.DoesNotExist):
            self._get_collection(
                workspace, name=name, category=category, user=user
            )

    def test_default_values_fields(self) -> None:
        """Test basic behavior."""
        name = "test"
        workspace = Workspace(
            name=name,
            default_file_store=FileStore.default(),
            scope=self.scope,
        )

        self.assertEqual(workspace.name, name)
        self.assertFalse(workspace.public)

        workspace.clean_fields()
        workspace.save()

    def test_scoping(self) -> None:
        """Test scoping."""
        kwargs = {
            "default_file_store": self.playground.get_default_file_store()
        }
        scope1 = self.playground.get_or_create_scope("scope1")
        scope2 = self.playground.get_or_create_scope("scope2")
        Workspace.objects.create(name="test", scope=scope1, **kwargs)
        Workspace.objects.create(name="test", scope=scope2, **kwargs)
        with (
            transaction.atomic(),
            self.assertRaisesRegex(
                IntegrityError,
                # Only match constraint name to support non-english locales
                # "duplicate key value violates unique constraint"
                "db_workspace_unique_scope_name",
            ),
        ):
            Workspace.objects.create(name="test", scope=scope1, **kwargs)

    def test_is_file_in_workspace_default_file_store(self) -> None:
        """
        Test is_file_in_workspace return the correct value.

        The file is added in the default FileStore.
        """
        fileobj = self.create_file()
        workspace = default_workspace()
        self.assertFalse(workspace.is_file_in_workspace(fileobj))

        # Add file in store
        FileInStore.objects.create(
            file=fileobj, store=workspace.default_file_store
        )

        self.assertFalse(workspace.is_file_in_workspace(fileobj))

        # Add file to an artifact in another workspace
        other_workspace = self.playground.create_workspace(name="other")
        other_artifact, _ = self.create_artifact(workspace=other_workspace)
        FileInArtifact.objects.create(
            artifact=other_artifact, path="test", file=fileobj
        )

        self.assertFalse(workspace.is_file_in_workspace(fileobj))

        # Add different but complete file to an artifact in this workspace
        artifact, _ = self.create_artifact(workspace=workspace)
        FileInArtifact.objects.create(
            artifact=artifact,
            path="other",
            file=self.create_file(b"other"),
            complete=True,
        )

        self.assertFalse(workspace.is_file_in_workspace(fileobj))

        # Add incomplete file to an artifact in this workspace
        file_in_artifact = FileInArtifact.objects.create(
            artifact=artifact, path="test", file=fileobj, complete=False
        )

        self.assertFalse(workspace.is_file_in_workspace(fileobj))

        # Mark the previous file as complete
        file_in_artifact.complete = True
        file_in_artifact.save()

        self.assertTrue(workspace.is_file_in_workspace(fileobj))

    def test_is_file_in_workspace_other_file_stores(self) -> None:
        """
        Test is_file_in_workspace return the correct value.

        The file is added in a FileStore that is the non-default.
        """
        fileobj = self.create_file()
        workspace = default_workspace()
        self.assertFalse(workspace.is_file_in_workspace(fileobj))

        # Add file in a store which is not the default one
        store = FileStore.objects.create(
            name="nas-01", backend=FileStore.BackendChoices.LOCAL
        )
        workspace.other_file_stores.add(store)
        workspace.refresh_from_db()

        # Add file in the store
        FileInStore.objects.create(file=fileobj, store=store)

        # Add file to an artifact in this workspace
        artifact, _ = self.create_artifact(workspace=workspace)
        FileInArtifact.objects.create(
            artifact=artifact, path="test", file=fileobj, complete=True
        )

        self.assertTrue(workspace.is_file_in_workspace(fileobj))

    def test_str(self) -> None:
        """Test __str__ method."""
        workspace = Workspace(name="test", scope=self.scope)

        self.assertEqual(workspace.__str__(), "debusine/test")

    def test_workspacechain_str(self) -> None:
        """Test WorkspaceChain.__str__ method."""
        chain = WorkspaceChain(parent=self.a, child=self.b, order=5)
        self.assertEqual(chain.__str__(), "5:b→a")

    def test_set_inheritance(self) -> None:
        """Test set_inheritance method."""
        a, b, c = self.a, self.b, self.c

        a.set_inheritance([b])
        self.assertInherits(a, [b])
        self.assertInherits(b, [])
        self.assertInherits(c, [])

        a.set_inheritance([b, c])
        self.assertInherits(a, [b, c])
        self.assertInherits(b, [])
        self.assertInherits(c, [])

        a.set_inheritance([c, b])
        self.assertInherits(a, [c, b])
        self.assertInherits(b, [])
        self.assertInherits(c, [])

        c.set_inheritance([a])
        self.assertInherits(a, [c, b])
        self.assertInherits(b, [])
        self.assertInherits(c, [a])

        a.set_inheritance([])
        self.assertInherits(a, [])
        self.assertInherits(b, [])
        self.assertInherits(c, [a])

        with self.assertRaisesRegex(
            ValueError, r"duplicate workspace 'b' in inheritance chain"
        ):
            a.set_inheritance([b, b, c])

    def test_collection_lookup(self) -> None:
        """Test collection lookup."""
        a, b, c = self.a, self.b, self.c

        a1 = self.playground.create_collection(
            name="a", category=CollectionCategory.SUITE, workspace=a
        )

        # Lookup locally
        self.assertEqual(self._get_collection(a, "a"), a1)
        self.assertGetCollectionFails(b, "a")
        self.assertGetCollectionFails(c, "a")

        # Lookup through a simple chain
        b.set_inheritance([a])
        self.assertGetCollectionEqual(b, "a", a1)

        # Walk the inheritance chain until the end
        b.set_inheritance([c, a])
        self.assertGetCollectionEqual(b, "a", a1)
        self.assertGetCollectionFails(c, "a")

        # Create a chain loop, lookup does not break
        c.set_inheritance([b])
        self.assertGetCollectionEqual(b, "a", a1)

    def test_collection_lookup_graph(self) -> None:
        """Test collection lookup graph."""
        a, b, c, d = self.a, self.b, self.c, self.d

        cb = self.playground.create_collection(
            name="a", category=CollectionCategory.SUITE, workspace=b
        )
        cc = self.playground.create_collection(
            name="a", category=CollectionCategory.SUITE, workspace=c
        )

        # Lookup happens in order
        a.set_inheritance([b, c])
        self.assertGetCollectionEqual(a, "a", cb)
        a.set_inheritance([c, b])
        self.assertGetCollectionEqual(a, "a", cc)

        # Lookup happens depth-first
        a.set_inheritance([d, c])
        b.set_inheritance([])
        c.set_inheritance([])
        d.set_inheritance([b])
        self.assertGetCollectionEqual(a, "a", cb)

    def test_user_restrictions(self) -> None:
        """Test user restriction enforcement."""
        wpub = self.playground.create_workspace(name="public", public=True)
        cpub = self.playground.create_collection(
            "test", CollectionCategory.SUITE, workspace=wpub
        )
        wpriv = self.playground.create_workspace(name="private", public=False)
        cpriv = self.playground.create_collection(
            "test", CollectionCategory.SUITE, workspace=wpriv
        )
        wstart = self.playground.create_workspace(name="start", public=True)

        group = Group.objects.create(scope=wpriv.scope, name="Owners")
        group.users.add(self.user)
        wpriv.assign_role(Workspace.Roles.OWNER, group)

        other_user = User.objects.create_user(
            username="other", email="other@example.org"
        )

        self.assertGetCollectionFails(wstart, "test", user=None)
        self.assertGetCollectionFails(wstart, "test", user=self.user)
        self.assertGetCollectionFails(wstart, "test", user=other_user)

        # Lookups in the workspace itself do check restrictions
        self.assertGetCollectionEqual(wpub, "test", cpub, user=None)
        self.assertGetCollectionEqual(wpub, "test", cpub, user=self.user)
        self.assertGetCollectionEqual(wpub, "test", cpub, user=other_user)
        self.assertGetCollectionFails(wpriv, "test", user=None)
        self.assertGetCollectionEqual(wpriv, "test", cpriv, user=self.user)
        self.assertGetCollectionFails(wpriv, "test", user=other_user)

        # Inheritance chain is always followed for public datasets
        wstart.set_inheritance([wpub])
        self.assertGetCollectionEqual(wstart, "test", cpub, user=None)
        self.assertGetCollectionEqual(wstart, "test", cpub, user=self.user)
        self.assertGetCollectionEqual(wstart, "test", cpub, user=other_user)

        # Inheritance chain on private datasets is followed only if logged in
        wstart.set_inheritance([wpriv])
        self.assertGetCollectionFails(wstart, "test", user=None)
        self.assertGetCollectionEqual(wstart, "test", cpriv, user=self.user)
        self.assertGetCollectionFails(wstart, "test", user=other_user)

        # Inheritance chain skips private datasets but can see public ones
        wstart.set_inheritance([wpriv, wpub])
        self.assertGetCollectionEqual(wstart, "test", cpub, user=None)
        self.assertGetCollectionEqual(wstart, "test", cpriv, user=self.user)
        self.assertGetCollectionEqual(wstart, "test", cpub, user=other_user)

    def test_assign_role(self) -> None:
        """Test assigning roles."""
        group = Group.objects.create(name="Group", scope=self.scope)
        sr = self.a.assign_role(Workspace.Roles.OWNER, group)
        self.assertEqual(sr.resource, self.a)
        self.assertEqual(sr.group, group)
        self.assertEqual(sr.role, Workspace.Roles.OWNER)

        scope1 = Scope.objects.create(name="Scope1")
        group1 = Group.objects.create(name="Group", scope=scope1)
        with self.assertRaisesRegex(
            ValueError, r"group Scope1/Group is not in scope debusine"
        ):
            self.a.assign_role(Workspace.Roles.OWNER, group1)

    def test_get_roles_not_authenticated(self) -> None:
        """Test Workspace.get_roles when not authenticated."""
        user = AnonymousUser()
        self.assertQuerySetEqual(self.a.get_roles(user), [])

    def test_get_roles(self) -> None:
        """Test Workspace.get_roles."""
        group = Group.objects.create(name="Group", scope=self.scope)
        self.a.assign_role(Workspace.Roles.OWNER, group)

        user = self.playground.get_default_user()
        self.assertQuerySetEqual(self.a.get_roles(user), [])

        group.users.add(user)
        self.assertEqual(list(self.a.get_roles(user)), [Workspace.Roles.OWNER])

    def test_get_roles_multiple_groups(self) -> None:
        """Test Workspace.get_roles with the user in multiple groups."""
        group1 = Group.objects.create(name="Group1", scope=self.scope)
        group2 = Group.objects.create(name="Group2", scope=self.scope)
        self.a.assign_role(Workspace.Roles.OWNER, group1)
        self.a.assign_role(Workspace.Roles.OWNER, group2)

        user = self.playground.get_default_user()
        self.assertQuerySetEqual(self.a.get_roles(user), [])

        group1.users.add(user)
        self.assertEqual(list(self.a.get_roles(user)), [Workspace.Roles.OWNER])

        group2.users.add(user)
        self.assertEqual(list(self.a.get_roles(user)), [Workspace.Roles.OWNER])

    def test_current(self) -> None:
        """Test the current() QuerySet filter."""
        context.set_scope(self.scope)
        context.set_user(self.user)
        context.set_workspace(self.a)
        self.assertQuerysetEqual(Workspace.objects.current(), [self.a])

    def test_current_no_workspace(self) -> None:
        """Test the current() QuerySet filter with no workspace set."""
        scope1 = Scope.objects.create(name="Scope1")
        self.c.scope = scope1
        self.c.save()
        self.d.scope = scope1
        self.d.save()

        context.set_scope(scope1)
        self.assertQuerysetEqual(
            Workspace.objects.current(), [self.c, self.d], ordered=False
        )

    def test_can_display_method(self) -> None:
        """Test the can_display method."""
        for user in (AnonymousUser(), self.user):
            with context.local():
                context.reset()
                context.set_scope(self.scope)
                context.set_user(user)
                context.set_workspace(self.a)
                self.assertTrue(self.a.can_display())
                with self.assertRaisesRegex(
                    ContextConsistencyError,
                    "debusine/b is not the current workspace",
                ):
                    self.b.can_display()

    def test_can_display_public(self) -> None:
        """Test the can_display predicate on a public workspace."""
        for user in (AnonymousUser(), self.user):
            with self.subTest(user=user):
                with context.local():
                    context.reset()
                    context.set_scope(self.scope)
                    context.set_user(user)
                    # Testing the check predicate is done here
                    context.set_workspace(self.a)
                self.assertQuerysetEqual(
                    Workspace.objects.can_display(user=user),
                    [self.a, self.b, self.c, self.d],
                    ordered=False,
                )

    def test_can_display_delegate_to_scope(self) -> None:
        """Test can_display delegating to scope ownership."""
        self.a.public = False
        self.a.save()

        scope_owners, _ = Group.objects.get_or_create(
            scope=self.scope, name="Owners"
        )
        self.scope.assign_role(Scope.Roles.OWNER, scope_owners)

        # Initially, workspace is not accessible
        for user in (AnonymousUser(), self.user):
            with self.subTest(user=user):
                with context.local():
                    context.reset()
                    context.set_scope(self.scope)
                    context.set_user(user)
                    # Testing the check predicate is done here
                    with self.assertRaisesRegex(
                        ContextConsistencyError,
                        fr"User {user} cannot access workspace debusine/a",
                    ):
                        context.set_workspace(self.a)
                self.assertQuerySetEqual(
                    Workspace.objects.can_display(user=user),
                    [self.b, self.c, self.d],
                    ordered=False,
                )

        # User becomes an owner of the /scope/
        scope_owners.users.add(self.user)

        # User can now display all the workspaces in the scope
        with context.local():
            context.reset()
            context.set_scope(self.scope)
            context.set_user(self.user)
            # Testing the check predicate is done here
            context.set_workspace(self.a)
        self.assertQuerySetEqual(
            Workspace.objects.can_display(user=self.user),
            [
                self.a,
                self.b,
                self.c,
                self.d,
                self.playground.get_default_workspace(),
            ],
            ordered=False,
        )

        # AnonymousUser still cannot access
        with context.local():
            context.reset()
            context.set_scope(self.scope)
            context.set_user(AnonymousUser())
            # Testing the check predicate is done here
            with self.assertRaisesRegex(
                ContextConsistencyError,
                r"User AnonymousUser cannot access workspace debusine/a",
            ):
                context.set_workspace(self.a)
        self.assertQuerySetEqual(
            Workspace.objects.can_display(user=AnonymousUser()),
            [self.b, self.c, self.d],
            ordered=False,
        )

    def test_can_display_owned(self) -> None:
        """Test can_display owned workspace."""
        self.a.public = False
        self.a.save()

        workspace_owners, _ = Group.objects.get_or_create(
            scope=self.scope, name="A Owners"
        )
        self.a.assign_role(Workspace.Roles.OWNER, workspace_owners)

        # Initially, workspace is not accessible
        for user in (AnonymousUser(), self.user):
            with self.subTest(user=user):
                with context.local():
                    context.reset()
                    context.set_scope(self.scope)
                    context.set_user(user)
                    # Testing the check predicate is done here
                    with self.assertRaisesRegex(
                        ContextConsistencyError,
                        fr"User {user} cannot access workspace debusine/a",
                    ):
                        context.set_workspace(self.a)
                self.assertQuerySetEqual(
                    Workspace.objects.can_display(user=user),
                    [self.b, self.c, self.d],
                    ordered=False,
                )

        # User becomes an owner of the /scope/
        workspace_owners.users.add(self.user)

        # User can now display the workspace
        with context.local():
            context.reset()
            context.set_scope(self.scope)
            context.set_user(self.user)
            # Testing the check predicate is done here
            context.set_workspace(self.a)
        self.assertQuerySetEqual(
            Workspace.objects.can_display(user=self.user),
            [self.a, self.b, self.c, self.d],
            ordered=False,
        )

        # AnonymousUser still cannot access
        with context.local():
            context.reset()
            context.set_scope(self.scope)
            context.set_user(AnonymousUser())
            # Testing the check predicate is done here
            with self.assertRaisesRegex(
                ContextConsistencyError,
                r"User AnonymousUser cannot access workspace debusine/a",
            ):
                context.set_workspace(self.a)
        self.assertQuerySetEqual(
            Workspace.objects.can_display(user=AnonymousUser()),
            [self.b, self.c, self.d],
            ordered=False,
        )


class WorkspaceRoleTests(TestCase):
    """Tests for the WorkspaceRole class."""

    workspace1: ClassVar[Workspace]
    workspace2: ClassVar[Workspace]
    group1: ClassVar[Group]
    group2: ClassVar[Group]

    @classmethod
    def setUpTestData(cls) -> None:
        """Set up common test data."""
        super().setUpTestData()
        cls.workspace1 = cls.playground.create_workspace(name="Workspace1")
        cls.workspace2 = cls.playground.create_workspace(name="Workspace2")
        cls.group1 = Group.objects.create(
            name="Group1", scope=cls.playground.default_scope
        )
        cls.group2 = Group.objects.create(
            name="Group2", scope=cls.playground.default_scope
        )

    def test_str(self) -> None:
        """Test stringification."""
        sr = WorkspaceRole(
            group=self.group1,
            resource=self.workspace1,
            role=WorkspaceRole.Roles.OWNER,
        )
        self.assertEqual(str(sr), "Group1─owner⟶debusine/Workspace1")

    def test_assign_multiple_groups(self) -> None:
        """Multiple group can share a role on a workspace."""
        WorkspaceRole.objects.create(
            group=self.group1,
            resource=self.workspace1,
            role=WorkspaceRole.Roles.OWNER,
        )
        WorkspaceRole.objects.create(
            group=self.group2,
            resource=self.workspace1,
            role=WorkspaceRole.Roles.OWNER,
        )

    def test_assign_multiple_scopes(self) -> None:
        """A group can be given a role in different workspaces."""
        WorkspaceRole.objects.create(
            group=self.group1,
            resource=self.workspace1,
            role=WorkspaceRole.Roles.OWNER,
        )
        WorkspaceRole.objects.create(
            group=self.group1,
            resource=self.workspace2,
            role=WorkspaceRole.Roles.OWNER,
        )
