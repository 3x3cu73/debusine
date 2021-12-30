=================================
Worker <-> debusine communication
=================================

--------
Overview
--------
* Registration (needed only once per worker): If the worker doesn't have a token:
  will generate it and register with the server
  (`HTTP POST to /worker/register`)
* The client will use this token to connect to the server (WebSocket to
  `/ws/worker/connect`)

----
Flow
----

  #. The worker is executed and chooses `~/.config/debusine/worker`
     (if it exists) or `/etc/debusine/worker`. It reads the file `config.ini`
     from the directory and if it already exists the file `token`.
  #. If there isn't a token the worker generates one (using `secrets.token_hex`)
     and registers it to the Debusine server via HTTP POST to `/worker/register`
     sending the generated token and the worker's FQDN. The token is saved
     to the `token` file in the chosen config directory.
  #. The server will create a new Token and Worker in the DB via the models.
     They wouldn't be used until validated.
  #. The client then can connect using WebSockets to `/ws/worker/connect` to
     wait for commands to execute.
