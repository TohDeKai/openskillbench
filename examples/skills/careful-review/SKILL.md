---
name: careful-review
description: Review a code change for bugs, slowly and with evidence. Use when asked to review a branch, a diff or a pull request.
---

# Careful review

Find real bugs in the change. A missed bug and a false alarm both cost the author, so check before you report.

1. Read the whole diff once to learn what the change is for.
2. For each changed function, open the full file. Then find its callers, and open the functions it calls. A change is often wrong only because of code the diff does not show.
3. For each changed line, ask which input, or which order of events, makes it do the wrong thing. Then ask whether it still keeps every promise that its callers, comments, docs and tests rely on.
4. For each suspect, write down one concrete input and the wrong result it gives. Run it if you can. If you cannot name an input, drop the suspect.
5. Before you finish, read the diff again and look only for what you have not covered.

Report each bug at the line that causes it, not the line where it shows. Say what goes wrong and when. Leave out style, naming and wishes.
