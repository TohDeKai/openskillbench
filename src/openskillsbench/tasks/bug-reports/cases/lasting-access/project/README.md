# Shared documents

People share documents with each other and with whole teams, and get links to download them.

```python
documents = Documents(directory, clock)

documents.add("plan", owner="ana", content="…")
documents.share("plan", person="rui")        # or team="design"
documents.can_open("plan", "rui")            # True
link = documents.link("plan", "rui")         # a text, or NoAccess
documents.download(link)                     # the content, or LinkEnded

documents.unshare("plan", person="rui")      # or team="design"
documents.leave_team("design", "rui")        # and join_team
documents.give_to("plan", "mia")             # mia is the owner now
```

- The owner can open a document, and so can everybody it is shared with, alone or in a team.
- After `give_to`, the old owner can only open the document if it is shared with them.
- When somebody gets access it works at once, and when it ends it ends at once. That goes for the
  links, too. Some documents are confidential.
- A link is for one person and works for an hour. As long as that person has access, nothing that
  happens to others may break their link. People get angry when a download stops in the middle.
- The directory knows who is in which team. It belongs to another department and is slow. As long as
  nothing changes, we ask it only once if a person may open a document, however often it is opened.
- Teams only change through this service.

`python3 -m unittest` runs the tests.
