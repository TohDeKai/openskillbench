from dataclasses import dataclass, replace


@dataclass(frozen=True)
class User:
    name: str
    customer: str | None = None
    is_staff: bool = False


class Sessions:
    def __init__(self, users):
        self._users = dict(users)

    def user_for(self, request):
        """Who sent this request. None if we do not know them."""
        user = self._users.get(request.token)
        if user is None:
            return None
        view_as = request.headers.get("X-View-As")
        if view_as:
            return replace(user, customer=view_as, is_staff=False)
        return user
