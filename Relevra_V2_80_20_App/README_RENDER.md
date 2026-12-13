# Deploy Relevra on Render Free

This deployment uses Render's Free Docker Web Service and an external Neon
Free PostgreSQL project. The root [render.yaml](../render.yaml) selects
`plan: free` and has no disk. Review the plan shown in the dashboard before
deploying. Render can spin down idle Free services and the first visit after
sleep can be slower.

## Set up storage and deploy

1. Create a project on [Neon](https://console.neon.tech/) using the **Free**
   plan. In the project's **Connect** dialog, copy the **pooled PostgreSQL
   connection string**. Keep its `sslmode=require` parameter.
2. In [Render](https://dashboard.render.com/), open **New → Blueprint** and
   select your Relevra repository and its deployment branch. Make sure the
   Blueprint points to the root `render.yaml`.
3. When Render asks for `DATABASE_URL`, paste the connection string into
   Render's environment field. Keep it out of GitHub, the README and chat.
4. Confirm the web service is **Free**, with no disk, and deploy. Once ready,
   open the service URL displayed in Render. Check its `/api/health` endpoint
   for `"status":"ready"` and `"registration_available":true`.
5. Use a disposable test account to register, sign out and sign in again.
   Run one résumé screening and a small ranking batch. After a redeploy,
   sign in with the same account to confirm that the database persists.

An existing Render service can use the same branch and `DATABASE_URL` without
creating another service. Use Docker, the root directory
`Relevra_V2_80_20_App`, and health check path `/api/health`.

## Accounts and the model

- New registrations, sessions, profile preferences and aggregate usage data
  use PostgreSQL when `DATABASE_URL` is set. Local Docker runs can continue
  to use a named SQLite volume.
- If an older installation used SQLite, keep the original database or backup.
  This build does not automatically import old accounts into PostgreSQL.
- The Docker image uses the full-precision ONNX export of the same pinned
  MiniLM encoder. It applies the original chunking, mean pooling and
  L2 normalisation before the fitted SVM. The research evaluation files
  remain the original V2 results.
- After the live checks pass, add the actual service address as **Try Relevra**
  in the root README.
