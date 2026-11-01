from tutor_data_controller import TutorDataController

dc = TutorDataController()


def test_get_data():
    dat = dc.get_cc_data()
    print(dat)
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
        grade,
        domain,
        cluster,
        standard_num,
        question_sub_num_id,
        question_order,
        get_follow_up)
    print(result)

def tests():
    # test_get_data()
    test_get_question()
    # dc.tester()
    pass


if __name__ == "__main__":
    # check_data()
    tests()
