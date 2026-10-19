from tutor_data_controller import TutorDataController

dc = TutorDataController()


def test_get_data():
    dat = dc.get_cc_data()
    print(dat)
    pass


def tests():
    test_get_data()
    pass


if __name__ == "__main__":
    # check_data()
    tests()
