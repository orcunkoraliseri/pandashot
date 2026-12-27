# Launch, spread and income: draft to discuss with the owner

Nothing here is decided or published. Website: `index.html` (name and links are set once,
at the bottom of the file).

## Order that avoids doing work twice
1. Owner checklist and device tests pass.
2. Final name. It changes the app, app identifier, repository, website and download file.
3. Decide whether `Prompts/` and the email address in the commit history may be public.
4. Make the repository public, create a release with the DMG, then switch on GitHub Pages.
   Free GitHub accounts can use Pages only from a public repository.
5. Announce, after a few people outside the project have installed it.

## Largest obstacle: the macOS warning
The app is signed only with a local certificate, so macOS warns every new user and they must allow it
in System Settings. Removing the warning needs the paid Apple Developer Program (99 USD a year when
last known; check). This will probably cost more users than any missing feature.

## What makes it different
Exact pixels, searchable text and nothing uploaded, in one free tool. Turkish text recognition is a
second, less crowded audience. Not yet compared feature by feature with other tools.

## Spreading it
- A 20-second video: take a Shot, then find a word in it.
- Homebrew Cask, AlternativeTo, Product Hunt, Hacker News (Show HN), r/macapps, Turkish tech forums.
  Check each site's rules on self-promotion first.
- People to ask first: researchers, students, support staff, anyone who keeps evidence of screens.

## Income, simplest first
| Option | For | Against |
|---|---|---|
| Donations (GitHub Sponsors, Ko-fi) | Fits free and open source | Usually small |
| Paid App Store version, free on GitHub | Pays for convenience, no macOS warning | Needs the Apple program; GPL and App Store terms conflict unless you own all the code; sandbox rules need work |
| Paid support or custom work for organisations | Fits GPL | Needs your time |
| Paid extra features | Steady income | Weakens the "free" promise |

GitHub Pages is not meant for running a business, so a paid product needs a different host.

Suggestion: launch free with donations, measure downloads for two or three months, then decide.

## Questions for the owner
1. Is the goal income, reputation or a useful public tool?
2. Is the yearly Apple fee acceptable?
3. In which country are your bank account and tax residence? It decides which payouts work.
