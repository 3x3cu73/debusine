.. _contributing:

============
Contributing
============
Contributions to debusine are greatly appreciated!
You can contribute in many ways, be it writing documentation and blog
posts, or fixing bugs and implementing new features.

Join the community
------------------
We don't have an official mailing list (yet). But you can reach us
using IRC on the #debusine channel at irc.debian.org.

You can also `file issues
<https://salsa.debian.org/freexian-team/debusine/issues>`_ in GitLab's
interface. There are two templates to help you file bug reports and feature
requests.

Please remember that this is a volunteer-driven project, and that
contributions are welcome.

Where to start?
---------------

We are usually focused on all the issues planned in the `current milestone
<https://salsa.debian.org/freexian-team/debusine/-/milestones>`_.
Helping to fix issues and implement features listed there is likely to
attract our attention and get quicker reviews.

If you want to work on a new feature, unrelated to the current
milestone, then you should aim to create a new issue using the
``Feature Request`` template to describe the associated user story and
other requirements. We will often make multiple updates to the issue
description to integrate suggestions received in comments.

For larger features, it is recommended to come up with proper design
documentation that we can merge in this documentation (in the ``design``
section).

How to contribute
-----------------

.. note:: See `runtime environment <../admin/environment>`_ to choose and
   prepare your development environment. You need Django 3.2 from
   bullseye-backports.

Ready to contribute? Here's how to set up debusine for local
development:

Usual workflow
~~~~~~~~~~~~~~

  #. Create a guest account on `Salsa <https://salsa.debian.org>`_ (a GitLab
     instance run by the Debian project) by visiting this page:
     https://salsa.debian.org/users/sign_up

     Follow all the steps to confirm your email, fill your profile,
     `setup your SSH keys
     <https://salsa.debian.org/help/ssh/README.md>`_.

     You might want to have a look at `Salsa's
     documentation <https://wiki.debian.org/Salsa/Doc>`_ and `GitLab's
     documentation <https://salsa.debian.org/help>`_ if you have doubts
     about something.

     Note that Debian Developers can skip this step as they already have
     an account on this service.

  #. Visit the `project's page <https://salsa.debian.org/freexian-team/debusine>`_
     and fork debusine in your own account. See `GitLab's
     help on how to fork a project
     <https://salsa.debian.org/help/user/project/repository/forking_workflow.md#creating-a-fork>`_.

  #. Clone debusine locally::

       $ git clone git@salsa.debian.org:your-account/debusine.git

     Note that ``your-account`` should be replaced by your Salsa's username.
     If you want to clone the project without creating any account then
     use this command::

       $ git clone https://salsa.debian.org/freexian-team/debusine.git

  #. For a quick startup, run this command::

       $ bin/quick-setup.sh

     It will install required packages with apt and put a sample
     configuration file in place. It will also create a user
     and two databases in PostgreSQL. The user will be named
     after your current Unix user and will own the new databases
     so that it can connect to the newly created databases without any
     other authentication.

  #. Start a local test server::

       $ ./manage.py runserver
       [...]
       Starting development server at http://127.0.0.1:8000/
       Quit the server with CONTROL-C.

     Visit the URL returned to have access to the test website.

  #. Create a local Django superuser on your test instance::

        $ ./manage.py createsuperuser

  #. Login as that user using the link in the top right of the initial REST
     framework site.

  #. Switch to a new branch::

       $ git checkout -b name-of-your-bugfix-or-feature

  #. Develop your new feature, ideally following the rules of :ref:`tdd`.

  #. When you're done, check that all tests are succeeding in all
     supported platforms::

       $ tox

     This basically runs ``./manage.py test`` with multiple versions of
     Django and Python. It also ensures that you respected our coding
     conventions. If you get errors, make sure to fix them.

     .. note::
        If you get errors like ``OSError: [Errno 38] Function not
        implemented``, then it means that you are lacking /dev/shm
        with proper permissions.

  #. Push your branch to your repository::

       $ git push -u origin name-of-your-bugfix-or-feature

  #. Submit us your work, ideally by opening a
     `merge request <https://salsa.debian.org/freexian-team/debusine/merge_requests/>`_.
     You can do this easily by visiting the debusine project fork hosted in
     your own account (either through the “Branches” page, or through the
     “Merge requests” page). See `GitLab's help on merge requests
     <https://salsa.debian.org/help/user/project/merge_requests/creating_merge_requests.md#new-merge-request-from-a-fork>`_
     if needed.

     Make sure to address any issue identified by the continuous
     integration system, the result of its “pipeline” can be directly
     seen in the merge request (and in the commits pushed in your own
     repository).

About merge requests and code reviews
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Size of merge requests
**********************

Submitted Merge Requests should consist of a single commit and should have
a reasonable size: that is no more than 1000 lines of changes (total of
added and removed lines, excluding test data and other auto-generated
files) for large changes. We expect the majority of MR to be smaller than
that. The single commit approach ensures that the CI runs on all commits
that we merge, and makes it easy to push fixup commits that are all
squashed together prior to merge.

If you are working on a large feature, we expect you to submit it
progressively in multiple independant steps. If the separate merge of
those individual steps would break debusine, then ask us to create a
staging branch for your new feature and target that separate branch in
your merge requests.

