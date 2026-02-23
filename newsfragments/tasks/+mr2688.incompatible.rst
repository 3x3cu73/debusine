Add missing GenerateKey task version.

The GenerateKey task was missing ``TASK_VERSION``, and it has now been added.

Note that the scheduler will likely not find suitable workers for this task
until the signing workers have been updated to match the task version.
