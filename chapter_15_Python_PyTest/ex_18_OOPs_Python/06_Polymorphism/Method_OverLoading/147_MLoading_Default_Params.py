class Person:
    def say_name(self, name):
        print("Hi", name)

    def say_name(self, name, lastname="Dutta"):
        print("Hi,", name, lastname)


t = Person()
t.say_name("Dutta") #Hi, Dutta Dutta

t = Person()
t.say_name("Pramod", "Sharma") #Hi, Pramod Sharma

#The second method is called in both cases.
#Python keeps only the latest definition of say_name().
#The first method is overwritten
#Python does not support traditional method overloading like Java.
#If you define methods with the same name, the latest definition replaces the previous one.