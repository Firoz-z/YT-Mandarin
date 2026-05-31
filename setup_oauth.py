"""
Run this ONCE locally to obtain your YouTube OAuth refresh token
for the MANDARIN channel.

Steps:
  1. Make sure you're signed into the MANDARIN YouTube channel's Google account
  2. Go to https://console.cloud.google.com/
  3. Use a project with "YouTube Data API v3" enabled
  4. Credentials → Create OAuth client ID → Desktop app
  5. Download the JSON and save as  client_secret.json  in this folder
  6. Run:  python setup_oauth.py
  7. Browser opens — sign in with your MANDARIN channel's Google account
  8. Copy the three values printed at the end into GitHub Secrets
"""
from google_auth_oauthlib.flow import InstalledAppFlow

# youtube.force-ssl covers video upload AND playlist edits (needed to
# auto-add each Short to its HSK playlist). If you ran this previously
# with only youtube.upload, re-run it and update the refresh-token
# secret on GitHub.
SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]

flow = InstalledAppFlow.from_client_secrets_file("client_secret.json", SCOPES)
creds = flow.run_local_server(port=0)

print("\n=== Add these three values to GitHub → Settings → Secrets ===\n")
print(f"YOUTUBE_CLIENT_ID={creds.client_id}")
print(f"YOUTUBE_CLIENT_SECRET={creds.client_secret}")
print(f"YOUTUBE_REFRESH_TOKEN={creds.refresh_token}")
print("\nDone — you can delete client_secret.json now.\n")
