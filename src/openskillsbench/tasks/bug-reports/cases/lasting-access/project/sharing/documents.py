from sharing.access import Access
from sharing.links import Links, NoAccess


class Documents:
    def __init__(self, directory, clock):
        self._directory = directory
        self._access = Access(directory)
        self._links = Links(clock)
        self._contents = {}

    def add(self, name, owner, content):
        self._contents[name] = content
        self._access.add(name, owner)

    def share(self, name, person=None, team=None):
        self._access.allow(name, person, team)

    def unshare(self, name, person=None, team=None):
        self._access.forbid(name, person, team)

    def give_to(self, name, person):
        self._access.set_owner(name, person)

    def join_team(self, team, person):
        self._directory.add_member(team, person)

    def leave_team(self, team, person):
        self._directory.remove_member(team, person)

    def can_open(self, name, person):
        return self._access.is_allowed(name, person)

    def link(self, name, person):
        if not self.can_open(name, person):
            raise NoAccess(f"{person} may not open {name}.")
        return self._links.make(name, person)

    def download(self, text):
        return self._contents[self._links.find(text).document]
