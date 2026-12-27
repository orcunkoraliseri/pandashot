# IMP prompt: check the Mac milestone plan before Gemini builds

Use: in a terminal, run `cd ~/Desktop/PandaShot && opencode`, stay in Plan mode, and paste
the block below. This prompt checks the plan only. The build check is a separate, later step.

````text
Use the imp-supervisor-review skill to review the plan and tickets in
docs/plan/mac-milestone.md before Gemini builds them.

ROLE AND TIMING
You are the independent, read-only IMP supervisor. Claude wrote this plan with the owner. Gemini
will build it with /goal and has not seen that conversation. Nothing is built yet, so missing
code is not a finding. Look for missing decisions, tickets that are too big or in the wrong
order, and checks that could pass while the result is wrong. Do not flatter the plan.

PROJECT
PandaShot (working name) is a screenshot tool whose output is an accurate PDF. This milestone is a
macOS app for the owner's own daily use: Area Shot and Screen Shot with searchable text. The
project is not in your skill's project table. Use the red lines below instead.

READ
1. GLOSSARY.md
2. docs/plan/mac-milestone.md, all of it
3. Prompts/manager_prompt_RESUME.md, for roadmap and rules (the plan wins if they disagree)
4. .gitignore, git log and git status

RED LINES
- Read only. Do not edit, install, build, commit, push or delete anything.
- Do NOT open, read, describe or upload the PDF and PNG files in the project root. They are the
  owner's private samples and include a bank email. The plan already describes what matters.
- Do not put personal details in your report.
- Look up public documentation when a claim depends on it, and cite the page. Send no project
  content to any website.

OWNER DECISIONS: do not reopen these unless one makes the goal impossible
- Exact pixels with an invisible text layer; page size equal to on-screen size; no forced A4.
- Tauri; macOS 13+; Apple Silicon and Intel; English and Turkish text recognition.
- Document Shot comes later, with the browser extension. It is hidden in this milestone.
- The update check moved to the public release. Editing, blurring and merging are out.
- GPL-3.0. The final name is chosen before anything is public.
- The section "Defaults" in the plan (folder, shortcut, title, Trash) is also confirmed.

FACTS CLAUDE CHECKED ON THE OWNER'S MAC, 2026-12-26
- macOS 13.5.2, Apple Silicon, one 3024 x 1964 display, no second monitor available for testing.
- Command Line Tools with SDK 13.3, not full Xcode. Rust 1.100.0, Node 24.24.0, Rosetta running.
- Apple Vision text recognition (revision 3) lists English but not Turkish.
- Tauri CLI, Tesseract, Poppler and qpdf are not installed.
NOT CHECKED: that Tauri builds with these tools, that Tesseract can be bundled for both
processors, its accuracy on screen text, and that windows can be excluded from capture on
macOS 13. Treat these as assumptions and say which could break the plan.

QUESTIONS YOU MUST ANSWER
1. Exact pixels: can the T02 and T04 checks really prove it? Consider colour profiles, Display
   P3, alpha, night or True Tone settings, and whether `screencapture` is a fair, independent
   reference that should match with 0 differences.
2. macOS 13: which capture method works on 13 and also on current macOS, can it be built with
   SDK 13.3, and can it leave out PandaShot's own windows?
3. Text recognition: is a bundled Tesseract realistic for Apple Silicon and Intel? Are 95% of
   words, 20 seconds and 5 seconds sensible limits? Should a small trial come before T01 or T02?
4. Permission: which process does macOS give Screen Recording permission to when Gemini starts
   the app from its own terminal? Could ad-hoc signing make the T04 to T08 checks unreliable?
5. Floating button: can a Tauri window stay above full-screen apps without taking focus, or does
   T06 need native code that the ticket should name?
6. Ticket size: does each ticket fit one fresh session? Look hardest at T03, T06, T07 and T08.
   Should any be split, merged or moved?
7. Weak checks: Gemini writes the checks for its own work. For each ticket, name one way
   `checks/run.sh TNN` could pass while the result is wrong, or say you found none.
8. Hidden mode: does the command-line mode prove that the real menu, drag and button work? Is
   anything between them untested and not covered by an OWNER step?
9. Contradictions: does any ticket conflict with a decision, the glossary or another ticket? Is
   every decision covered by a ticket?
10. Missing decisions: what would Gemini have to guess? List only guesses that change the result.

REPORT
Use the skill's Short Numbered Checklist format, with a GREEN, AMBER or RED verdict:
- GREEN: Gemini can start T01 now.
- AMBER: fix the listed items first; the plan's structure is sound.
- RED: a core assumption is wrong or the plan needs restructuring.
At most 12 findings, ranked P0, P1, P2. Each one cites a ticket or decision and line number, says
what would go wrong, and gives the smallest fix and how to verify it.
After the checklist add:
- Answers to questions 1 to 10, at most two sentences each, pointing to finding numbers.
- Ticket table: T01 to T08, with keep, change, split or move.
- Decisions only the owner can make, each with your recommended answer.
- Anything you could not check in read-only mode.
The handoff prompt at the end must only ask for changes to docs/plan/mac-milestone.md. It must
not ask anyone to start building.
````

## After the review

- Green: start Gemini on T01 to T03.
- Amber: choose which items matter. Claude updates the plan, then Gemini starts.
- Red: return to planning.
