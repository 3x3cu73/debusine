.. _collection-task-configuration:

Category ``debusine:task-configuration``
----------------------------------------

This collection is used to store configuration data for tasks, to allow giving
per-workspace overrides to the ways tasks are run (see
:ref:`task-configuration`).

The collection is looked up via the ``task_configuration`` field in
``task_data``, defaulting to ``default@debusine:task-configuration`` and
allowing to run workflows with different sets of configuration overrides.


* Data: none

* Valid items:

  * ``debusine:task-configuration`` bare data

* Lookup names:

  * None. The name based lookup is sufficient.


Bare data item ``debusine:task-configuration``
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

These fields are always present, and are used to identify where the
configuration is applied:

* ``task_type`` (required): the ``task_type`` of the task for which we
  want to provide default values and overrides
* ``task_name`` (required): the ``task_name`` of the task for which we
  want to provide default values and overrides
* ``subject`` (defaults to None):  an abstract string value representing the
  *subject* of the task (i.e. something passed as input). It is meant to
  group possible inputs for the tasks into groups that we expect to
  configure similarly.
* ``context`` (defaults to None): an abstract string value representing the
  *configuration context* of the task. It is typically another important
  task parameter (or derived from it).
* ``template`` (defaults to None): the name of a template entry

The name the collection item is ``TASK_TYPE:TASK_NAME:SUBJECT:CONTEXT``, except
for a template item where it is ``template:TEMPLATE``.

These fields are optional and represent the actions to perform on the matching
task configuration data:

* ``use_templates`` (list): a list of template names whose corresponding
  entries shall be retrieved and imported as part of the configuration
  returned for the current entry
* ``delete_values`` (list): a list of configuration keys to delete from the
  values returned by the previous configuration levels
* ``default_values`` (dict): values to use as default values if the user did not
  provide any value for the given configuration keys
* ``override_values`` (dict): values to use even if the user did provide a
  value for the given configuration key
* ``lock_values`` (list): a list of configuration keys that should
  be locked (i.e. next configuration level can no longer provide or modify
  the corresponding value)
* ``comment`` (string): multiline free form text used to document the
  reasons behind the provided configuration. Text can use Markdown syntax.


Constraints:

  * when ``template`` is set, ``task_type``, ``task_name``, ``subject`` and
    ``context`` should be None
