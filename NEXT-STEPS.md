# Setup status

Workspace prepared on 15 December 2026. Python dependencies are installed in `.venv`; all 10 unit tests pass.

Repository: https://github.com/Randy19800531/tiny-bloop-club

## Remaining account setup

Follow steps 2-6 in SETUP.md to create your YouTube channel, Google Cloud project and credentials. These require your Google sign-in.

Add these five values directly to GitHub Actions secrets (do not commit them):
GEMINI_API_KEY, YOUTUBE_API_KEY, YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN.

Secrets page: https://github.com/Randy19800531/tiny-bloop-club/settings/secrets/actions

The PAUSE file prevents uploads until account setup is complete. Delete PAUSE locally and from GitHub when ready, then run post-video from the Actions tab. The configured schedule is Monday, Wednesday and Friday at 09:17 South Africa time.

## Local commands

Run from this folder in PowerShell, after removing PAUSE for testing:

    .\.venv\Scripts\python.exe -m unittest discover -s tests
    .\.venv\Scripts\python.exe run.py post --stub --no-voice --dry-run --previews out

FFmpeg and ffprobe must be on PATH. Open a new terminal after installation.

## Pending render verification
FFmpeg download did not complete in this session. Install it with:

    winget install --id Gyan.FFmpeg -e --accept-package-agreements --accept-source-agreements

Then open a new terminal and run the local dry-run command above. A sample video has not yet been rendered or uploaded.

