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
            "Whether the student's latest message states a final answer to the "
            "main problem or provides reasoning to justify their final answer. "
            "False for intermediate step calculations, questions, help "
            "requests, or off-topic messages."
        )
    )
    correct: bool = Field(
        description=(
            "Whether the student's final answer to the main problem (stated in "
            "this turn or being justified in this turn) is mathematically "
            "equivalent to the correct solution. False when answer_attempted "
            "is false."
        )
    )
    ready_to_move_on: bool = Field(
        description=(
            "Whether this problem is complete, either because the student has "
            "both a correct final answer and valid mathematical reasoning, or "
            "because the tutor has provided the full solution walkthrough."
        )
    )
    response_text: str = Field(
        description="The plain-text message sent to the student."
    )
    response_is_hint: bool = Field(
        description=(
            "Whether response_text gives a new hint toward solving the main "
            "problem, as opposed to confirming work, asking how the student "
            "got an answer, answering a conceptual question, reteaching with a "
            "parallel example, redirecting off-topic input, or walking through "
            "the full solution."
        )
    )
