class AuthenticationFailedError(Exception):
    pass


class InvalidTokenError(Exception):
    pass


class RateLimitedError(Exception):
    pass


class PasswordRejectedError(Exception):
    pass


class TwoFactorRequiredError(Exception):
    def __init__(self, challenge_token: str) -> None:
        self.challenge_token = challenge_token
