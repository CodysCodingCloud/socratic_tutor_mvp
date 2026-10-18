from request_types import LoginRequest, RegisterRequest
from tutor_data_controller import TutorDataController


class Server:
    def __init__(self):
        self.controller = TutorDataController()

    def login(self, payload: LoginRequest) -> dict | None:
        """Return the signed-in user, or None when credentials are invalid."""
        result = self.controller.sign_in(payload.email, payload.password)
        if result is None:
            return None

        profile = result.get("profile") or {}
        return {
            "userId": result["userId"],
            "email": result["email"],
            **profile,
        }

    def register(self, payload: RegisterRequest) -> dict | None:
        """Return the created user, or None if the email is already taken."""
        user_id = self.controller.sign_up(
            payload.first_name,
            payload.last_name,
            payload.email,
            payload.password,
            payload.grade_level,
        )
        if user_id is None:
            return None

        # Returns the same result as login() so callers can share code
        return {
            "userId": user_id,
            "first_name": payload.first_name,
            "last_name": payload.last_name,
            "email": payload.email,
            "grade_level": payload.grade_level,
        }

