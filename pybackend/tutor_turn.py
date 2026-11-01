from pydantic import BaseModel


class TutorTurn(BaseModel):
    response_is_hint: bool
    correct: bool
    answer_attempted: bool
    ready_to_move_on: bool
    misconception: str
    response_text: str
