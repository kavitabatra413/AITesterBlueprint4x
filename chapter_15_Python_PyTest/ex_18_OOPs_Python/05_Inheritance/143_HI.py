class BaseTest:
    def setup(self):
        print("Setup from BaseTest")

class LoginTest(BaseTest):
    def run(self):
        print("Running Login Test")

class SignupTest(BaseTest):
    def run(self):
        print("Running Signup Test")



LoginTest().setup() #Setup from BaseTest
LoginTest().run() #Running Login Test
SignupTest().setup() #Setup from BaseTest
SignupTest().run()#Running Signup Test

#This LoginTest() → Creates an object of the LoginTest class.