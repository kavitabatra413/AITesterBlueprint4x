class MobilePhone:
    model = None

    def __init__(self):
        print("I will be called, when obj is created!")

    def talk(self):
        print("Normal F(n)")

iphone = MobilePhone()

#I will be called, when obj is created!
#Only the __init__() constructor is automatically called.
#__init__ is not a keyword in Python. It is a special method
#__init__ = Initializer method with double underscores on both sides.
#It is automatically called when an object is created.