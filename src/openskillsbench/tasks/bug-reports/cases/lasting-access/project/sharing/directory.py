class Directory:
    """Stands in for the directory of the other department, with the same methods."""

    def __init__(self, teams=None):
        self._teams = {name: set(people) for name, people in (teams or {}).items()}

    def is_member(self, team, person):
        return person in self._teams.get(team, ())

    def add_member(self, team, person):
        self._teams.setdefault(team, set()).add(person)

    def remove_member(self, team, person):
        self._teams.get(team, set()).discard(person)