If you want to provide a merge request with multiple commits to make
it easier to review, it's possible but be aware that the commits will be
squashed together: thus please write the global commit message in your
first commit. If you don't want your commits to be squashed together,
please say so in the merge request description and explain your reasons.

Discussions in merge requests
*****************************

Discussions within Merge Requests should be limited to code reviews:
pointing out mistakes and inconsistencies with the associated issue,
suggesting improvements, etc. If there are architecture or design issues
that need to be adressed, or if there are disagreements between the coder
and the reviewer, then those discussions should be moved to a separate
issue and be resolved there before getting back to the MR.

Use of 'Draft' status
*********************

Draft merge requests are not open for detailed review. They are usually
created early to benefit from the full CI testing during development. Thus
they can be freely rebased, refactored and can be subject to large
changes. They also don't have any assignee or reviewer set.

Once the draft status is dropped, the merge request is open for review and
subsequent changes to respond to review comments will be restricted to
adding new commits.

Usage of 'Assignee' and 'Reviewer'
**********************************

As a submitter of a merge request, you don't have to set those fields,
by default every contributor is encouraged to review open merge requests.
There are two cases where we might set the Reviewer field:

* when the submitter would like to ask someone specific to review the MR
  (due to former experience on the code being modified for example)
* when a reviewer wants to notify other team members that he is currently
  reviewing that merge request

.. _tdd:

Introduction to Test Driven Development
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Have a look at `Test-Driven Web Development with Python
<http://www.obeythetestinggoat.com/>`_ if you don't know yet about this
development methodology.

The suggested workflow looks like this:

  1. Add a functional test that covers the new feature from the point of
     view of the user. This test will fail since the feature doesn't exist
     yet.

  2. Think about what's the next step to let the functional test go
     further (i.e. fail later).

  3. Write a failing unit test for the new code that you want to write.

  4. Write the minimal code to make your unit test pass. You will
     typically run this very often::

        $ ./manage.py test path-to-the-testing-folder

  5. Refactor (if needed). You might have introduced some duplication in
     your code or in your tests. Clean that up now before it's too late.

  6. Commit (optional). Commit together the (working) unit tests and the
     new code.

  7. If you made progress from the functional tests point of view, go back
     to point 2, otherwise go back to point 3. If the functional test
     passes, continue.

  8. Commit. The functional tests are committed at this point to ensure
     that they are committed in a working state::

        $ git add .
        $ git commit

When you don't develop a new feature, your workflow is restricted to steps
3 to 6.

Coding style
~~~~~~~~~~~~

  1. In regard to coding style, we observe `PEP8\
     <http://legacy.python.org/dev/peps/pep-0008/>`_ with a few exceptions.
     And we format the code with `black <https://github.com/psf/black>`_
     by running ``make black`` (we use a different line length and don't
     impose the single type of quote for strings).

  2. Functions are documented using doctrings with `Sphinx markup
     <http://sphinx-doc.org/en/master/>`_.

  3. Imports are sorted in multiple groups separated by one empty line:
     first a group for ``__future__`` imports, then a single group for all
     the Python standard modules, then one group for each third-party
     module (and groups are sorted between them as well), followed by
     groups for the project modules, and last, one group for
     relative imports.

     Within each group the ``import foo`` statements are grouped and
     sorted at the top, while the ``from foo import bar`` statements
     are grouped and sorted at the end.

     Example:

.. code-block:: python3

   from __future__ import print_function

   import datetime
   import os
   from datetime import timedelta
   from email.utils import getaddresses, parseaddr

   from django.conf import settings
   from django.db import connection, models
   from django.utils.safestring import mark_safe

   import requests
   from requests.structures import CaseInsensitiveDict

   from debusine.artifacts.models import Artifact

Git commit messages
~~~~~~~~~~~~~~~~~~~

Please invest some time to write good commit messages. Just like your code,
you write it once but it will be read many times by different persons
looking to understand why you made the change. So make it pleasant to
read.

The first line is the “summary” (or title) and describes briefly what the
commit changes. It's followed by an empty line and a long description. The
long description can be as long as you want and should explain why you
implemented the change seen in the commit.

The long description can also be used to close bugs by putting some
pseudo-fields at the end of the description:

 * for a GitLab issue, use ``Fixes: #XX`` (this is a standard GitLab
   feature)
 * for a Debian bug, use ``Closes: #XXXXXX`` (this is implemented by a
   `webhook <https://salsa.debian.org/salsa/webhook>`_)

Write access to the git repository
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

`Project members
<https://salsa.debian.org/freexian-team/debusine/-/project_members>`_ have
write access to the main git repository. They can thus clone the
repository with this URL::

   $ git clone git@salsa.debian.org:freexian-team/debusine.git

From there they can push their changes directly. They are however free to
use a fork and request review anyway when they prefer.

Django Debug Toolbar
~~~~~~~~~~~~~~~~~~~~

https://django-debug-toolbar.readthedocs.io/en/latest/

Django Debug Toolbar can be used but only on development branches.
There are commented out lines in
`debusine/project/settings/development.py` and
`debusine/project/urls.py` which can be used to add the support.
