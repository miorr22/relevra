# Relevra V2 80/20 on Render

Extract the ZIP. In the Git repository linked to Render, place
`Relevra_V2_80_20_App` alongside the previous deployment folder and commit its
contents, including `Dockerfile`, `dist/`, `model/` and `evaluation/`.

In the existing Docker Web Service, set these values under Settings:

| Setting | Value |
| --- | --- |
| Branch | main (or the branch that contains the committed folder) |
| Root Directory | Relevra_V2_80_20_App |
| Dockerfile Path | ./Dockerfile |
| Docker Build Context Directory | . |
| Docker Command | Empty (use Dockerfile CMD) |
| Health Check Path | /api/health |

Save changes and choose **Manual Deploy → Deploy latest commit** if the new
deployment has not started. Check `/api/health` on the service URL for
`"version":"dataset-v2-80-20"`. Register or log in, submit a resume and job
description, then open **Performance**. The health endpoint loads immediately
and the model loads with the first analysis.

Render builds the pinned Python environment and caches the SBERT weights in the
image. The package uses email/password sign-in and stores SQLite account data
under `/var/data`. A persistent Render disk at that path is needed for the
accounts to survive container replacement. Local accounts from a laptop are
separate. For custom domains, set `RENDER_EXTERNAL_URL` to the intended single
HTTPS origin; use that same origin for the application.

## Fix sign-up and login after a restart

For this build, use a Render Persistent Disk mounted at `/var/data` and keep
`RELEVRA_DATA_DIR=/var/data` in the service environment. Render supports a disk
on paid web services. If the service is on the Free plan, using this SQLite
build for durable accounts requires a plan that supports a disk.

If the old service still has accounts, make a consistent SQLite backup before
restarting or changing the disk settings. Keep that backup private. Restore
it as `/var/data/relevra.sqlite3` on the mounted disk while the application is
stopped and before accepting sign-ups. Starting on an empty disk creates an
empty account database. Previously lost records can only be restored from an
existing database or backup.

On Render this build refuses new sign-ups if the configured data directory is
outside a mounted disk. The form shows a temporary unavailability message.
Existing accounts still use the configured SQLite database.

After deploying, check that `/api/health` shows
`"registration_available": true`. Register a disposable test account, sign
out, and sign in with the same email and password. Restart or redeploy the
service and sign in again with the same test account to confirm persistence.

## Connect this GitHub repository

If the service already exists, use its Render settings to connect this
repository and deployment branch. Keep the existing disk or restore the
database first if moving to a new service. The Docker and health settings
above apply to the repository layout.

For a new service, the root `render.yaml` is an optional Blueprint that requests
a paid Standard web service and a 1 GB disk. Review the service plan and
estimated charges in Render before applying it. The Docker image loads the
encoder on the first matching request, so verify that the chosen plan has
enough memory for both screening and batch ranking.

After verification, replace the **Live demo** status in the root README with
a link labelled **Try Relevra** that uses the service's actual HTTPS URL.
