import pytest

@pytest.mark.reg
def test_check():
    assert 3 == 4

#pytest is a Python testing framework.
#It helps us write, execute, and manage test cases.
#It provides features such as assertions, markers, fixtures, parameterization, etc.