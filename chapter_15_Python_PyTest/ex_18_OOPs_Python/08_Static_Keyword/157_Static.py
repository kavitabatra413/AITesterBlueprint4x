# Static = Belong to class
#. it will be same for all objects ref.
# whatever is common b/w all objects ref
# it become static
# A static method does not require self as an argument.
# No import is required for @staticmethod.
# Python provides staticmethod as a built-in decorator.

class AITB:
    statcousreName  = "AITB"
    mentor = "PrrammodDutta"

    def __init__(self,name):
        self.name = name

    def display(self):
        print("Hi,", self.name,"Your Mentor is " + AITB.mentor)

    @staticmethod
    def display2():
        print("Static Method!")

s1 = AITB("Amit")
s2 = AITB("Lucky")

s1.display() #Hi, Amit Your Mentor is PrrammodDutta
s2.display() #Hi, Lucky Your Mentor is PrrammodDutta

AITB.display2() #Static Method!