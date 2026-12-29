class Access:
    """Who may open which document."""

    def __init__(self, directory):
        self._directory = directory
        self._owners = {}
        self._people = {}
        self._teams = {}
        self._answers = {}

    def add(self, name, owner):
        self._owners[name] = owner
        self._people[name] = set()
        self._teams[name] = set()

    def set_owner(self, name, person):
        self._owners[name] = person
        self._answers.pop((name, person), None)

    def allow(self, name, person=None, team=None):
        self._shared(name, person, team).add(person or team)
        self._answers.pop((name, person), None)

    def forbid(self, name, person=None, team=None):
        self._shared(name, person, team).discard(person or team)
        self._answers.pop((name, person), None)

    def is_allowed(self, name, person):
        if (name, person) not in self._answers:
            self._answers[name, person] = self._ask(name, person)
        return self._answers[name, person]

    def _shared(self, name, person, team):
        if (person is None) == (team is None):
            raise ValueError("Name either a person or a team.")
        return self._people[name] if person else self._teams[name]

    def _ask(self, name, person):
        if person == self._owners.get(name) or person in self._people.get(name, ()):
            return True
        teams = sorted(self._teams.get(name, ()))
        return any(self._directory.is_member(team, person) for team in teams)
