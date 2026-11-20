class AssessmentError(Exception):
    def __init__(self, code: str = "invalid_transition", status: int = 409) -> None:
        self.code = code
        self.status = status
        super().__init__(code)
