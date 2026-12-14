# Tiny Bloop Club - autonomous kids' Shorts channel (all free tools)

Runs 3x/week on GitHub Actions (free). Each run: finds what kids' Shorts are most viewed this fortnight ->
writes an ORIGINAL script -> safety gate -> draws a faceless 9:16 video (<=55s) with voice + music -> uploads
as "made for kids". No images, footage, characters or songs are copied; only topics/formats are borrowed.

## One-time setup (about 30 minutes, no admin rights, no software installs on your PC)
1. **GitHub**: create a new repo (public = unlimited free Actions minutes), upload this folder's contents.
2. **YouTube channel**: create it in a browser (brand account is fine).
3. **Free Gemini key**: https://aistudio.google.com/apikey -> secret `GEMINI_API_KEY`.
4. **Google Cloud project** (free): enable *YouTube Data API v3*.
   - Credentials -> API key -> secret `YOUTUBE_API_KEY` (trend scan).
   - OAuth consent screen: User type External, then **Publish app -> "In production"**
     (in "Testing" mode refresh tokens die after 7 days and the channel silently stops).
   - Credentials -> OAuth client ID -> *Desktop app* -> secrets `YT_CLIENT_ID`, `YT_CLIENT_SECRET`.
5. **Refresh token**: on your PC run `python get_refresh_token.py CLIENT_ID CLIENT_SECRET`
   (needs only Python + `requests`), sign in as the channel owner, save the result as secret `YT_REFRESH_TOKEN`.
6. Repo -> Settings -> Secrets and variables -> Actions: add the 5 secrets above.
7. Actions tab -> *post-video* -> **Run workflow** once to test. Check Shorts appear in YouTube Studio.

## IMPORTANT limits you must know
- **YouTube audit**: uploads from a new, unaudited API project are forced to **private** until you pass
  Google's free "YouTube API Services audit" (form linked from the API docs). Until then, videos upload
  privately and you flip them public by hand (or use Studio bulk edit). This is the one unavoidable manual step.
- **Monetisation**: YouTube's 2026 "inauthentic content" rules demote templated, mass-produced AI videos from
  the Partner Program. This channel is built for views, not guaranteed income. The 8 scene types, rotating
  music/colours/themes help, but a human-steered channel is what YouTube rewards.
- **Voice**: edge-tts (free) is the default; if Microsoft blocks GitHub's servers, the run fails and uploads
  nothing (it never posts a silent video). Fallback: set `tts: espeak` (robotic) or run the job on your own PC.
- **Safety**: nothing posts unless it passes (1) closed icon/colour vocabulary, brand/character/unsafe-word
  deny lists, fact checks (counts, colours, patterns) AND (2) an independent AI review. Any error = no post.
  Still glance at the channel weekly - no automated filter is perfect for 4-6 year olds.
- **Kill switch**: add a file named `PAUSE` to the repo (or disable the workflow). Weekly cap is `schedule.weekly_cap`.
- Free-tier model names change; if a run errors about the model, set `ai.model` in config.yaml.

## Local test (no keys needed)
    pip install -r requirements.txt
    python run.py post --stub --no-voice --dry-run --previews out
    python -m unittest discover -s tests
