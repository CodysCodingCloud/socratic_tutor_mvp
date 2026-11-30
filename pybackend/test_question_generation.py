"""Live test of question generation.

This test calls the real question model and writes to the real MongoDB, so
it runs only when RUN_LIVE_QUESTION_TEST is set:

    RUN_LIVE_QUESTION_TEST=1 ../.venv/bin/python -m unittest -v test_question_generation

The model must be available at OPENAI_BASE_URL with the id in
QUESTION_GENERATION_MODEL. The test is skipped if MongoDB is not reachable.
"""
import asyncio
import json
import os
import random
import unittest
from unittest.mock import patch

from server import QUESTION_GENERATION_MODEL, Server


def _random_standard(cc_data: list[dict]) -> dict:
    """Pick one random standard from the common_core_info grade documents.

    Returns the same keys that data/datagen.py sends to the model.
    """
    choices = [
        (grade_doc, domain, cluster, standard)
        for grade_doc in cc_data
        for domain in grade_doc.get("domains", [])
        for cluster in domain.get("clusters", [])
        for standard in cluster.get("standards", [])
    ]
    grade_doc, domain, cluster, standard = random.choice(choices)
    return {
        "grade": str(grade_doc["gradeLevel"]),
        "domain": domain["domainId"],
        "domainName": domain.get("domainName"),
        "cluster": cluster["clusterId"],
        "clusterName": cluster.get("clusterName"),
        "standard_num": standard["standardNum"],
        "standardLearningObjectiveText": standard.get(
            "standardLearningObjectiveText"
        ),
        "standard": standard["standardCode"],
    }


def _print_json(title: str, value: dict) -> None:
    print(f"\n===== {title} =====")
    print(json.dumps(value, indent=2, default=str))


@unittest.skipUnless(
    os.getenv("RUN_LIVE_QUESTION_TEST"),
    "Calls the real question model and MongoDB. "
    "Set RUN_LIVE_QUESTION_TEST=1 to run it.",
)
class LiveQuestionGenerationTest(unittest.TestCase):
    def test_generate_new_question_is_stored_in_db(self) -> None:
        srv = Server()
        # Cleanups run in reverse order, so the client closes last.
        self.addCleanup(srv.controller.client.close)
        try:
            srv.controller.client.admin.command("ping")
        except Exception as error:
            self.skipTest(f"MongoDB is not reachable: {error}")

        standard = _random_standard(srv.get_common_core())
        _print_json("Selected standard", standard)

        # Keep the model output so it can be compared with the stored copy.
        captured = {}
        original_gen = srv._gen_new_question

        async def capture_gen(std: dict):
            captured["generated"] = await original_gen(std)
            return captured["generated"]

        with patch.object(srv, "_gen_new_question", capture_gen):
            inserted = asyncio.run(srv.generate_new_question(standard))

        # Remove the test question afterwards. Delete this line to keep it.
        self.addCleanup(
            srv.controller.cc_db["common_core_questions"].delete_one,
            {"id": inserted["id"]},
        )

        generated = captured["generated"].model_dump()
        _print_json("Generated question", generated)

        stored = srv.controller.get_question_by_id(inserted["_id"])
        self.assertIsNotNone(stored, "The question was not found in the db.")
        _print_json("Question found in db", stored)

        # The model output must be stored without changes.
        for key in ("statement", "answer", "new_symbolic_struct"):
            self.assertEqual(stored[key], generated[key], key)
        for answer_type in generated["accepted_answer_types"]:
            self.assertIn(answer_type, stored["accepted_answer_types"])

        # The standard information must match the selected standard.
        for key in ("grade", "domain", "cluster", "standard_num"):
            self.assertEqual(stored[key], standard[key], key)
        self.assertEqual(stored["standardCode"], standard["standard"])

        # Fields that the insert sets.
        self.assertEqual(stored["question_order"], 0)
        self.assertIsInstance(stored["question_sub_num_id"], int)
        self.assertEqual(stored["tag"], QUESTION_GENERATION_MODEL)
        self.assertIn(
            stored["answerVerificationStatus"], ("pass", "fail", "unchecked")
        )
        self.assertEqual(
            stored["id"],
            f"{stored['standardCode']}-{stored['answer_type']}-"
            f"{stored['question_sub_num_id']}-0",
        )
        print(
            f"\nVerification: {stored['answerVerificationStatus']} "
            f"({stored.get('answerVerificationDetail')})"
        )


if __name__ == "__main__":
    unittest.main()
