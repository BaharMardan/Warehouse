# Temporary Settings lock

Settings access defaults to disabled for every user, including administrators.
The API rejects Settings reads and writes, and `/auth/me` omits `settings.manage`,
so the existing frontend hides its Settings entry and blocks the Settings route.
Stored business settings continue to be used by calculations.

To reopen later, set `SETTINGS_ENABLED=true` in the backend runtime environment
and restart/recreate the API process. Locally this can be added to `backend/.env`.
Production keeps its runtime environment in
`/home/parsa/warehouse-deploy/backend.env`; after editing it, recreate the API
container through the existing deployment process so it receives the new value.
A plain container restart does not reload an env-file.

Alternatively, change `settings_enabled: bool = False` to `True` in
`app/core/config.py` and deploy the backend. An explicit environment value takes
precedence over that default. Set the environment value to `false` to lock again.

Refresh the browser after the change to reload user permissions. Reopening
restores access only to users who normally have Settings permission.
There is no automatic expiration and no database migration is required.
