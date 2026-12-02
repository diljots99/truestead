# Document vault: backup, key escrow and restore

This runbook is for the person who runs Truestead. It covers where backups live, which secrets you
must keep offline, and how to restore from nothing but a backup plus those secrets.

## What is backed up

- **Database:** a daily `pg_dump -Fc`, encrypted with `age` to a public key and stored as
  `dumps/db-YYYY-MM-DD.dump.age` in the second location.
- **Documents:** every storage object, copied once to `objects/<key>` (objects are write-once and
  already encrypted with per-document keys).
- Backups are kept 90 days. A permanently deleted document's object copy is removed from the
  second location once its purge is more than 90 days old (the delete dialog says so).

## Where the second location is

Set in `backend/.env` (names only here):

- `BACKUP_S3_ENDPOINT_URL`, `BACKUP_S3_BUCKET`, `BACKUP_S3_ACCESS_KEY_ID`,
  `BACKUP_S3_SECRET_ACCESS_KEY`: a bucket in a **different account or provider** from the
  primary storage.
- `BACKUP_AGE_RECIPIENT`: the `age` **public** key. The server never holds the private key, so a
  stolen server cannot read or alter past backups.

The daily job is the Celery beat task `documents.backup_run`. Run it by hand with
`python manage.py documents_backup_run`.

## What you keep offline (escrow)

Keep both of these somewhere that is not the server and not the second location (for example a
printed copy in a safe and an encrypted USB stick held by a trusted person):

1. `DOCUMENT_MASTER_KEY`: without it no stored document can be decrypted.
2. The `age` **private key** file: without it no database backup can be read.

Without both, the backups are useless. Test that you can find them.

## Restore from backup plus escrow only

1. Provision a clean machine with Truestead's worker image, an empty PostgreSQL and access to the
   second location.
2. Put the two escrowed secrets in place (`DOCUMENT_MASTER_KEY` in `.env`; the `age` key in a file).
3. Fetch the newest `dumps/db-*.dump.age`, then decrypt and restore:
   `age -d -i age-key.txt db-YYYY-MM-DD.dump.age | pg_restore -d truestead --clean`.
4. Copy `objects/*` from the second location into the primary bucket (strip the `objects/` prefix).
5. Start the stack and run `python manage.py backup_restore_test --identity age-key.txt`.

## Checking it works

- **Every quarter** run `python manage.py backup_restore_test --identity age-key.txt` (or let the
  scheduled task run it). It restores the latest dump into a scratch database and checks that
  **every** document older than 24 hours before the backup point decrypts to its recorded
  fingerprint and still has its details.
- **Every week** open Settings > Vault and read the health panel. A banner appears when the last
  successful backup is over 36 hours old, a backup or restore test failed, or a stored file
  failed its integrity check. Treat a banner as a task for today.

## When something fails

- *Backup failed:* read the reason on the health panel, fix access to the second location, then run
  `documents_backup_run` once by hand.
- *Restore test failed:* do not delete anything. Keep the failing backup, run the test again with
  the previous dump, and compare. A document that does not match its fingerprint is listed by the
  integrity check on the health panel.
