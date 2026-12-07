# npm ERR! code ENOENT

## Symptom
The GitHub Actions job fails at `npm install` or `npm ci` with "npm ERR! code ENOENT ... no such file or directory, open '.../package.json'".

## Cause
npm can't find `package.json`. Usually the job is running in the wrong folder, or the repo wasn't checked out.

## Fix
1. Make sure `actions/checkout@v4` runs before any npm step.
2. If the app lives in a subfolder, set `working-directory: ./app` on the step.
3. Use `npm ci` instead of `npm install` in CI, and commit `package-lock.json`.