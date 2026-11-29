from pydantic import BaseModel, Field


class TutorTurn(BaseModel):
    """Evaluation and tutor reply for one turn of a math tutoring conversation."""

    misconception: str = Field(
        description=(
            "Concise diagnostic note describing the specific mathematical error "
            "in the student's latest message or attached work, or an empty "
            "string when no error is present."
        )
    )
    answer_attempted: bool = Field(
        description=(
            "True when the student submits a final answer to the main problem. "
            "False for intermediate steps, explanations of previous answers, "
            "questions, or help requests."
        )
    )
    correct: bool = Field(
        description=(
            "Whether the final answer submitted in this turn or being justified "
            "from a previous turn is mathematically correct. "
            "False when no final answer is being submitted or justified."
        )
    )
    ready_to_move_on: bool = Field(
        description=(
            "True when the student has provided a correct final answer with valid "
            "reasoning across one or more turns, or the tutor has delivered a "
            "complete solution walkthrough. False when further mathematical "
            "work or reasoning is requested."
        )
    )
    response_text: str = Field(
        description="The plain-text message sent to the student."
    )
    response_is_hint: bool = Field(
        description=(
            "True when the response provides a clue that helps the student "
            "perform a mathematical step independently. False for ordinary "
            "feedback, clarification questions, direct instruction, solution "
            "walkthroughs, or questions that simply request the next step."
        )
    )
