class MobilePhone:
    model = None

    def talk():
        print("Hello")


ipone = MobilePhone()
ipone.model = "iphone 18 Pro Max"
ipone.talk()
#TypeError: MobilePhone.talk() takes 0 positional arguments but 1 was given


#self represents the current object (instance) of the class.
#self is used to access instance variables and other instance methods.
#self is not a Python keyword, but it is the standard naming convention.