class BaseTest:
    def run(self):
        print("Running the Base Test")

class LoginTest(BaseTest):
    def run(self):
        print("Runnning Login Test")


t = BaseTest()
#t = LoginTest()
t.run() #Running the Base Test

# t.run() gives #Running the Base Test
# one has to be commented to get the output of the other class. If both are uncommented,
# the last one will be executed.