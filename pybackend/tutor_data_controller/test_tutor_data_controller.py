import sys
from bson import ObjectId
import json

from tutor_data_controller import TutorDataController

dc = TutorDataController()


def test_get_data(payload):
    dat = dc.get_cc_data()
    print(json.dumps(dat))
    pass


def test_get_question(payload={}):
    print("test_get_question")
    grade = payload.get("grade", "7")
    domain = payload.get("domain", "NS")
    cluster = payload.get("cluster", "A")
    standard_num = payload.get("standard_num", "2")
    question_sub_num_id = payload.get("question_sub_num_id", None)
    question_order = payload.get("question_order", None)
    get_follow_up = payload.get("get_follow_up", None)
    result = dc.get_question(
        grade=grade,
        domain=domain,
        cluster=cluster,
        standard_num=standard_num,
        question_sub_num_id=question_sub_num_id,
        question_order=question_order,
        get_follow_up=bool(get_follow_up),
    )
    print(result)


def test_create_conversation(payload={}):
    print("test_create_conversation")
    user_id = payload.get("user_id", str(ObjectId()))
    question = payload.get("question", None) or dc.get_question("7")
    conversation_id = dc.create_conversation(user_id, question["_id"])
    conversation = dc.get_conversation(conversation_id, user_id)
    # The conversation stores the question id
    print(str(conversation["questionId"]) == question["_id"])
    # The stored id resolves back to the same question
    print(dc.get_question_by_id(question["_id"])["_id"] == question["_id"])
    print(conversation["chat_attempt_num"] == 0)
    print(conversation["answer_attempt_num"] == 0)
    print(conversation["hints_received"] == 0)
    print(conversation["answer_status"] == "unanswered")
    saved = dc.save_messages(
        conversation_id,
        user_id,
        conversation["version"],
        conversation["messages"],
        1,
        1,
        1,
        "incorrect",
    )
    print(saved)
    conversation = dc.get_conversation(conversation_id, user_id)
    print(conversation["chat_attempt_num"] == 1)
    print(conversation["answer_attempt_num"] == 1)
    print(conversation["hints_received"] == 1)
    print(conversation["answer_status"] == "incorrect")


def test_count_performance(payload):
    print("test_count_performance")
    user_id = str(ObjectId())
    question = dc.get_question("7")
    tried_id = dc.create_conversation(user_id, question["_id"])
    # This conversation gets no message, so it is not counted.
    dc.create_conversation(user_id, question["_id"])
    conversation = dc.get_conversation(tried_id, user_id)
    saved = dc.save_messages(
        tried_id,
        user_id,
        conversation["version"],
        conversation["messages"],
        1,
        1,
        0,
        "correct_unverified",
        solved_correctly=True,
    )
    print(saved)
    counts = dc.count_performance(user_id)
    print(counts == {"problemsTried": 1, "solvedCorrectly": 1})


test_list = [
    test_get_data,
    test_get_question,
    test_create_conversation,
    dc.tester,
    test_count_performance
]


def tests(test_enum: int = 0, payload={}):
    if test_enum == 0:
        print("--- Executing ALL tests ---")
        for t in test_list():
            t()
    else:
        max_enum = len(test_list)-1
        if test_enum > len(test_list):
            raise (f"test enum input exceeds bounds: {test_enum}>{max_enum}")
        test_index = test_enum-1
        test_func = test_list[test_index]
        print(f"Running test_index: {test_index}\n{test_func}")
        test_func(payload)
    pass


if __name__ == "__main__":
    # check_data()
    test_enum = 4
    if len(sys.argv)>1:
        test_enum = int(sys.argv[1])
    payload = {
        "grade": "5",
        # "domain": "NS",
        # "cluster": "A",
        # "standard_num": "2",
        "question_sub_num_id": None,
        "question_order": None,
        "get_follow_up": None
    }
    tests(test_enum, payload)
